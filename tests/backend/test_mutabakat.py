"""Risksiz yükleme, kural 4: mutabakat (dosyadaki toplam = yazılacak + atlananlar). Dosyalar bellekte üretilen uydurma küçük kitaplardır;
beklenen rakamlar elle hesaplanmıştır."""
from decimal import Decimal as D_

import pytest

from backend.servisler import mutabakat as mb
from backend.servisler.hatalar import DogrulamaHatasi
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_canias_raporlari import (DETAY, EKIM, EYLUL, _onizle, _stok, _tur, _yukle, alim_detay, alim_ozet, satis_raporu,
                                                     stok_detay, stok_ozet)
from tests.backend.test_smm_veri import _ekim
from tests.backend.test_yukleme_guvenligi_smm import _iade, _sayim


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
