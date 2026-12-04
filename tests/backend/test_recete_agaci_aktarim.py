"""Canias ürün ağacından toplu reçete aktarımı (Veri Aktar › Ürün ağacından reçeteler): patlatma, durumlar, uygula, geri al.

Dosyalar kodla üretilir (uydurma kodlar ve adlar); gerçek şirket Excel'i okunmaz. Ağaç:
  03.001 (mamul) -> 02.001 (yarı mamul, 1 AD) + ETK-1 (1 AD, fire %2)
  02.001         -> 16.001 (turşu, 0,2 KG, fire %4,17) + AMB-1 (1 AD)
  16.001         -> HM-1 (0,95 KG, fire %5) + TUZ-1 (0,05 KG)
"""
import time
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from backend.depo import modeller as m
from backend.servisler import kimlik_servisi as ks
from backend.servisler import recete_agaci_aktarim_servisi as rag
from backend.servisler import recete_servisi as rs
from tests.backend.test_api import _kur, _senaryo, istemci  # noqa: F401
from tests.backend.test_urun_agaci_bicim_cesitleri import F_BASLIK, T_BASLIK, T_SATIRLAR, _f, _t

A = "/api/v1/aktarim/recete-agaci"
H = {"X-Kullanici": "esma"}


def _tb(kod, ad):   # TBLRESULT ürün başlık satırı
    return [None, kod, ad, 0, 0, None, None, 0, None, 0, 0]


def _ts(kod, ad, no, mal, mal_ad, miktar, birim="AD", fire=0, alt="00"):   # TBLRESULT tüketim satırı (fire yüzde)
    return [alt, kod, ad, no, 2, mal, mal_ad, miktar, birim, fire, 0]


YARI = [_tb("02.001", "Biber 370"), _ts("02.001", "Biber 370", 1, "16.001", "Biber turşu", 0.2, "KG", 4.17),
        _ts("02.001", "Biber 370", 2, "AMB-1", "Kavanoz", 1),
        _tb("16.001", "Biber turşu"), _ts("16.001", "Biber turşu", 1, "HM-1", "Taze biber", 0.95, "KG", 5),
        _ts("16.001", "Biber turşu", 2, "TUZ-1", "Tuz", 0.05, "KG")]
MAMUL_1 = [_tb("03.001", "Biber 370 etiketli"), _ts("03.001", "Biber 370 etiketli", 1, "02.001", "Biber 370", 1),
           _ts("03.001", "Biber 370 etiketli", 2, "ETK-1", "Etiket", 1, "AD", 2)]
MAMUL_2 = [_tb("03.002", "Biber 370 koli"), _ts("03.002", "Biber 370 koli", 1, "02.001", "Biber 370", 12),
           _ts("03.002", "Biber 370 koli", 2, "KOLI-1", "Koli", 1)]
T_AGAC = MAMUL_1 + YARI
# Aynı ağacın BOMT05 (FINALLIST) hâli: miktarlar en üst mamulün 1 birimi başına ve fire DAHİL; fire sütunu yok.
F_AGAC = [
    ["03.001", "0 - 10.000.000", "03.001", "Biber 370 etiketli", "00", 1, "AD", None, 1],
    ["0", "10-2", "02.001", "Biber 370", "00", 1, "AD", None, 1],
    ["0*", "20-2", "ETK-1", "Etiket", "00", 1.02, "AD", None, 1],
    ["02.001", "0 - 10.000.000", "02.001", "Biber 370", "00", 1, "AD", None, 1],
    ["1", "10-2", "16.001", "Biber turşu", "00", 0.20834, "KG", None, 1],
    ["1*", "20-2", "AMB-1", "Kavanoz", "00", 1, "AD", None, 1],
    ["16.001", "0 - 10.000.000", "16.001", "Biber turşu", "00", 0.20834, "KG", None, 1],
    ["2*", "10-2", "HM-1", "Taze biber", "00", 0.20781915, "KG", None, 1],
    ["2*", "20-2", "TUZ-1", "Tuz", "00", 0.010417, "KG", None, 1],
]
F_417 = D("0.0417") / D("1.0417")
# (seviye, kod, düğüm tipi, net miktar, motor fire oranı) — elle hesap
BEKLENEN_T = [(0, "02.001", "ara_mamul", D("1"), D(0)),
              (1, "16.001", "ara_mamul", D("0.2"), F_417),
              (2, "HM-1", "yaprak", D("0.197923"), D("0.05") / D("1.05")),      # 1 × 0,2 × 1,0417 × 0,95
              (2, "TUZ-1", "yaprak", D("0.010417"), D(0)),                      # 1 × 0,2 × 1,0417 × 0,05
              (1, "AMB-1", "yaprak", D("1"), D(0)),
              (0, "ETK-1", "yaprak", D("1"), D("0.02") / D("1.02"))]
BEKLENEN_F = [(0, "02.001", "ara_mamul", D("1"), D(0)), (1, "16.001", "ara_mamul", D("0.20834"), D(0)),
              (2, "HM-1", "yaprak", D("0.20781915"), D(0)), (2, "TUZ-1", "yaprak", D("0.010417"), D(0)),
              (1, "AMB-1", "yaprak", D("1"), D(0)), (0, "ETK-1", "yaprak", D("1.02"), D(0))]
BRUT = {"HM-1": D("0.20781915"), "TUZ-1": D("0.010417"), "AMB-1": D("1"), "ETK-1": D("1.02")}   # Canias fireli miktarları


def _post(c, yol, icerik, sid, **alan):
    return c.post(f"{A}/{yol}", files={"dosya": ("agac.xlsx", icerik)}, data={"senaryo": str(sid), **alan}, headers=H)


def _aktif(oturum, kod, sid):
    u = oturum.scalar(select(m.Urun).where(m.Urun.kod == kod))
    return None if u is None else rs.aktif_recete_veya_none(oturum, u.id, sid)


def _yakin(a, b, tol=D("1e-12")):
    return abs(D(a) - D(b)) <= tol


@pytest.mark.parametrize("bicim,icerik,beklenen", [("tblresult", lambda: _t(satirlar=T_AGAC), BEKLENEN_T),
                                                   ("finallist", lambda: _f(satirlar=F_AGAC), BEKLENEN_F)])
def test_agac_iki_bicimde_dogru_patlar(istemci, oturum, bicim, icerik, beklenen):
    c = istemci; sid = _senaryo(c)
    r = _post(c, "onizle", icerik(), sid, ayrinti="03.001")
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["bicim"] == bicim and [x["kod"] for x in g["urunler"]] == ["03.001"] and g["hatali"] == []
    u = g["urunler"][0]
    assert (u["durum"], u["secili"], u["satir_sayisi"], u["yari_mamuller"], u["yari_mamul_kodu"]) == ("yeni_urun", True, 6, ["02.001"], "02.001")
    satirlar = g["ayrinti"]["satirlar"]
    assert g["ornek"]["satirlar"] == satirlar
    assert [(x["seviye"], x["malzeme_kodu"], x["dugum_tipi"]) for x in satirlar] == [b[:3] for b in beklenen]
    for x, (_, kod, _, miktar, fire) in zip(satirlar, beklenen):
        assert isinstance(x["miktar"], str) and D(x["miktar"]) == miktar, (kod, x["miktar"])
        assert _yakin(x["fire_override"], fire), (kod, x["fire_override"])
        if x["dugum_tipi"] == "yaprak":   # motorun brütü (miktar ÷ (1 − f')) Canias'ın fireli miktarına eşit
            assert _yakin(D(x["miktar"]) / (1 - D(x["fire_override"])), BRUT[kod], D("1e-15")), kod
    assert any("doğrulanmalı" in w and "bütçe" in w for w in g["ozet"]["uyarilar"])
    assert oturum.scalars(select(m.Recete)).all() == [] and oturum.scalars(select(m.Urun)).all() == []   # önizleme yazmaz


def test_fire_cevrimi():
    assert rag.fire_cevir(D(0)) == 0
    f = rag.fire_cevir(D("0.0417"))
    assert f == D("0.0417") / D("1.0417") and _yakin(1 / (1 - f), D("1.0417"), D("1e-20"))


def _malzeme(c, sid, kod, fiyat):
    assert c.post("/api/v1/malzemeler", json={"kod": kod, "ad": kod, "tip": "0001-Hammadde", "birim": "KG", "para_birimi": "TL", "zs": "Z"}).status_code in (200, 201)
    r = c.post(f"/api/v1/malzemeler/{kod}/fiyatlar?senaryo={sid}", json={"onay": True, "fiyat": fiyat, "gecerlilik_basi": "2026-06-01", "neden": "bütçe"})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("ara_mamul_karti", [False, True])
def test_maliyette_ara_mamul_iki_kez_sayilmaz(istemci, oturum, ara_mamul_karti):
    """Uygulanan reçeteyle hesap: malzeme maliyeti = Σ yaprak (fiyat × Canias fireli miktar). Ara mamulün fiyatlı kartı olsa bile."""
    c = istemci; sid = _senaryo(c); _kur(c, sid, oturum)
    fiyatlar = {"HM-1": "10", "TUZ-1": "2", "AMB-1": "5", "ETK-1": "1"}
    for kod, f in fiyatlar.items():
        _malzeme(c, sid, kod, f)
    if ara_mamul_karti:
        _malzeme(c, sid, "02.001", "100")   # fiyatı sayılsaydı maliyet 100 TL artardı
    assert c.put("/api/v1/urunler/03.001", json={"ad": "Biber 370 etiketli", "ambalaj_hacmi": "370", "hat": "Niko", "taze_tursu_sinifi": "Turşu/Turşu",
                                                 "suzme_kg": "0.18"}).status_code == 200
    assert c.put(f"/api/v1/urunler/03.001/uretim-hedefi?senaryo={sid}", json={"vardiya_uretim_adedi": "65000", "dolum_personel": "13",
                 "etiketleme_adedi": "35000", "etiket_personel": "7", "mal_kabul_miktar_kg": "0.19"}).status_code == 200
    on = _post(c, "onizle", _t(satirlar=T_AGAC), sid).json()
    assert on["urunler"][0]["durum"] == "recetesiz" and on["urunler"][0]["secili"] is True
    assert any("iki kez" in w for w in on["ozet"]["uyarilar"]) is ara_mamul_karti
    r = _post(c, "uygula", _t(satirlar=T_AGAC), sid, neden="Canias ağacı", urunler=["03.001"])
    assert r.status_code == 200, r.text
    h = c.post("/api/v1/urunler/03.001/hesapla", json={"senaryo_id": sid, "tarih": "2026-10-21"})
    assert h.status_code == 200, h.text
    malzeme = [x for x in h.json()["satirlar"] if x["grup"] == "malzeme"]
    assert len(malzeme) == 6
    beklenen = sum(D(fiyatlar[k]) * BRUT[k] for k in fiyatlar)   # 10×0,20781915 + 2×0,010417 + 5×1 + 1×1,02 = 8,1190255
    assert beklenen == D("8.1190255")
    assert _yakin(sum(D(x["tutar"]) for x in malzeme), beklenen, D("1e-9"))
    assert all(D(x["tutar"]) == 0 for x in malzeme if x["kod"] in ("02.001", "16.001"))


def test_durumlar_secim_ve_ayni_yeniden_versiyon_acmaz(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    dosya = _t(satirlar=MAMUL_1 + MAMUL_2 + YARI)
    g = {x["kod"]: x for x in _post(c, "onizle", dosya, sid).json()["urunler"]}
    assert {k: (v["durum"], v["secili"]) for k, v in g.items()} == {"03.001": ("yeni_urun", True), "03.002": ("yeni_urun", True)}
    r = _post(c, "uygula", dosya, sid, neden="ilk yükleme", urunler=["03.001"])   # yalnız seçilen yazılır
    assert r.status_code == 200, r.text
    assert r.json() == {"uygulanan": [{"kod": "03.001", "versiyon": 1, "yeni_urun": True}], "yeni_urun": 1, "atlanan": []}
    assert [u.kod for u in oturum.scalars(select(m.Urun))] == ["03.001"]
    rec = _aktif(oturum, "03.001", sid)
    assert rec.kaynak == "canias" and [(x.seviye, x.malzeme_kodu, x.dugum_tipi, x.miktar) for x in rec.satirlar] == [b[:4] for b in BEKLENEN_T]
    # ara mamul satırlarına her zaman elle fiyat 0 yazılır (sonradan kart / fiyat açılsa da iki kez sayılmaz); yapraklar listeden fiyatlanır
    assert all(x.brut_miktar_elle is None and (x.birim_fiyat_elle == 0 if x.dugum_tipi == "ara_mamul" else x.birim_fiyat_elle is None)
               for x in rec.satirlar)
    assert any(x.dugum_tipi == "ara_mamul" for x in rec.satirlar)
    assert oturum.scalar(select(m.UretimHedefi)) is None   # üretim bilgisi yazılmaz
    gunluk = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.islem == "agactan_aktar")).all()
    assert len(gunluk) == 1 and gunluk[0].yeni["_neden"] == "ilk yükleme" and gunluk[0].yeni["urun"] == 1 and gunluk[0].kullanici == "esma"
    # kartı olan reçetesiz ürün
    assert c.put("/api/v1/urunler/03.002", json={"ad": "Biber 370 koli", "ambalaj_hacmi": "370", "hat": "Niko", "taze_tursu_sinifi": "Turşu/Turşu",
                                                 "suzme_kg": "0.18"}).status_code == 200
    on = _post(c, "onizle", dosya, sid).json()
    g = {x["kod"]: x for x in on["urunler"]}
    assert (g["03.001"]["durum"], g["03.001"]["secili"]) == ("ayni", False) and (g["03.002"]["durum"], g["03.002"]["secili"]) == ("recetesiz", True)
    assert (on["ozet"]["okunan"], on["ozet"]["yeni"], on["ozet"]["ayni"], on["ozet"]["degisen"]) == (2, 1, 1, 0)
    # 'ayni' seçilse de yeni versiyon açılmaz
    r = _post(c, "uygula", dosya, sid, neden="tekrar", urunler=["03.001"])
    assert r.status_code == 200 and r.json() == {"uygulanan": [], "yeni_urun": 0, "atlanan": ["03.001"]}
    assert _aktif(oturum, "03.001", sid).versiyon == 1 and len(oturum.scalars(select(m.Recete)).all()) == 1
    # dosyada etiket miktarı değişti: 'farkli', kendiliğinden seçili değil; seçilirse yeni versiyon
    degisik = _t(satirlar=[r_[:7] + [2] + r_[8:] if r_[5] == "ETK-1" else r_ for r_ in MAMUL_1] + MAMUL_2 + YARI)
    on = _post(c, "onizle", degisik, sid).json()
    g = {x["kod"]: x for x in on["urunler"]}
    assert (g["03.001"]["durum"], g["03.001"]["secili"], on["sayilar"]["farkli"], on["ozet"]["degisen"]) == ("farkli", False, 1, 1)
    r = _post(c, "uygula", degisik, sid, neden="etiket ikiye çıktı", urunler=["03.001", "03.002"])
    assert r.status_code == 200 and r.json()["uygulanan"] == [{"kod": "03.001", "versiyon": 2, "yeni_urun": False},
                                                              {"kod": "03.002", "versiyon": 1, "yeni_urun": False}]
    u = oturum.scalar(select(m.Urun).where(m.Urun.kod == "03.001"))
    assert [(x.versiyon, x.aktif) for x in rs.versiyonlar(oturum, u.id, sid)] == [(2, True), (1, False)]
    koli = {x.malzeme_kodu: x.miktar for x in _aktif(oturum, "03.002", sid).satirlar}
    assert koli["02.001"] == 12 and koli["HM-1"] == D("12") * D("0.197923") and koli["KOLI-1"] == 1   # mutlak miktar: 12 kavanozluk koli


def test_geri_al_receteler_ve_acilan_kartlar_onceki_haline_doner(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    dosya = _t(satirlar=T_AGAC)
    assert c.get(f"{A}/son-yukleme?senaryo={sid}").json()["son"] is None
    assert _post(c, "uygula", dosya, sid, neden="ilk", urunler=["03.001"]).status_code == 200
    degisik = _t(satirlar=[r_[:7] + [2] + r_[8:] if r_[5] == "ETK-1" else r_ for r_ in MAMUL_1] + YARI)
    assert _post(c, "uygula", degisik, sid, neden="ikinci", urunler=["03.001"]).status_code == 200
    assert _aktif(oturum, "03.001", sid).versiyon == 2
    assert "Canias ürün ağacından 1 ürün" in c.get(f"{A}/son-yukleme?senaryo={sid}").json()["son"]["ozet"]
    # ikinci yükleme geri alınır: v2 silinir, v1 yeniden aktif
    r = c.post(f"{A}/son-yuklemeyi-geri-al?senaryo={sid}", headers=H)
    assert r.status_code == 200, r.text
    rec = _aktif(oturum, "03.001", sid)
    assert rec.versiyon == 1 and {x.malzeme_kodu: x.miktar for x in rec.satirlar}["ETK-1"] == 1
    assert len(oturum.scalars(select(m.Recete)).all()) == 1
    # ilk yükleme geri alınır: reçete ve bu yüklemenin açtığı kart kalkar
    assert c.post(f"{A}/son-yuklemeyi-geri-al?senaryo={sid}", headers=H).status_code == 200
    assert oturum.scalars(select(m.Recete)).all() == [] and oturum.scalars(select(m.Urun)).all() == []
    assert c.post(f"{A}/son-yuklemeyi-geri-al?senaryo={sid}", headers=H).status_code == 404   # geri alınacak yükleme kalmadı


def test_mamul_olmayan_dosya_dongu_kilit_neden(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    r = _post(c, "onizle", _t(satirlar=T_SATIRLAR), sid)   # kodlar '03-1', '02-1': '03.' ön ekli mamul yok
    assert r.status_code == 422 and r.json()["kod"] == "mamul_yok" and "03." in r.json()["mesaj"]
    assert _post(c, "onizle", _t(satirlar=YARI), sid).status_code == 422
    assert _post(c, "onizle", b"bozuk", sid).status_code == 422
    dongu = [_tb("03.009", "Döngülü"), _ts("03.009", "Döngülü", 1, "15.001", "Ara A", 1),
             _tb("15.001", "Ara A"), _ts("15.001", "Ara A", 1, "15.002", "Ara B", 1),
             _tb("15.002", "Ara B"), _ts("15.002", "Ara B", 1, "15.001", "Ara A", 1)]
    dosya = _t(satirlar=T_AGAC + dongu)
    g = _post(c, "onizle", dosya, sid).json()
    assert [x["kod"] for x in g["urunler"]] == ["03.001"] and [x["kod"] for x in g["hatali"]] == ["03.009"]
    assert "döngü" in g["hatali"][0]["mesaj"] and g["sayilar"]["sorunlu"] == 1 and g["ozet"]["atlanan"] == 1
    assert any(x["kod"] == "03.009" and "döngü" in x["neden"] for x in g["ozet"]["sorunlu"])
    r = _post(c, "uygula", dosya, sid, neden="x", urunler=["03.001", "03.009"])   # sorunlu ürün seçilemez; hiçbiri yazılmaz
    assert r.status_code == 422 and "03.009" in r.json()["mesaj"] and oturum.scalars(select(m.Recete)).all() == []
    assert _post(c, "uygula", dosya, sid, neden="   ", urunler=["03.001"]).status_code == 422
    assert _post(c, "uygula", dosya, sid, urunler=["03.001"]).status_code == 422          # neden alanı yok
    assert _post(c, "uygula", dosya, sid, neden="x").status_code == 422                   # ürün seçilmedi
    assert oturum.scalars(select(m.Recete)).all() == [] and oturum.scalars(select(m.Urun)).all() == []
    assert c.post(f"/api/v1/senaryolar/{sid}/kilitle", json={"neden": "kapandı"}, headers=H).status_code == 200
    r = _post(c, "uygula", dosya, sid, neden="x", urunler=["03.001"])
    assert r.status_code == 409 and r.json()["hata"] == "kilitli"
    assert _post(c, "onizle", dosya, sid).status_code == 200   # önizleme kilitte de çalışır (salt okuma)


def test_derinlik_siniri(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    zincir = [_tb("03.050", "Derin"), _ts("03.050", "Derin", 1, "15.100", "Ara 0", 1)]
    for i in range(rag.DERINLIK_SINIRI):
        zincir += [_tb(f"15.{100 + i}", f"Ara {i}"), _ts(f"15.{100 + i}", f"Ara {i}", 1, f"15.{101 + i}", f"Ara {i + 1}", 1)]
    g = _post(c, "onizle", _t(satirlar=T_AGAC + zincir), sid).json()
    assert [x["kod"] for x in g["hatali"]] == ["03.050"] and "derin" in g["hatali"][0]["mesaj"]
    assert [x["kod"] for x in g["urunler"]] == ["03.001"]


def test_kartsiz_malzeme_ve_yari_mamul_sayilari(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    _malzeme(c, sid, "ETK-1", "1"); _malzeme(c, sid, "AMB-1", "5")
    ek = [_tb("03.004", "Yarı mamulsüz"), _ts("03.004", "Yarı mamulsüz", 1, "HM-1", "Taze biber", 0.5, "KG"),
          _tb("03.005", "İkili paket"), _ts("03.005", "İkili paket", 1, "02.001", "Biber 370", 1),
          _ts("03.005", "İkili paket", 2, "02.002", "Hıyar 370", 1), _ts("03.005", "İkili paket", 3, "ETK-1", "Etiket", 1),
          _tb("02.002", "Hıyar 370"), _ts("02.002", "Hıyar 370", 1, "AMB-1", "Kavanoz", 1),
          _ts("03.001", "Biber 370 etiketli", 1, "ETK-1", "Etiket", 5, "AD", 0, alt="01")]   # ikinci alternatif: '00' kullanılır
    r = _post(c, "onizle", _t(satirlar=T_AGAC + ek), sid)
    assert r.status_code == 200, r.text
    g = r.json()
    u = {x["kod"]: x for x in g["urunler"]}
    assert (u["03.001"]["kartsiz_malzeme"], u["03.004"]["kartsiz_malzeme"], u["03.005"]["kartsiz_malzeme"]) == (2, 1, 2)   # HM-1, TUZ-1
    assert u["03.001"]["alternatif"] == "00" and u["03.001"]["satir_sayisi"] == 6
    assert (u["03.004"]["yari_mamuller"], u["03.004"]["yari_mamul_kodu"]) == ([], None)
    assert (u["03.005"]["yari_mamuller"], u["03.005"]["yari_mamul_kodu"]) == (["02.001", "02.002"], None)
    s_ = g["sayilar"]
    assert (s_["urun"], s_["yari_mamulsuz"], s_["cok_yari_mamullu"], s_["kartsiz_malzeme"], s_["dosyadaki_urun_agaci"]) == (3, 1, 1, 2, 6)
    assert g["kartsiz_malzemeler"] == ["HM-1", "TUZ-1"]
    w = g["ozet"]["uyarilar"]
    assert any("2 malzemenin kartı yok" in x and "HM-1" in x and "Satın alma fiyat listesi" in x for x in w)
    assert any("1 ürünün reçetesinde '02.' yarı mamul yok" in x for x in w)
    assert any("birden çok '02.'" in x for x in w) and any("alternatifi var" in x for x in w)


def test_bozuk_satir_okuyucu_sorunlusu_onizlemede_gorunur(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    bozuk = [list(r) for r in T_AGAC]
    bozuk[2][7] = "yok"   # ETK-1 miktarı sayı değil: satır atlanır, sorunlu listesine düşer
    g = _post(c, "onizle", _t(satirlar=bozuk), sid).json()
    assert g["urunler"][0]["satir_sayisi"] == 5 and g["ozet"]["atlanan"] == 1 and g["ozet"]["sorunlu"][0]["kod"] == "03.001 / ETK-1"
    f = _post(c, "onizle", _f(satirlar=F_AGAC), sid).json()
    assert any("fire" in x.lower() and "BOMT05" in x for x in f["ozet"]["uyarilar"])   # okuyucunun fire / biçim uyarısı


def test_rol_satin_alma_recete_agaci_yazamaz():
    yol = "/api/v1/aktarim/recete-agaci"
    assert ks.yazabilir_mi("satin_alma", "POST", f"{yol}/onizle") is True        # salt okunur
    assert ks.yazabilir_mi("satin_alma", "POST", f"{yol}/uygula") is False
    assert ks.yazabilir_mi("satin_alma", "POST", f"{yol}/son-yuklemeyi-geri-al") is False
    assert ks.yazabilir_mi("muhasebe", "POST", f"{yol}/uygula") is True


def test_300_urunluk_dosyada_onizleme_hizli_ve_yanit_sinirli(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    satirlar = []
    for k in range(20):
        ad = f"Turşu {k}"
        satirlar += [_tb(f"16.{k:03d}", ad), _ts(f"16.{k:03d}", ad, 1, f"HM-{k}", "Hammadde", 0.95, "KG", 5),
                     _ts(f"16.{k:03d}", ad, 2, "TUZ-1", "Tuz", 0.05, "KG")]
    for i in range(300):
        y, u = f"02.{i:04d}", f"03.{i:04d}"
        satirlar += [_tb(y, f"Yarı {i}"), _ts(y, f"Yarı {i}", 1, f"16.{i % 20:03d}", "Turşu", 0.2, "KG", 4.17), _ts(y, f"Yarı {i}", 2, "AMB-1", "Kavanoz", 1),
                     _ts(y, f"Yarı {i}", 3, "KPK-1", "Kapak", 1), _ts(y, f"Yarı {i}", 4, "SAL-1", "Salamura", 0.15, "KG"),
                     _tb(u, f"Mamul {i}"), _ts(u, f"Mamul {i}", 1, y, f"Yarı {i}", 1), _ts(u, f"Mamul {i}", 2, "ETK-1", "Etiket", 1, "AD", 2),
                     _ts(u, f"Mamul {i}", 3, "KOLI-1", "Koli", 0.0833)]
    dosya = _t(satirlar=satirlar)
    t0 = time.perf_counter()
    r = _post(c, "onizle", dosya, sid)
    sure = time.perf_counter() - t0
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["sayilar"]["urun"] == 300 and g["sayilar"]["yeni_urun"] == 300 and all(x["satir_sayisi"] == 9 for x in g["urunler"])
    assert sure < 10, sure
    assert len(r.content) < 200_000, len(r.content)   # ürün başına özet; satır ayrıntısı yalnız `ornek` (en çok 40 satır) / `ayrinti`
    assert len(g["ornek"]["satirlar"]) <= rag.ORNEK_SATIR and g["ayrinti"] is None
    t0 = time.perf_counter()
    r = _post(c, "uygula", dosya, sid, neden="toplu", urunler=[x["kod"] for x in g["urunler"] if x["secili"]])
    assert r.status_code == 200 and r.json()["yeni_urun"] == 300 and time.perf_counter() - t0 < 30
    assert len(oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.islem == "agactan_aktar")).all()) == 1
    assert _post(c, "onizle", dosya, sid).json()["sayilar"]["ayni"] == 300


def test_kendini_bilesen_olarak_iceren_ara_urun_urunu_engellemez(istemci, oturum):
    """Gerçek dökümde görüldü: bir ara ürünün reçetesi kendi kodunu içeriyor (aynı kodun stoku işlenip yine aynı kod elde ediliyor).
    Bu bir döngü hatası değildir: kendi stoku düz malzeme satırı olarak yazılır, alt ağaç açılmaz, önizlemede uyarı çıkar."""
    c = istemci; sid = _senaryo(c)
    agac = [_tb("03.050", "Olgun turşu 370"), _ts("03.050", "Olgun turşu 370", 1, "16.050", "Olgun turşu", 0.5, "KG"),
            _tb("16.050", "Olgun turşu"), _ts("16.050", "Olgun turşu", 1, "16.050", "Olgun turşu", 0.9, "KG"),
            _ts("16.050", "Olgun turşu", 2, "30.001", "Tuz", 0.1, "KG")]
    g = _post(c, "onizle", _t(satirlar=agac), sid, ayrinti="03.050")
    assert g.status_code == 200, g.text
    g = g.json()
    assert [x["kod"] for x in g["urunler"]] == ["03.050"] and g["hatali"] == []
    satirlar = [(x["seviye"], x["malzeme_kodu"], D(x["miktar"]), x["dugum_tipi"]) for x in g["ayrinti"]["satirlar"]]
    assert satirlar[0][:2] == (0, "16.050") and satirlar[0][3] == "ara_mamul"
    assert satirlar[1][:3] == (1, "16.050", D("0.45")) and satirlar[1][3] != "ara_mamul"   # kendi stoku: 0,5 × 0,9, düz malzeme
    assert satirlar[2][:3] == (1, "30.001", D("0.05")) and len(satirlar) == 3                # ikinci kez açılmadı
    assert any("kendisini bileşen olarak içeriyor" in u and "16.050" in u for u in g["ozet"]["uyarilar"])


def test_satiri_atlanan_urun_eksik_isaretlenir_ve_secili_gelmez(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    tam = _post(c, "onizle", _t(satirlar=T_AGAC), sid).json()
    assert all(u["eksik_satir"] == 0 for u in tam["urunler"]) and tam["sayilar"]["eksik_receteli"] == 0
    bozuk = [list(r) for r in T_AGAC]
    bozuk[2][7] = "yok"   # 03.001 altında ETK-1 miktarı okunamıyor: satır atlanır, reçete bir satır eksik kalır
    g = _post(c, "onizle", _t(satirlar=bozuk), sid).json()
    u = next(x for x in g["urunler"] if x["kod"] == "03.001")
    assert u["eksik_satir"] == 1 and u["secili"] is False and u["durum"] == "yeni_urun"
    assert g["sayilar"]["eksik_receteli"] == 1
    assert any("reçetesi EKSİK" in x and "03.001" in x for x in g["ozet"]["uyarilar"])


def test_eksik_receteli_urun_secilse_de_yazilmaz(istemci, oturum):
    # Kural 3 (docs/12-03-2026-risksiz-yukleme-tasarim.md): eksik reçete her hesapta yanlış maliyet üretir; onayla da yüklenmez
    c = istemci; sid = _senaryo(c)
    bozuk = [list(r) for r in T_AGAC]
    bozuk[2][7] = "yok"   # 03.001 altında ETK-1 miktarı okunamıyor
    r = _post(c, "uygula", _t(satirlar=bozuk), sid, neden="deneme", urunler=["03.001"])
    assert r.status_code == 422 and r.json()["kod"] == "eksik_recete" and "03.001" in r.json()["mesaj"], r.text
    assert _aktif(oturum, "03.001", sid) is None   # hiçbir şey yazılmadı


# ---------------------------------------------------------------- 04.12.2026 bağımsız denetim bulguları (kural 3)
def test_bomt05_yari_mamul_blok_basligi_okunamazsa_mamul_eksik_sayilir(istemci, oturum):
    # Blok başlığının miktarı okunamayan yarı mamulün ağacı hiç yazılmaz; onu içeren mamulde yaprak gibi görünür: reçete eksiktir
    c = istemci; sid = _senaryo(c)
    bozuk = [list(r) for r in F_AGAC]
    bozuk[3][5] = "yok"   # 02.001 blok başlığının miktarı
    g = _post(c, "onizle", _f(satirlar=bozuk), sid).json()
    u = next(x for x in g["urunler"] if x["kod"] == "03.001")
    assert u["eksik_satir"] >= 1 and u["secili"] is False and g["sayilar"]["eksik_receteli"] == 1, u
    r = _post(c, "uygula", _f(satirlar=bozuk), sid, neden="deneme", urunler=["03.001"])
    assert r.status_code == 422 and r.json()["kod"] == "eksik_recete", r.text
    assert _aktif(oturum, "03.001", sid) is None


def test_sorunlu_listesi_sinirindan_sonraki_okunamayan_satir_da_eksik_sayilir(istemci, oturum, monkeypatch):
    from backend.servisler import smm_excel_okuyucu as sx
    monkeypatch.setattr(sx, "SORUNLU_SINIRI", 3)
    c = istemci; sid = _senaryo(c)
    # önce 5 bozuk satırlı başka bir ürün (liste 3'te kesilir), sonra üst satırı bozuk 03.001
    once = [_tb("03.900", "Dolgu")] + [_ts("03.900", "Dolgu", i, f"X-{i}", "x", "yok") for i in range(1, 6)]
    bozuk = [list(r) for r in T_AGAC]
    bozuk[2][7] = "yok"
    g = _post(c, "onizle", _t(satirlar=once + bozuk), sid).json()
    u = next(x for x in g["urunler"] if x["kod"] == "03.001")
    assert u["eksik_satir"] == 1 and u["secili"] is False, u
    r = _post(c, "uygula", _t(satirlar=once + bozuk), sid, neden="deneme", urunler=["03.001"])
    assert r.status_code == 422 and r.json()["kod"] == "eksik_recete", r.text
