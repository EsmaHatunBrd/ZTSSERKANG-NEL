"""Risksiz yükleme, kural 4: mutabakat (dosyadaki toplam = yazılacak + atlananlar). Dosyalar bellekte üretilen uydurma küçük kitaplardır;
beklenen rakamlar elle hesaplanmıştır."""
from decimal import Decimal as D_
from io import BytesIO

import pytest
from openpyxl import Workbook

from backend.servisler import mutabakat as mb
from backend.servisler.hatalar import DogrulamaHatasi
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_canias_raporlari import (DETAY, EKIM, EYLUL, _onizle, _stok, _tur, _yukle, alim_detay, alim_ozet, satis_raporu,
                                                     stok_detay, stok_ozet)
from tests.backend.test_smm_veri import _ekim
from tests.backend.test_smm_recete import BASLIK as TBL_BASLIK
from tests.backend.test_urun_agaci_finallist import finallist
from tests.backend.test_yukleme_guvenligi_smm import _iade, _mizan, _sayim


# ---------------------------------------------------------------- çekirdek
def test_mutabakat_toplar_ve_tutar():
    x = mb.Mutabakat("TL")
    for v in (D_("100"), D_("60.50"), None, D_("7")):
        x.ham(v)
    x.yaz(D_("100"))
    x.atla("donem_disi", D_("60.50"))
    x.atla("okunamadi", None)
    x.atla("toplam_satiri", D_("7"))
    x.kalem = 1
    s = x.sozluk()
    assert x.tutuyor and s["tutuyor"] is True and (s["fark"]["satir"], D_(s["fark"]["toplam"])) == (0, 0)
    assert s["dosyada"] == {"satir": 3, "toplam": "160.50"}          # toplam satırı "dosyada" rakamına katılmaz
    assert s["yazilacak"] == {"satir": 1, "kalem": 1, "toplam": "100"}
    assert [(a["neden"], a["satir"], a["toplam"]) for a in s["atlanan"]] == [("donem_disi", 1, "60.50"), ("okunamadi", 1, "0"),
                                                                             ("toplam_satiri", 1, "7")]
    assert s["atlanan"][0]["etiket"] == "dönem dışı"
    mb.denetle(x)   # tutuyorsa sessiz


def test_mutabakat_sessiz_elenen_satir_farki_gosterir_ve_reddedilir():
    x = mb.Mutabakat("TL")
    x.ham(D_("100")); x.ham(D_("40"))
    x.yaz(D_("100"))               # ikinci satır hiçbir kutuya konmadı
    assert not x.tutuyor and x.sozluk()["fark"] == {"satir": 1, "toplam": "40"}
    with pytest.raises(DogrulamaHatasi) as h:
        mb.denetle(x)
    assert h.value.kod == "mutabakat_farki" and "1 satır" in h.value.mesaj and h.value.alanlar["mutabakat"]["tutuyor"] is False


def test_mutabakat_yazilan_deger_sutundakinden_farkliysa_tutmaz():
    x = mb.Mutabakat("miktar")
    x.ham(D_("10")); x.yaz(D_("9"))
    assert not x.tutuyor and x.fark_satir == 0 and x.fark_toplam == 1


def test_mutabakat_satir_biriminde_yalniz_satir_sayilir_ve_bilinmeyen_neden_reddedilir():
    x = mb.Mutabakat("satir")
    x.ham(); x.ham(); x.yaz(); x.atla("yinelenen")
    s = x.sozluk()
    assert x.tutuyor and s["dosyada"] == {"satir": 2, "toplam": None} and s["atlanan"][0]["toplam"] is None
    with pytest.raises(ValueError):
        x.atla("uydurma_neden")
    with pytest.raises(ValueError):
        mb.Mutabakat("kg")
    mb.denetle(None)   # mutabakatı olmayan okuyucu: denetim yok


# ---------------------------------------------------------------- SMM alım: Canias Alımlar Detay
HIZMET = ("A1", EKIM, "H.NAK", 1, "AD", 100, 100, None, None)   # hizmet kodu: stoklu malzeme değil, alınmaz


def _m(c, did, kaynak, dosya, masraf=None):
    r = _onizle(c, did, kaynak, dosya, masraf)
    assert r.status_code == 200, r.text
    return r.json()["mutabakat"]


def _atlanan(mu) -> dict:
    return {a["neden"]: (a["satir"], None if a["toplam"] is None else D_(a["toplam"])) for a in mu["atlanan"]}


def test_alim_detay_mutabakati_masraf_dahil(istemci):  # noqa: F811
    did = _ekim(istemci)
    mu = _m(istemci, did, "alim", alim_detay(DETAY + [HIZMET]))
    # satırlar (net + masraf + diğer): 710 | 72,50 | 60 (eylül) | 20,75 | 100 (hizmet) = 963,25
    assert mu["birim"] == "TL" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (5, D_("963.25"))
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (3, 2, D_("803.25"))
    assert _atlanan(mu) == {"donem_disi": (1, D_("60")), "hizmet_kodu": (1, D_("100"))}
    assert (mu["fark"]["satir"], D_(mu["fark"]["toplam"])) == (0, 0)


def test_alim_detay_mutabakati_masraf_haric_ve_yukleme_sonucunda(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = alim_detay(DETAY + [HIZMET])
    mu = _m(istemci, did, "alim", dosya, masraf=False)
    assert (D_(mu["dosyada"]["toplam"]), D_(mu["yazilacak"]["toplam"]), mu["tutuyor"]) == (D_("950.50"), D_("790.50"), True)
    r = _yukle(istemci, did, "alim", dosya, masraf=False)
    assert r.status_code == 200, r.text
    y = r.json()["yukleme"]["mutabakat"]
    assert y["tutuyor"] is True and D_(y["yazilacak"]["toplam"]) == D_("790.50")
    st = _stok(istemci, did)   # yazılan toplam, kalemlere yazılan tutarların toplamına eşit
    assert D_(st["HM-1"]["alim_tutar"]) + D_(st["ETK-1"]["alim_tutar"]) == D_("790.50")


def test_alim_detay_okunamayan_ve_kodu_bos_satirlar_kutularinda(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, None, None), ("A1", EKIM, "AMB-1", "abc", "AD", 1, 1, None, None),
                        ("A1", EKIM, "ETK-1", 1, "AD", 1, None, None, None), ("A1", EKIM, None, 1, "AD", 1, 1, None, None)])
    mu = _m(istemci, did, "alim", dosya)
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"]), D_(mu["yazilacak"]["toplam"]), mu["tutuyor"]) == (4, 702, 700, True)
    assert _atlanan(mu) == {"okunamadi": (2, D_("1")), "kodu_bos": (1, D_("1"))}   # tutarı boş satır toplama 0 girer


def test_alim_ozet_mutabakati(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = alim_ozet([("HM-1", 100, "KG", 0.8333, "USD", 39.93, 0.41), ("AMB-1", 3, "AD", 1.115, "TL", 1.115, 0),
                       ("H.BAKIM", 1, "AD", 10, "TL", 10, 0)])
    mu = _m(istemci, did, "alim", dosya)   # 4.034,00 + 3,35 + 10,00 (hizmet)
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"]), D_(mu["yazilacak"]["toplam"]), mu["tutuyor"]) == (3, D_("4047.35"), D_("4037.35"), True)
    assert _atlanan(mu) == {"hizmet_kodu": (1, D_("10.00"))}


def test_okuyucu_bir_satiri_sessizce_elerse_onizleme_farki_gosterir_ve_yukleme_reddedilir(istemci, monkeypatch):  # noqa: F811
    """Okuyucu hatası benzetimi: hizmet kodu satırı hiçbir kutuya konmuyor. Fark görünür; yazan istek 422, veri değişmez."""
    did = _ekim(istemci)
    dosya = alim_detay(DETAY + [HIZMET])
    gercek = mb.Mutabakat.atla
    monkeypatch.setattr(mb.Mutabakat, "atla", lambda self, neden, deger=None: None if neden == "hizmet_kodu" else gercek(self, neden, deger))
    mu = _m(istemci, did, "alim", dosya)
    assert mu["tutuyor"] is False and (mu["fark"]["satir"], D_(mu["fark"]["toplam"])) == (1, 100)
    onceki = _stok(istemci, did)
    r = _yukle(istemci, did, "alim", dosya, onay=True, sorunlu_onay=True)   # onaylar bu farkı geçiremez
    assert r.status_code == 422 and r.json()["kod"] == "mutabakat_farki", r.text
    assert _stok(istemci, did) == onceki


# ---------------------------------------------------------------- SMM sayım: Canias Stok Raporu (kod bazında toplanır)
def test_canias_stok_ozet_mutabakati_toplam_satiri_ve_sifir_kartsiz(istemci):  # noqa: F811
    did = _ekim(istemci)
    mu = _m(istemci, did, "sayim", stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", "abc"), ("YENI-0", "KG", 0)], genel_toplam=30))
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (3, 30)          # 'Genel Toplam' satırı dosya rakamına katılmaz
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (1, 1, 30)
    assert _atlanan(mu) == {"sifir_kartsiz": (1, D_("0")), "okunamadi": (1, D_("0")), "toplam_satiri": (1, D_("30"))}


def test_canias_stok_detay_mutabakati_depo_satirlari_kaleme_toplanir(istemci):  # noqa: F811
    did = _ekim(istemci)
    mu = _m(istemci, did, "sayim", stok_detay([("D1", "HM-1", "P1", 10), ("D2", "HM-1", "P2", -4), ("D1", "ETK-1", "P1", 5),
                                               ("D1", "YENI-0", "P1", 3), ("D2", "YENI-0", "P2", -3)]))
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"]), mu["tutuyor"]) == (5, 11, True)
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (3, 2, 11)   # HM-1 = 6 (iki depo), ETK-1 = 5
    assert _atlanan(mu) == {"sifir_kartsiz": (2, D_("0"))}   # iki depo satırı birbirini götürüyor: toplam 0, kalemi yok


# ---------------------------------------------------------------- SMM satış: Canias Satış Raporu
def test_canias_satis_mutabakati_her_satir_bir_kutuda(istemci):  # noqa: F811
    did = _ekim(istemci)
    _tur(istemci, did, "03-1", "0003-Mamul")
    dosya = satis_raporu([("F01", EKIM, "HM-1", 5), ("F21", EKIM, "HM-1", 2), ("F05", EKIM, "01-1", 3), ("F01", EKIM, "03-1", 7),
                          ("F01", EKIM, "ZZZ-9", 1), ("F01", EYLUL, "HM-1", 4), ("F01", EKIM, "AMB-1", -1), ("F01", EKIM, "03-2", 1)])
    mu = _m(istemci, did, "satis", dosya)
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (8, 22)
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (3, 2, 10)   # HM-1 = 7, 01-1 = 3
    a = _atlanan(mu)
    assert (a["donem_disi"], a["eksi_miktar"], a["karti_yok"]) == ((1, D_("4")), (1, D_("-1")), (1, D_("1")))
    # mamul (03-1) ve mamul ya da türü boş (03-2): satışı 620'den bulunur, bu kaynaktan alınmaz
    assert sum(a.get(n, (0, 0))[0] for n in ("mamul", "turu_bos")) == 2 and sum(a.get(n, (0, 0))[1] for n in ("mamul", "turu_bos")) == 8
    assert set(a) <= {"donem_disi", "eksi_miktar", "karti_yok", "mamul", "turu_bos"}


# ---------------------------------------------------------------- SMM şablon düzeni (kalem dosyası)
def test_sablon_iade_mutabakati_tutar_sutunuyla(istemci):  # noqa: F811
    did = _ekim(istemci)
    mu = _m(istemci, did, "iade", _iade([("HM-1", 5, 100), ("AMB-1", 2, "x"), ("ETK-1", 1, 40)]))
    assert mu["birim"] == "TL" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (3, 140)
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (2, 2, 140)
    assert _atlanan(mu) == {"okunamadi": (1, D_("0"))}


def test_sablon_sayim_mutabakati_miktarla(istemci):  # noqa: F811
    did = _ekim(istemci)
    mu = _m(istemci, did, "sayim", _sayim([("HM-1", 30), ("AMB-1", "abc"), (None, 42), ("ETK-1", None)]))
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"]), D_(mu["yazilacak"]["toplam"])) == (4, 72, 30)
    assert _atlanan(mu) == {"okunamadi": (1, D_("0")), "kodu_bos": (1, D_("42")), "miktari_bos": (1, D_("0"))}


# ---------------------------------------------------------------- SMM mizanlar (Bakiye sütunu, TL)
def test_gider_mizani_mutabakati_kapsam_disi_yinelenen_okunamayan(istemci):  # noqa: F811
    did = _ekim(istemci)
    mu = _m(istemci, did, "gider_mizan", _mizan([("710", 10), ("720", 2000), ("720.01", 5), ("730", 3000), ("720", 7), ("740", "x"), (None, 5015)]))
    assert mu["birim"] == "TL" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (7, 10037)
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (3, 3, 5010)   # 710 + 720 + 730
    assert _atlanan(mu) == {"kapsam_disi": (1, D_("5")), "yinelenen": (1, D_("7")), "okunamadi": (1, D_("0")), "kodu_bos": (1, D_("5015"))}


def test_stok_mizani_mutabakati_ve_yukleme_sonucunda(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = _mizan([("150.01.001", 400), ("151.04.002", 150), ("320.01", 99)], sayfa="stok mizani")
    mu = _m(istemci, did, "stok_mizan", dosya)
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"]), D_(mu["yazilacak"]["toplam"]), mu["tutuyor"]) == (3, 649, 550, True)
    assert _atlanan(mu) == {"kapsam_disi": (1, D_("99"))}
    r = _yukle(istemci, did, "stok_mizan", dosya)
    assert r.status_code == 200, r.text
    assert D_(r.json()["yukleme"]["mutabakat"]["yazilacak"]["toplam"]) == 550


# ---------------------------------------------------------------- SMM reçete dökümü (TBLRESULT: miktar; FINALLIST: satır)
def _tblresult(satirlar: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "TBLRESULT"
    ws.append(TBL_BASLIK)
    for r in satirlar:
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _ts(kod, mal, miktar):   # tüketim satırı
    return ["00", kod, "Ürün", 1, 2, mal, mal, miktar, "KG", 0, None]


def _tb(kod):                # ürün başlık satırı
    return [None, kod, "Ürün", 0, 0, None, None, 0, None, 0, 0]


TBL = [_tb("01-1"), _ts("01-1", "HM-1", 0.5), _ts("01-1", "AMB-1", "abc"), _ts(None, "ETK-1", 3), _tb("02-1"), _ts("02-1", "01-1", 0.2)]
BOZUK_SEVIYE = ["x?", "10-1", "HM-9", "Bozuk seviye", "00", 1, "KG", None, 1]


def _recete(c, yol, dosya, **veri):
    return c.post(f"/api/v1/smm/receteler/{yol}", files={"dosya": ("recete.xl" + "sx", dosya)}, data=veri)


def test_tblresult_mutabakati_miktarla(istemci):  # noqa: F811
    r = _recete(istemci, "onizle", _tblresult(TBL))
    assert r.status_code == 200, r.text
    mu = r.json()["mutabakat"]
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (4, D_("3.7"))   # iki ürün başlık satırı veri satırı değil
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"], D_(mu["yazilacak"]["toplam"])) == (2, 2, D_("0.7"))
    assert _atlanan(mu) == {"kodu_bos": (1, D_("3")), "okunamadi": (1, D_("0"))}


def test_finallist_mutabakati_satir_sayisiyla(istemci):  # noqa: F811
    ekstra = [BOZUK_SEVIYE,                                                                        # seviye tanınmadı
              ["03-1", "0 - 10.000.000", "03-1", "Biber 370 etiketli", "00", 1, "AD", None, 1],   # aynı ürünün ikinci açılımı
              ["0*", "50-2", "ETK-1", "Etiket", "00", 1, "AD", None, 1],                           # onun alt satırı
              ["Toplam", None, None, None, None, 5, None, None, None]]                             # kodu boş
    r = _recete(istemci, "onizle", finallist(ekstra))
    assert r.status_code == 200, r.text
    mu = r.json()["mutabakat"]
    assert mu["birim"] == "satir" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], mu["dosyada"]["toplam"]) == (9, None)   # 12 dolu satır - 3 ürün satırı
    assert (mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"]) == (5, 3)
    assert _atlanan(mu) == {"yinelenen": (2, None), "kodu_bos": (1, None), "okunamadi": (1, None)}


def test_recete_okuyucusu_satiri_sessizce_elerse_yukleme_reddedilir(istemci, monkeypatch):  # noqa: F811
    gercek = mb.Mutabakat.atla
    monkeypatch.setattr(mb.Mutabakat, "atla",
                        lambda self, neden, deger=None, satir=1: None if neden == "okunamadi" else gercek(self, neden, deger, satir))
    for dosya in (_tblresult(TBL), finallist([BOZUK_SEVIYE])):
        assert _recete(istemci, "onizle", dosya).json()["mutabakat"]["tutuyor"] is False
        r = _recete(istemci, "yukle", dosya, onay="true", sorunlu_onay="true")
        assert r.status_code == 422 and r.json()["kod"] == "mutabakat_farki", r.text
    assert istemci.get("/api/v1/smm/receteler").json()["kayitlar"] == []


# ---------------------------------------------------------------- Plan 2e: okunmayan sütunlar notu ve günlükte mutabakat
def test_smm_okunmayan_sutunlar_ve_gunlukte_mutabakat(istemci, oturum):  # noqa: F811
    from sqlalchemy import select

    from backend.depo import modeller as m
    did = _ekim(istemci)
    dosya = _mizan([("150.01.001", 400), ("151.04.002", 150), ("320.01", 99)], sayfa="stok mizani")
    r = _onizle(istemci, did, "stok_mizan", dosya)
    assert r.status_code == 200 and isinstance(r.json()["okunmayan_sutunlar"], list)
    assert _yukle(istemci, did, "stok_mizan", dosya).status_code == 200
    k = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.islem == "veri_yukle")).all()[-1]
    mu = k.yeni["mutabakat"]   # günlükte: dosyada / yazılan / atlanan rakamları
    assert mu["tutuyor"] is True and D_(mu["yazilacak"]["toplam"]) == 550 and mu["atlanan"][0]["neden"] == "kapsam_disi"
    r = _recete(istemci, "onizle", _tblresult(TBL))
    assert r.json()["okunmayan_sutunlar"] == ["Fireli Miktar"]
    assert _recete(istemci, "yukle", _tblresult(TBL), onay="true", sorunlu_onay="true").status_code == 200
    k = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.tablo == "smm_recete")).all()[-1]
    assert k.yeni["mutabakat"]["yazilacak"]["satir"] == 2 and k.yeni["mutabakat"]["tutuyor"] is True


# ---------------------------------------------------------------- Plan 2g: denetim (2f) bulguları
def test_tblresult_kodsuz_satirin_miktari_okunamiyorsa_gizlenmez(istemci):  # noqa: F811
    """Kodu boş satır: miktarı boş / 0 ise ürün başlığıdır (veri dışı, sayıyla gösterilir); miktar hücresi dolu ama okunamıyorsa 'kodu boş'."""
    dosya = _tblresult(TBL + [_ts(None, "ETK-9", "abc"), _ts("01-1", None, "1,5 kg"), _ts(None, "ETK-8", 0)])
    mu = _recete(istemci, "onizle", dosya).json()["mutabakat"]
    assert mu["tutuyor"] is True and mu["veri_disi_satir"] == 3            # iki ürün başlığı + miktarı 0 olan kodsuz satır
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (6, D_("3.7"))
    assert _atlanan(mu) == {"kodu_bos": (3, D_("3")), "okunamadi": (1, D_("0"))}


def test_smm_yazan_uc_her_okuyucuda_fark_varsa_reddeder(istemci, monkeypatch):  # noqa: F811
    """Okuyucu hatası benzetimi: yazılan satırlar sayılmıyor. Her SMM okuyucusunda yükleme 422 `mutabakat_farki` dönmeli, veri değişmemeli."""
    did = _ekim(istemci)
    onceki = _stok(istemci, did)
    monkeypatch.setattr(mb.Mutabakat, "yaz", lambda self, deger=None, satir=1: None)
    denemeler = [
        ("alim", alim_ozet([("HM-1", 100, "KG", 0.8333, "USD", 39.93, 0.41)])),
        ("sayim", stok_ozet([("HM-1", "KG", 30)], genel_toplam=30)),
        ("sayim", stok_detay([("D1", "HM-1", "P1", 10)])),
        ("satis", satis_raporu([("F01", EKIM, "HM-1", 5)])),
        ("iade", _iade([("HM-1", 5, 100)])),
        ("sayim", _sayim([("HM-1", 30)])),
        ("gider_mizan", _mizan([("710", 10), ("720", 2000)])),
        ("stok_mizan", _mizan([("150.01.001", 400)], sayfa="stok mizani")),
    ]
    for kaynak, dosya in denemeler:
        r = _yukle(istemci, did, kaynak, dosya, onay=True, sorunlu_onay=True)
        assert r.status_code == 422 and r.json()["kod"] == "mutabakat_farki", (kaynak, r.text)
    assert _stok(istemci, did) == onceki
