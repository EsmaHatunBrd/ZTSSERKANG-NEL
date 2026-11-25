"""Yarım kalan üç analizin tamamlanması (11-25-2026), uydurma sezon kitabıyla (test-dongusu/excel; test-dongusu/uret.py üretir):
1. Geçmiş kayıtlar kıyasında "farkın kaynağı": aynı ürünün iki kayıtlı hesabı arasındaki fark, kayıtların girdi anlık görüntüsüyle zincirleme
   ikameyle kaynaklara bölünür (Bütçe vs Gerçekleşen ile aynı yöntem); kaynakların toplamı = fark.
2. Zam etkisi / ya olursa: yıllık etki = birim etki x geçen yılın satış adedi; kavanoz 370 ml %15 zammı yıllık 8.203.636,36 TL
   (test-dongusu/11-16-2026-beklenen-sapmalar.json › sok.kavanoz_yillik_tl).
3. Veri Kontrolü › Eksik fiyattan etkilenen ürün: tahmin yalnız dayanak varsa (başka çalışmanın geçerli fiyatı ya da bu çalışmanın eski
   fiyat kaydı); tahmin, hesap motorunun dayanak fiyatıyla geçici yeniden çalıştırılmasıdır (fiyat gerçekten girilince aynı fark çıkar)."""
import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.depo import modeller as m
from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi, oturum_ver
from backend.servisler import (analiz_servisi as an, arsiv_servisi as ar, fiyat_servisi, hesap_servisi as hs, import_servisi as ims,
                               parametre_servisi, tutarlilik_servisi as ts)
from backend.uygulama import uygulama_olustur

KOK = Path(__file__).resolve().parents[2]
EXCEL = KOK / "test-dongusu" / "excel"
BUTCE = EXCEL / "11-16-2026-sezon-fiyat-calismasi-butce.xlsx"
SATIS = EXCEL / "11-16-2026-sezon-satis-gecmisi.xlsx"
BEK = KOK / "test-dongusu" / "11-16-2026-beklenen-sapmalar.json"
TARIH = date(2026, 10, 21)
SONRA = date(2026, 11, 2)
KAVANOZ = "99.20.001"
FIYATSIZ = ("99.11.010", "99.20.015")
A = "/api/v1"

pytestmark = pytest.mark.skipif(not (BUTCE.exists() and SATIS.exists() and BEK.exists()), reason="uydurma sezon kitabı yok: test-dongusu/uret.py")


@pytest.fixture(scope="module")
def ortam():
    """İki çalışma aynı bütçe kitabından: B (Bütçe) ve G (Güncel). İkisinde de FIYATSIZ malzemelerin fiyatı yok; satış geçmişi yüklü."""
    engine = motor_olustur("sqlite://"); Base.metadata.create_all(engine)
    s = oturum_fabrikasi(engine)()
    b = ims.excel_tam_yukle(s, BUTCE, "2026-2027", "Bütçe")["senaryo_id"]
    g = ims.excel_tam_yukle(s, BUTCE, "2026-2027", "Güncel", kartlari_guncelle=False)["senaryo_id"]
    s.commit()
    app = uygulama_olustur()
    app.dependency_overrides[oturum_ver] = lambda: s
    c = TestClient(app)
    r = c.post(f"{A}/satis-gecmisi/yukle", files={"dosya": (SATIS.name, SATIS.read_bytes())}, headers={"X-Kullanici": "esma"})
    assert r.status_code == 200, r.text
    yield s, c, b, g
    s.close()


def _maliyet(s, kod, sid, t=TARIH) -> D:
    return hs.hesapla(s, kod, sid, t).sonuc.finansman_dahil_maliyet_tl


# ------------------------------------------------------------------ 2. zam etkisi yıllık toplam
def test_zam_etkisi_yillik_toplam_beklenen_degerle(ortam):
    s, _, b, _ = ortam
    bek = json.loads(BEK.read_text(encoding="utf-8"))
    z = an.zam_etkisi(s, b, KAVANOZ, D("0.15"), TARIH)
    assert z["kayitlar"] and all(x["hata"] is None for x in z["kayitlar"])
    for x in z["kayitlar"]:
        assert x["yillik_adet"] is not None
        assert D(x["yillik_etki"]) == D(x["fark_tl"]) * D(x["yillik_adet"])
        assert abs(D(x["fark_tl"]) - D(bek["urunler"][x["kod"]]["guncel_sok_sonrasi"]["kavanoz_zammi_tl"])) < D("0.000001")
    assert sorted(D(x["yillik_adet"]) for x in z["kayitlar"]) == [D(960000), D(1080000), D(3600000)]
    toplam = D(z["ozet"]["yillik_etki_toplam"])
    assert toplam == sum(D(x["yillik_etki"]) for x in z["kayitlar"])
    assert abs(toplam - D(bek["sok"]["kavanoz_yillik_tl"])) < D("0.01")      # 1,4545 TL x 5.640.000 = 8.203.636,36 TL
    assert z["ozet"]["adetsiz_urun"] == 0


def test_ya_olursa_ayni_yillik_alanlar(ortam):
    s, c, b, _ = ortam
    r = c.get(f"{A}/analiz/ya-olursa", params={"senaryo": b, "ambalaj": "0.10"})
    assert r.status_code == 200, r.text
    y = r.json()
    hesaplanan = [x for x in y["kayitlar"] if x["hata"] is None]
    adetli = [x for x in hesaplanan if x["yillik_adet"] is not None]
    assert adetli and all(D(x["yillik_etki"]) == D(x["fark_tl"]) * D(x["yillik_adet"]) for x in adetli)
    assert all(x["yillik_etki"] is None for x in hesaplanan if x["yillik_adet"] is None)
    assert D(y["ozet"]["yillik_etki_toplam"]) == sum((D(x["yillik_etki"]) for x in adetli), D(0))
    assert y["ozet"]["adetsiz_urun"] == len(hesaplanan) - len(adetli)


# ------------------------------------------------------------------ 3. eksik fiyatın tahmini etkisi
def _etki(s, sid) -> dict:
    k = {x["kod"]: x for x in ts.kontroller(s, sid, TARIH)["kontroller"]}
    return k["eksik_fiyat_etkisi"]


def test_eksik_fiyat_tahmini_dayanaga_gore(ortam):
    s, _, b, g = ortam
    # a) Hiçbir çalışmada fiyat yok: tahmin yapılmaz
    e = _etki(s, g)
    assert e["durum"] == "dikkat" and e["ogeler"]
    assert all("tahmin yok: başka fiyat kaydı bulunamadı" in o["aciklama"] for o in e["ogeler"])
    assert "Tahmini toplam" not in e["aciklama"]
    assert an.eksik_fiyat_dayanaklari(s, g, set(FIYATSIZ), TARIH) == {}

    # b) Bu çalışmada eski tarihli fiyat kaydı (sonra 0'a çekilmiş): dayanak eski kayıt
    fiyat_servisi.fiyat_ekle(s, g, FIYATSIZ[0], D("60"), date(2026, 7, 1), "test: eski fiyat", olusturan="test")
    fiyat_servisi.fiyat_ekle(s, g, FIYATSIZ[0], D("0"), date(2026, 8, 1), "test: fiyat kaldırıldı", olusturan="test")
    s.flush()
    d = an.eksik_fiyat_dayanaklari(s, g, set(FIYATSIZ), TARIH)
    assert set(d) == {FIYATSIZ[0]} and d[FIYATSIZ[0]]["kaynak"] == "eski_kayit" and d[FIYATSIZ[0]]["fiyat"] == D("60")
    e = _etki(s, g)
    assert any("eski fiyatı 60,00 TL" in o["aciklama"] and "tahmini eksik maliyet ≈" in o["aciklama"] for o in e["ogeler"])
    assert any(f"{FIYATSIZ[1]} için tahmin yok" in o["aciklama"] or "tahmin yok: başka fiyat kaydı bulunamadı" in o["aciklama"] for o in e["ogeler"])

    # c) Başka çalışmada geçerli fiyat: dayanak o çalışma (eski kayıttan önce gelir)
    for kod, f in ((FIYATSIZ[0], "68.00"), (FIYATSIZ[1], "0.35")):
        fiyat_servisi.fiyat_ekle(s, b, kod, D(f), date(2026, 9, 1), "test: satın alma fiyatı", olusturan="test")
    s.flush()
    d = an.eksik_fiyat_dayanaklari(s, g, set(FIYATSIZ), TARIH)
    assert {k: (v["kaynak"], v["fiyat"], v["senaryo_id"]) for k, v in d.items()} == {
        FIYATSIZ[0]: ("baska_calisma", D("68.00"), b), FIYATSIZ[1]: ("baska_calisma", D("0.35"), b)}
    e = _etki(s, g)
    assert e["ogeler"] and all("tahmini eksik maliyet ≈" in o["aciklama"] and "Bütçe (2026-2027) fiyatı" in o["aciklama"] for o in e["ogeler"])
    assert all("tahmin yok" not in o["aciklama"] for o in e["ogeler"])
    assert "Tahmini toplam" in e["aciklama"] and "kesin değildir" in e["aciklama"]

    # Tahmin = fiyat gerçekten girilince oluşan maliyet farkı (motor aynı kurallarla çalıştı: enflasyon/kur, fire, finansman)
    sonuclar = {kod: c for kod, c in hs.toplu_hesapla(s, g, TARIH) if not isinstance(c, Exception)}
    fiyatsiz = {kod: {r.kod for r in c.sonuc.satirlar if r.grup == "malzeme" and r.kod in FIYATSIZ} for kod, c in sonuclar.items()}
    etkiler = an.eksik_fiyat_etkisi(s, g, [(k, sonuclar[k], v) for k, v in fiyatsiz.items() if v], TARIH)
    assert etkiler and all(x["tahmini_eksik_tl"] is not None and x["tahmini_eksik_tl"] > 0 for x in etkiler)
    once = {x["kod"]: x["maliyet_tl"] for x in etkiler}
    nested = s.begin_nested()
    for kod, f in ((FIYATSIZ[0], "68.00"), (FIYATSIZ[1], "0.35")):
        fiyat_servisi.fiyat_ekle(s, g, kod, D(f), date(2026, 9, 1), "test: gerçek fiyat", olusturan="test")
    s.flush()
    for x in etkiler:
        assert _maliyet(s, x["kod"], g) - once[x["kod"]] == x["tahmini_eksik_tl"]
        if x["yillik_adet"] is not None:
            assert x["tahmini_yillik_tl"] == x["tahmini_eksik_tl"] * x["yillik_adet"]
    nested.rollback()


# ------------------------------------------------------------------ 1. geçmiş kayıtlar: farkın kaynağı
def test_arsiv_kiyas_farkin_kaynagi_fiyat_ve_kur(ortam):
    s, c, b, _ = ortam
    bek = json.loads(BEK.read_text(encoding="utf-8"))["urunler"]["03.99.001"]["guncel_sok_sonrasi"]
    r1 = c.post(f"{A}/urunler/03.99.001/hesaplar", json={"senaryo_id": b, "tarih": TARIH.isoformat()}, headers={"X-Kullanici": "esma"})
    assert r1.status_code == 201, r1.text
    fiyat_servisi.fiyat_ekle(s, b, KAVANOZ, D("7.36"), date(2026, 11, 1), "test: kavanoz zammı %15", olusturan="test")
    parametre_servisi.deger_ekle(s, b, "kur.USD", D("45.36"), date(2026, 11, 1), "test: USD +%8", olusturan="test")
    s.commit()
    r2 = c.post(f"{A}/urunler/03.99.001/hesaplar", json={"senaryo_id": b, "tarih": SONRA.isoformat()}, headers={"X-Kullanici": "esma"})
    assert r2.status_code == 201, r2.text
    k = c.get(f"{A}/arsiv/kiyas", params={"hesap_a": r1.json()["id"], "hesap_b": r2.json()["id"]}).json()
    assert k["ayristirma_notu"] is None and k["ayristirma"]
    adim = {x["kaynak"]: D(x["fark"]) for x in k["ayristirma"]}
    assert list(adim) == ["fiyat", "recete", "uretim", "gider", "kur", "enflasyon", "diger"]
    toplam = D(k["toplam_fark"])
    maliyet = {t["alan"]: t for t in k["toplamlar"]}["finansman_dahil_maliyet_tl"]
    assert toplam == D(maliyet["b"]) - D(maliyet["a"]) == D(maliyet["fark"])
    assert sum(adim.values()) == toplam                                 # kaynakların toplamı = fark (tam)
    assert adim["fiyat"] > 0 and abs(adim["fiyat"] - D(bek["kavanoz_zammi_tl"])) < D("0.000001")
    assert adim["kur"] > 0 and abs(adim["kur"] - D(bek["usd_artisi_tl"])) < D("0.000001")
    assert all(adim[x] == 0 for x in ("recete", "uretim", "gider", "enflasyon", "diger"))


def test_arsiv_kiyas_farkli_calisma_ayni_urun_ve_farkli_urun(ortam):
    s, c, b, g = ortam
    h = {}
    for kod, sid in (("03.99.001", g), ("03.99.001", b), ("03.99.002", b)):
        r = c.post(f"{A}/urunler/{kod}/hesaplar", json={"senaryo_id": sid, "tarih": SONRA.isoformat()}, headers={"X-Kullanici": "esma"})
        assert r.status_code == 201, r.text
        h[(kod, sid)] = r.json()["id"]
    k = c.get(f"{A}/arsiv/kiyas", params={"hesap_a": h[("03.99.001", g)], "hesap_b": h[("03.99.001", b)]}).json()
    assert k["uyari"] == "Farklı senaryolardan kayıtlar kıyaslanıyor." and k["ayristirma"] and k["ayristirma_notu"] is None
    assert sum(D(x["fark"]) for x in k["ayristirma"]) == D(k["toplam_fark"])
    k = c.get(f"{A}/arsiv/kiyas", params={"hesap_a": h[("03.99.001", b)], "hesap_b": h[("03.99.002", b)]}).json()
    assert k["ayristirma"] is None and k["ayristirma_notu"] == ar.AYRISTIRMA_YOK_FARKLI_URUN and k["toplam_fark"] is not None


def test_arsiv_ayristirma_kalan_digere_yazilir(ortam):
    """Anlık görüntüden yeniden hesap kayıtlı sonuçtan farklıysa (ör. kayıttan sonra hesap kuralı değişti) kalan 'Diğer'e eklenir."""
    s, c, b, _ = ortam
    ids = [c.post(f"{A}/urunler/03.99.001/hesaplar", json={"senaryo_id": b, "tarih": t.isoformat()}, headers={"X-Kullanici": "esma"}).json()["id"]
           for t in (TARIH, SONRA)]
    ha, hb = s.get(m.MaliyetHesabi, ids[0]), s.get(m.MaliyetHesabi, ids[1])
    hb.sonuc_snapshot = {**hb.sonuc_snapshot, "finansman_dahil_maliyet_tl": str(D(hb.sonuc_snapshot["finansman_dahil_maliyet_tl"]) + D("0.5"))}
    adimlar, toplam, notu = ar.farkin_kaynagi(ha, hb, True)
    assert notu is None and sum(x["fark"] for x in adimlar) == toplam
    assert {x["kaynak"]: x["fark"] for x in adimlar}["diger"] == D("0.5")
    eksik = {**ha.girdi_snapshot}; del eksik["oranlar"]
    ha.girdi_snapshot = eksik
    assert ar.farkin_kaynagi(ha, hb, True) == (None, toplam, ar.AYRISTIRMA_YOK_GIRDI)
    s.rollback()
