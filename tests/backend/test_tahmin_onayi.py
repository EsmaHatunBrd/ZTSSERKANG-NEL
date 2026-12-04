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


# ---------------------------------------------------------------- konumdan okuma da tahmindir (Plan 1b)
def test_smm_konumdan_okunan_dosya_tahminlidir_onaysiz_yazilmaz_eslemeyle_yazilir(istemci):  # noqa: F811
    from tests.backend.test_smm_veri import _rapor
    did = _ekim(istemci)
    yol = f"{A}/smm/donemler/{did}/veri/uretim"
    baslik = ["MalzemeKodu", "Ad"] + [""] * 12 + ["TOPLAM"]
    icerik = _rapor(baslik, [["01-1", "Biber salamura"] + [0] * 12 + [200]])
    r = istemci.post(f"{yol}/onizle", files={"dosya": (AD, icerik)})
    assert r.status_code == 200 and r.json()["tahminli"] is True and r.json()["okunan"] == 1, r.text
    assert any("SMM Excel düzenine göre O sütunundan" in u for u in r.json()["uyarilar"])
    onceki = istemci.get(f"{A}/smm/donemler/{did}/stok").json()["kayitlar"]
    r = istemci.post(yol, files={"dosya": (AD, icerik)}, data={"onay": "true", "sorunlu_onay": "true"})
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi" and "TOPLAM" in r.json()["mesaj"], r.text
    assert istemci.get(f"{A}/smm/donemler/{did}/stok").json()["kayitlar"] == onceki
    # kullanıcı sütunu onaylar: aynı başlıklı dosya artık tahminli değildir ve yazılır
    assert _kaydet(istemci, "smm:uretim", {"miktar": "TOPLAM"}, [b for b in baslik if b]).status_code == 201
    r = istemci.post(f"{yol}/onizle", files={"dosya": (AD, icerik)})
    assert r.status_code == 200 and r.json()["tahminli"] is False, r.text
    assert istemci.post(yol, files={"dosya": (AD, icerik)}, data={"onay": "true"}).status_code == 200


def test_smm_konumdan_okunan_istege_bagli_sutun_da_bildirilir():
    from backend.servisler import smm_excel_okuyucu as sx
    from backend.servisler.smm_veri_servisi import TANIMLAR
    t = TANIMLAR["sayim"]
    # zorunlu miktar (C) ve isteğe bağlı ad (B) başlık adıyla tanınmıyor; ikisi de konumdan okunur ve ikisi de bildirilir
    satir, sutun, uyarilar = sx.baslik_bul([["Stok Kodu", "Tanım", "Depo A"], ["HM-1", "Biber", 11]], t, [])
    assert sutun == {"kod": 0, "ad": 1, "miktar": 2} and len(uyarilar) == 2 and eo.akilli_tahmin_var_mi() is True
    eo.tahmin_yasagi_ayarla(True)
    with pytest.raises(DogrulamaHatasi) as h:
        sx.baslik_bul([["Stok Kodu", "Tanım", "Depo A"], ["HM-1", "Biber", 11]], t, [])
    assert h.value.kod == "tahmin_onayi" and "Depo A" in h.value.mesaj


URETIM_BASLIK = ["ÜRÜN KODU", "ÜRÜN ADI", "NK", "NS", "TK", "TS", "HEDEF VARDİYALIK ÜRETİM", "İŞÇİ"]
URETIM_SATIR = [["T-1", "Ürün 1", 100, 7, 120, 8, 90, 10], ["T-2", "Ürün 2", 200, 7, 220, 8, 190, 12]]


def _uretim_uygula(c, sid: int, icerik: bytes):
    return c.post(f"{A}/aktarim/uretim-adetleri/uygula", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid), "neden": "deneme"})


def test_uretim_adetleri_klasik_duzen_tahminlidir_onaysiz_yazilmaz_eslemeyle_yazilir(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(URETIM_BASLIK, URETIM_SATIR, sayfa="Üretim Adetleri")
    r = istemci.post(f"{A}/aktarim/uretim-adetleri/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is True, r.text
    uyari = r.json()["ozet"]["uyarilar"]
    assert sum("klasik düzene göre" in u for u in uyari) == 4 and any("C sütunundan okundu (başlık: 'NK')" in u for u in uyari), uyari
    r = _uretim_uygula(istemci, sid, icerik)
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi" and "'NK'" in r.json()["mesaj"], r.text
    assert istemci.get(f"{A}/uretim-kapasitesi", params={"senaryo": sid}).json()["kayitlar"] == []
    harita = {"net_kapasite": "NK", "net_sure": "NS", "toplam_kapasite": "TK", "toplam_sure": "TS"}
    assert _kaydet(istemci, "uretim_adetleri", harita, URETIM_BASLIK).status_code == 201
    r = istemci.post(f"{A}/aktarim/uretim-adetleri/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is False, r.text
    assert r.json()["yeni"][0]["alanlar"]["net_kapasite"] in ("100", "100.0")
    r = _uretim_uygula(istemci, sid, icerik)
    assert r.status_code == 200 and r.json()["eklenen"] == 2, r.text


def test_uretim_adetleri_basliklari_adla_taninan_dosya_onay_istemez(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    baslik = ["Ürün Kodu", "Ürün Adı", "Net Süredeki Vardiyalık Kapasite", "Net Süre", "Toplam Süredeki Kapasite", "Toplam Süre",
              "Hedef Vardiyalık Üretim", "Ortalama İşçi Sayısı"]
    icerik = _kitap(baslik, URETIM_SATIR, sayfa="Üretim Adetleri")
    r = istemci.post(f"{A}/aktarim/uretim-adetleri/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is False and r.json()["ozet"]["uyarilar"] == [], r.text
    assert _uretim_uygula(istemci, sid, icerik).status_code == 200
    # yalnız kod, ad ve hedef olan dosya (diğer sütunlar hiç yok): konumdan okunacak bir şey yok, tahmin sayılmaz
    kisa = _kitap(["Ürün Kodu", "Ürün Adı", "", "", "", "", "Hedef Vardiyalık Üretim"], [["T-9", "Ürün 9", None, None, None, None, 50]],
                  sayfa="Üretim Adetleri")
    assert _uretim_uygula(istemci, sid, kisa).status_code == 200


def test_uretim_adetleri_basliksiz_ama_dolu_sutun_tahmindir(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(["Ürün Kodu", "Ürün Adı", "", "", "", "", "Hedef Vardiyalık Üretim"], [["T-9", "Ürün 9", 77, None, None, None, 50]],
                    sayfa="Üretim Adetleri")
    r = _uretim_uygula(istemci, sid, icerik)
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi" and "başlıksız C sütunundan" in r.json()["mesaj"], r.text


def test_uretim_adetleri_kismi_esleme_kalan_sutunlari_sessizce_sifir_yazmaz(istemci):  # noqa: F811
    """Bağımsız denetim bulgusu (04.12.2026): yalnız bir sütunu kapsayan eşleme, diğer dolu sütunları uyarısız 0 yazdırıyordu."""
    sid = _senaryo(istemci)
    icerik = _kitap(URETIM_BASLIK, URETIM_SATIR, sayfa="Üretim Adetleri")
    assert _kaydet(istemci, "uretim_adetleri", {"net_kapasite": "NK"}, URETIM_BASLIK).status_code == 201
    r = istemci.post(f"{A}/aktarim/uretim-adetleri/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is True, r.text
    assert sum("klasik düzene göre" in u for u in r.json()["ozet"]["uyarilar"]) == 3
    r = _uretim_uygula(istemci, sid, icerik)
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi", r.text
    assert istemci.get(f"{A}/uretim-kapasitesi", params={"senaryo": sid}).json()["kayitlar"] == []


def test_uretim_adetleri_basliksiz_sutunda_yalniz_birim_satiri_tahmin_sayilmaz(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(["Ürün Kodu", "Ürün Adı", "", "", "", "", "Hedef Vardiyalık Üretim"],
                    [[None, None, "(adet)", "(saat)", None, None, "(adet)"], ["T-9", "Ürün 9", None, None, None, None, 50]], sayfa="Üretim Adetleri")
    assert _uretim_uygula(istemci, sid, icerik).status_code == 200


def test_esleme_onerisi_konumdan_okunan_sutunlari_secili_getirir(istemci):  # noqa: F811
    """'Sütunları onayla' penceresi önizlemenin konumdan okuduğu sütunları önerir; kullanıcı kontrol edip onaylar."""
    from tests.backend.test_dosya_eslemesi import _oner
    from tests.backend.test_smm_veri import _rapor
    o = _oner(istemci, _kitap(URETIM_BASLIK, URETIM_SATIR, sayfa="Üretim Adetleri"), "uretim_adetleri").json()
    alan = {a["ad"]: (a["onerilen_sira"], a["oneri_nedeni"]) for a in o["alanlar"]}
    assert alan["urun_kodu"] == (0, "tam") and alan["hedef_uretim"] == (6, "tam")
    assert (alan["net_kapasite"], alan["net_sure"], alan["toplam_kapasite"], alan["toplam_sure"]) == ((2, "konum"), (3, "konum"), (4, "konum"), (5, "konum"))
    o = _oner(istemci, _rapor(["MalzemeKodu", "Ad"] + [""] * 12 + ["TOPLAM"], [["01-1", "Biber salamura"] + [0] * 12 + [200]]), "smm:uretim").json()
    alan = {a["ad"]: (a["onerilen_sira"], a["oneri_nedeni"]) for a in o["alanlar"]}
    assert alan["kod"] == (0, "tam") and alan["miktar"][0] == 14 and alan["miktar"][1] in ("konum", "benzer_ad")
    # kod bilinen yerinde değilse konum önerilmez
    o = _oner(istemci, _rapor(["Ad", "MalzemeKodu"] + [""] * 12 + ["TOPLAM"], [["Biber salamura", "01-1"] + [0] * 12 + [200]]), "smm:uretim").json()
    assert {a["ad"]: a["oneri_nedeni"] for a in o["alanlar"]}["miktar"] != "konum"


# ---------------------------------------------------------------- satın alma: başlıksız I sütunu (revize fiyat) konumdan okunmaz
SALMA_ADLI = ["Malzeme", "Açıklama", "Malzeme Tipi", "Stok Birimi", "Para Birimi", "Bütçe Birim Fiyatları", "Not", "Not 2"]


def _salma_i(i_baslik, i_deger) -> bytes:
    """Başlıkları adla tanınan klasik düzen (A kod, F fiyat); I sütununun başlığı ve ilk satırdaki değeri parametre."""
    return _kitap(SALMA_ADLI + [i_baslik], [["99.10.001", "Test Hıyar", "0001-Hammadde", "KG", "TL", 18.5, None, None, i_deger],
                                           ["99.11.001", "Test Tuz", "0017-Yardımcı Malzeme", "KG", "TL", 4.2, None, None, None]], sayfa="S.ALMA BF")


def test_satin_alma_basliksiz_i_sutunu_doluysa_tahmindir_onaysiz_yazilmaz(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _salma_i(None, 20)
    r = istemci.post(f"{A}/aktarim/satin-alma/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is True, r.text
    assert any("başlıksız I sütunundan okundu" in u for u in r.json()["ozet"]["uyarilar"]), r.text
    onceki = istemci.get(f"{A}/malzemeler", params={"senaryo": sid}).json()
    r = _uygula(istemci, sid, icerik)
    assert r.status_code == 422 and r.json()["kod"] == "tahmin_onayi" and "I sütununa başlık yazın" in r.json()["mesaj"], r.text
    assert istemci.get(f"{A}/malzemeler", params={"senaryo": sid}).json() == onceki   # hiçbir kart / fiyat yazılmadı


def test_satin_alma_i_sutununa_baslik_yazilinca_onay_istenmez_ve_revize_okunur(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _salma_i("Revize Fiyat", 20)
    r = istemci.post(f"{A}/aktarim/satin-alma/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is False, r.text
    assert [(x["kod"], x["revize"]) for x in r.json()["revize"]] == [("99.10.001", "20")], r.text
    assert _uygula(istemci, sid, icerik).status_code == 200


def test_satin_alma_basliksiz_i_sutunu_bossa_tahmin_sayilmaz(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _salma_i(None, None)
    r = istemci.post(f"{A}/aktarim/satin-alma/onizle", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})
    assert r.status_code == 200 and r.json()["ozet"]["tahminli"] is False and r.json()["revize"] == [], r.text
    assert _uygula(istemci, sid, icerik).status_code == 200
