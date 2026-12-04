"""Kural 1 (docs/12-03-2026-risksiz-yukleme-tasarim.md): tahminle tanınan sütun, kullanıcı onaylamadan yazan istekte kullanılmaz."""
import pytest

from backend.servisler import excel_ortak as eo
from backend.servisler.excel_ortak import Alan, KayitliEsleme
from backend.servisler.hatalar import DogrulamaHatasi
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_dosya_eslemesi import AD, TY, A, _kaydet, _kitap, _senaryo
from tests.backend.test_smm_veri import _ekim

ALANLAR = [Alan("kod", ("Malzeme Kodu",)), Alan("miktar", ("Miktar",))]
TABLO = [["Stk No", "Miktar"], ["A-1", 10], ["A-2", 4], ["A-3", 7]]


@pytest.fixture(autouse=True)
def _temizle():
    yield
    eo.tahmin_yasagi_ayarla(False)
    eo.kayitli_eslemeleri_ayarla(None)
    eo.tahminleri_al()
    eo.akilli_tahmin_var_mi()


def test_onizlemede_tahmin_yapilir_ve_isaretlenir():
    e = eo.baslik_satirini_bul(TABLO, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun["kod"] == 0 and eo.akilli_tahmin_var_mi() is True and eo.akilli_tahmin_var_mi() is False


def test_yazan_istekte_tahmin_reddedilir():
    eo.tahmin_yasagi_ayarla(True)
    with pytest.raises(DogrulamaHatasi) as h:
        eo.baslik_satirini_bul(TABLO, ALANLAR, akilli=True, okuyucu="deneme")
    assert h.value.kod == "tahmin_onayi" and "Stk No" in h.value.mesaj and "Sütunları onayla" in h.value.mesaj
    assert eo.akilli_tahmin_var_mi() is False


def test_kayitli_eslemeyle_yazan_istek_gecer_ve_tahminli_sayilmaz():
    eo.tahmin_yasagi_ayarla(True)
    eo.kayitli_eslemeleri_ayarla([KayitliEsleme("deneme", {"kod": "stkno"}, "esma")])
    e = eo.baslik_satirini_bul(TABLO, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun == {"kod": 0, "miktar": 1} and eo.akilli_tahmin_var_mi() is False


def test_adla_taninan_dosya_yasaktan_etkilenmez():
    eo.tahmin_yasagi_ayarla(True)
    assert eo.baslik_satirini_bul([["Malzeme Kodu", "Miktar"], ["A-1", 1]], ALANLAR, akilli=True).sutun == {"kod": 0, "miktar": 1}
    assert eo.akilli_tahmin_var_mi() is False


# ---------------------------------------------------------------- uçtan uca
SALMA_BASLIK = ["Mlzm.", "Açklm.", "Mlzm. Tp.", "Stk. Brm.", "Pr. Brm.", "Btç. Brm. Fytlr."]
SALMA_SATIR = [["99.10.001", "Test Hıyar", "0001-Hammadde", "KG", "TL", 18.5], ["99.11.001", "Test Tuz", "0017-Yardımcı Malzeme", "KG", "TL", 4.2]]


def _uygula(c, sid: int, icerik: bytes):
    return c.post(f"{A}/aktarim/satin-alma/uygula", files={"dosya": (AD, icerik)},
                  data={"senaryo": str(sid), "gecerlilik_basi": "2026-12-01", "neden": "deneme", "onay": "true"})


def test_satin_alma_tahminli_dosya_onizlenir_ama_onaysiz_yazilmaz(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(SALMA_BASLIK, SALMA_SATIR, sayfa="S.ALMA BF")
    r = istemci.post(f"{A}/aktarim/satin-alma/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is True and r.json()["ozet"]["okunan"] == 2, r.text

    t = istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, icerik))]).json()["dosyalar"][0]
    assert (t["taninan"], t["tur"], t["tahminli"], t["okuyucu"]) == (True, "satin_alma", True, "satin_alma"), t

    onceki = istemci.get(f"{A}/malzemeler", params={"senaryo": sid}).json()
    r = _uygula(istemci, sid, icerik)
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi" and "Sütunları onayla" in r.json()["mesaj"], r.text
    assert istemci.get(f"{A}/malzemeler", params={"senaryo": sid}).json() == onceki   # hiçbir kart / fiyat yazılmadı

    # kullanıcı sütunları onaylar (eşleme kaydı): aynı dosya artık tahminli değildir ve yazılır
    harita = {"kod": "Mlzm.", "ad": "Açklm.", "tip": "Mlzm. Tp.", "birim": "Stk. Brm.", "para": "Pr. Brm.", "fiyat": "Btç. Brm. Fytlr."}
    k = _kaydet(istemci, "satin_alma", harita, SALMA_BASLIK)
    assert k.status_code == 201, k.text
    r = istemci.post(f"{A}/aktarim/satin-alma/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is False, r.text
    t = istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, icerik))]).json()["dosyalar"][0]
    assert (t["tur"], t["tahminli"], t["okuyucu"]) == ("satin_alma", False, "satin_alma"), t
    r = _uygula(istemci, sid, icerik)
    assert r.status_code == 200, r.text


def test_smm_sayim_tahminli_dosya_onizlemede_isaretlenir_ve_onaysiz_yazilmaz(istemci):  # noqa: F811
    did = _ekim(istemci)
    yol = f"{A}/smm/donemler/{did}/veri/sayim"
    # kod sütunu bilinen yerinde (A) değil, başlıklar kısaltılmış: yalnız akıllı tahminle okunur
    icerik = _kitap(["Tanım", "Stk. Kd.", "Sym. Mikt."], [["Biber", "HM-1", 11], ["Tuz", "ZZ-2", 12], ["Sirke", "ZZ-3", 13]])
    r = istemci.post(f"{yol}/onizle", files={"dosya": (AD, icerik)})
    assert r.status_code == 200 and r.json()["tahminli"] is True, r.text
    onceki = istemci.get(f"{A}/smm/donemler/{did}/stok").json()["kayitlar"]
    r = istemci.post(yol, files={"dosya": (AD, icerik)}, data={"onay": "true", "sorunlu_onay": "true"})
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi", r.text
    assert istemci.get(f"{A}/smm/donemler/{did}/stok").json()["kayitlar"] == onceki
