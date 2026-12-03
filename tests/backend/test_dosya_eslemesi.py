"""Kayıtlı sütun eşlemesi: kullanıcı başlığı tanınmayan dosyada sütunları elle eşler, eşleme hatırlanır ve aynı başlıklarla gelen
dosya bir daha sormadan okunur.

Güvence: (1) eşleme yalnız kaydedildiği okuyucuda ve kayıttaki TÜM başlıklar dosyada varsa uygulanır; (2) adla tam eşleşme her zaman
kazanır, doğru dosyaların okunması değişmez; (3) kayıtla okunan her sütun önizleme uyarısında görünür; (4) veritabanına ve değişiklik
günlüğüne yalnız başlık adları yazılır (hücre değeri yok). Dosyalar kodla üretilir."""
from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import inspect, text

from backend.depo import modeller as m
from backend.depo import veritabani as vt
from backend.servisler import dosya_eslemesi as de
from backend.servisler import dosya_tanima as dt
from backend.servisler import excel_ortak as eo
from backend.servisler import kimlik_servisi as ks
from backend.servisler.excel_ortak import Alan, KayitliEsleme
from backend.servisler.hatalar import DogrulamaHatasi
from backend.uygulama import onbellegi_temizlemeli_mi, uygulama_olustur
from tests.backend import test_akilli_esleme as ae
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_veri import _ekim

A = "/api/v1"
TY = f"{A}/toplu-yukleme"
AD = "dosya" + ".xlsx"


@pytest.fixture(autouse=True)
def _baglami_temizle():
    """Doğrudan (istek dışında) kurulan kayıtlı eşlemeler sonraki testlere sızmasın."""
    yield
    eo.kayitli_eslemeleri_ayarla(None)
    eo.tahminleri_al()


def _kitap(baslik: list, satirlar: list[list], sayfa: str = "Sayfa1", ust: int = 0) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for _ in range(ust):
        ws.append(["Rapor"])
    ws.append(baslik)
    for r in satirlar:
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _senaryo(c) -> int:
    r = c.post(f"{A}/senaryolar", json={"sezon_ad": "2026-2027", "tur": "fiyat_calismasi", "ad": "A"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _oner(c, icerik: bytes, okuyucu: str, **ek):
    return c.post(f"{TY}/esleme/oner", files={"dosya": (AD, icerik)}, data={"okuyucu": okuyucu, **{k: str(v) for k, v in ek.items()}})


def _kaydet(c, okuyucu: str, harita: dict, basliklar: list | None = None):
    return c.post(f"{TY}/eslemeler", json={"okuyucu": okuyucu, "harita": harita, **({"basliklar": basliklar} if basliklar is not None else {})})


# İki sayı sütunu: hangisinin fiyat olduğu içerikten kesinleşemez (akıllı eşleme tahmin etmez, reddeder).
FIYAT_BASLIK = ["Malzeme Kodu", "Açıklama", "B.Fyt", "E.Fyt"]
FIYAT_SATIR = [["ZZ-KOD-771", "Deneme Biber", 18.2531, 91.7519], ["ZZ-KOD-772", "Deneme Tuz", 4.5377, 92.5391],
               ["ZZ-KOD-773", "Deneme Sirke", 7.7513, 93.2517]]


def _fiyat_onizle(c, sid: int, icerik: bytes):
    return c.post(f"{A}/import/fiyat-listesi", files={"dosya": (AD, icerik)}, data={"senaryo": str(sid)})


# ---------------------------------------------------------------- uçtan uca: öner → kaydet → önizleme (üç okuyucu)
def test_fiyat_listesi_oner_kaydet_ve_bir_daha_sormadan_oku(istemci):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(FIYAT_BASLIK, FIYAT_SATIR, ust=2)
    r = _fiyat_onizle(istemci, sid, icerik)
    assert r.status_code == 422 and "kesinleşemedi" in r.json()["mesaj"] and "'B.Fyt'" in r.json()["mesaj"], r.text

    o = _oner(istemci, icerik, "fiyat_listesi")
    assert o.status_code == 200, o.text
    o = o.json()
    assert (o["okuyucu"], o["okuyucu_adi"], o["sayfa"], o["baslik_satiri"]) == ("fiyat_listesi", "Malzeme fiyat listesi", "Sayfa1", 3)
    sutun = {s["baslik"]: s for s in o["sutunlar"]}
    assert list(sutun) == FIYAT_BASLIK and [s["sira"] for s in o["sutunlar"]] == [0, 1, 2, 3]
    assert sutun["B.Fyt"]["ornekler"] == ["18.2531", "4.5377", "7.7513"] and sutun["B.Fyt"]["tur_tahmini"] == "sayi" and sutun["B.Fyt"]["anahtar"] == "bfyt"
    assert sutun["Malzeme Kodu"]["ornekler"] == ["ZZ-KOD-771", "ZZ-KOD-772", "ZZ-KOD-773"] and sutun["Malzeme Kodu"]["tur_tahmini"] == "kod"
    alan = {a["ad"]: a for a in o["alanlar"]}
    assert (alan["kod"]["onerilen_sira"], alan["kod"]["oneri_nedeni"], alan["kod"]["zorunlu"], alan["kod"]["tur"]) == (0, "tam", True, "kod")
    assert (alan["ad"]["onerilen_sira"], alan["ad"]["oneri_nedeni"]) == (1, "tam")
    assert (alan["fiyat"]["onerilen_sira"], alan["fiyat"]["oneri_nedeni"], alan["fiyat"]["gorunen"]) == (None, None, "Bütçe Birim Fiyatları")

    k = _kaydet(istemci, "fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "B.Fyt"}, FIYAT_BASLIK)
    assert k.status_code == 201, k.text
    assert k.json()["basliklar"] == {"fiyat": "B.Fyt"} and k.json()["gorunen"] == {"fiyat": "Bütçe Birim Fiyatları"}   # adla tanınan kayda girmez

    r = _fiyat_onizle(istemci, sid, icerik)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["ozet"]["okunan"] == 3 and len(v["yeni"]) == 3 and v["ozet"]["sorunlu"] == []
    assert {x["kod"]: x["yeni"] for x in v["yeni"]} == {"ZZ-KOD-771": "18.2531", "ZZ-KOD-772": "4.5377", "ZZ-KOD-773": "7.7513"}
    notlar = [u for u in v["ozet"]["uyarilar"] if "kayıtlı eşlemeyle okundu" in u]
    assert len(notlar) == 1 and notlar[0].startswith("'B.Fyt' sütunu kayıtlı eşlemeyle okundu → Bütçe Birim Fiyatları (kaydeden: sistem, ")
    assert date.today().strftime("%Y") in notlar[0]

    # öneri artık kayıtlı eşlemeyi gösterir
    alan = {a["ad"]: a for a in _oner(istemci, icerik, "fiyat_listesi").json()["alanlar"]}
    assert (alan["fiyat"]["onerilen_sira"], alan["fiyat"]["oneri_nedeni"]) == (2, "kayitli")

    # sil → dosya yeniden reddedilir
    kimlik = istemci.get(f"{TY}/eslemeler").json()["kayitlar"][0]["kimlik"]
    assert istemci.delete(f"{TY}/eslemeler/{kimlik}").status_code == 204
    assert istemci.get(f"{TY}/eslemeler").json()["kayitlar"] == []
    assert _fiyat_onizle(istemci, sid, icerik).status_code == 422
    assert istemci.delete(f"{TY}/eslemeler/{kimlik}").status_code == 404


def test_smm_sayim_kayitli_esleme_konumdan_ve_tahminden_once_gelir(istemci):  # noqa: F811
    did = _ekim(istemci)
    yol = f"{A}/smm/donemler/{did}/veri/sayim/onizle"
    # kod sütunu bilinen yerinde (A) DEĞİL ve iki sayı sütunu var: reddedilir
    icerik = _kitap(["Tanım", "Stok Kodu", "Depo A", "Depo B"], [["Biber", "HM-1", 11, 30], ["Tuz", "ZZ-2", 12, 40], ["Sirke", "ZZ-3", 13, 50]])
    r = istemci.post(yol, files={"dosya": (AD, icerik)})
    assert r.status_code == 422 and "'Depo A'" in r.json()["mesaj"], r.text
    o = _oner(istemci, icerik, "smm:sayim").json()
    assert o["baslik_satiri"] == 1 and {a["ad"]: a["oneri_nedeni"] for a in o["alanlar"]} == {"kod": "tam", "ad": None, "miktar": None}
    assert [s["ornekler"] for s in o["sutunlar"] if s["baslik"] == "Depo B"] == [["30", "40", "50"]]
    assert _kaydet(istemci, "smm:sayim", {"miktar": "Depo B", "ad": "Tanım"}, ["Tanım", "Stok Kodu", "Depo A", "Depo B"]).status_code == 201
    r = istemci.post(yol, files={"dosya": (AD, icerik)})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["okunan"] == 3 and v["dosyadaki"] == 3 and v["sorunlu"] == []
    assert sum("kayıtlı eşlemeyle okundu" in u for u in v["uyarilar"]) == 2
    assert any(u.startswith("'Depo B' sütunu kayıtlı eşlemeyle okundu → Sayım Miktarı") for u in v["uyarilar"])
    # SMM Excel düzeni (kod A'da, miktar C'de) konumdan okunurdu; kullanıcının kaydı (Depo B = D) konumdan önce gelir
    konumlu = _kitap(["Stok Kodu", "Tanım", "Depo A", "Depo B"], [["HM-1", "Biber", 11, 30], ["ZZ-2", "Tuz", 12, 40]])
    v = istemci.post(yol, files={"dosya": (AD, konumlu)}).json()
    assert any("'Depo B' sütunu kayıtlı eşlemeyle okundu" in u for u in v["uyarilar"]) and not any("SMM Excel düzenine göre" in u for u in v["uyarilar"])
    # yükleme de aynı eşlemeyle okur: HM-1 sayımı 30 (Depo B), 11 (Depo A) değil
    assert istemci.post(f"{A}/smm/donemler/{did}/veri/sayim", files={"dosya": (AD, icerik)}, data={"onay": "true"}).status_code == 200
    st = istemci.get(f"{A}/smm/donemler/{did}/stok").json()["kayitlar"]
    assert next(x for x in st if x["kod"] == "HM-1")["sayim_miktar"] in ("30", "30.0", "30.00")


SATIS_BASLIK = ["Ürün Kodu", "Müşteri", "Tarih", "Para Birimi", "X1", "X2"]
SATIS_SATIR = [["ZZ-U-1", "C-001", "2026-10-01", "TL", 12.5, 100], ["ZZ-U-2", "C-002", "2026-10-02", "TL", 13.5, 200],
               ["ZZ-U-3", "C-003", "2026-10-03", "TL", 14.5, 300], ["ZZ-U-4", "C-004", "2026-10-04", "TL", 15.5, 400]]


def test_satis_gecmisi_kayitli_eslemeyle_okunur(istemci):  # noqa: F811
    icerik = _kitap(SATIS_BASLIK, SATIS_SATIR)
    yol = f"{A}/satis-gecmisi/onizle"
    r = istemci.post(yol, files={"dosya": (AD, icerik)})
    assert r.status_code == 422 and "'X1'" in r.json()["mesaj"] and "'X2'" in r.json()["mesaj"], r.text
    o = _oner(istemci, icerik, "satis_gecmisi").json()
    assert {a["ad"]: a["oneri_nedeni"] for a in o["alanlar"]} == {"urun_kodu": "tam", "musteri": "tam", "tarih": "tam", "para_birimi": "tam",
                                                                  "fiyat": None, "adet": None}
    assert _kaydet(istemci, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201
    r = istemci.post(yol, files={"dosya": (AD, icerik)})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["ozet"]["okunan"] == 4
    assert sum("kayıtlı eşlemeyle okundu" in u for u in v["ozet"]["uyarilar"]) == 2
    assert any(u.startswith("'X1' sütunu kayıtlı eşlemeyle okundu → fiyat") for u in v["ozet"]["uyarilar"])
    # sütun sırası değişse de eşleme başlık adıyla bulunur
    ters = _kitap(SATIS_BASLIK[::-1], [r[::-1] for r in SATIS_SATIR], ust=4)
    assert istemci.post(yol, files={"dosya": (AD, ters)}).json()["ozet"]["okunan"] == 4
    # aynı başlıklar başka okuyucuda (liste fiyatları) uygulanmaz
    liste = _kitap(["Ürün Kodu", "Yıl", "X1", "X2"], [["ZZ-U-1", 2025, 12.5, 100], ["ZZ-U-2", 2025, 13.5, 200], ["ZZ-U-3", 2025, 14.5, 300]])
    assert istemci.post(f"{A}/liste-fiyatlari/onizle", files={"dosya": (AD, liste)}).status_code == 422


def test_aynı_okuyucu_ve_basliklar_icin_kayit_guncellenir_tek_kalir(istemci):  # noqa: F811
    assert _kaydet(istemci, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201
    r = _kaydet(istemci, "satis_gecmisi", {"fiyat": "X2", "adet": "X1"}, SATIS_BASLIK)   # aynı başlıklar, ters eşleme: günceller
    assert r.status_code == 201, r.text
    kayitlar = istemci.get(f"{TY}/eslemeler").json()["kayitlar"]
    assert len(kayitlar) == 1 and kayitlar[0]["basliklar"] == {"fiyat": "X2", "adet": "X1"}
    assert (kayitlar[0]["okuyucu"], kayitlar[0]["okuyucu_adi"], kayitlar[0]["olusturan"]) == ("satis_gecmisi", "Satış geçmişi", "sistem")
    assert kayitlar[0]["tarih"] and kayitlar[0]["ekran_adi"] == "Fiyat Çalışması › Satış Geçmişi"
    v = istemci.post(f"{A}/satis-gecmisi/onizle", files={"dosya": (AD, _kitap(SATIS_BASLIK, SATIS_SATIR))}).json()
    assert any(u.startswith("'X2' sütunu kayıtlı eşlemeyle okundu → fiyat") for u in v["ozet"]["uyarilar"])


# ---------------------------------------------------------------- ortak eşleştirici (saf): kapsam ve öncelik
ALANLAR = [Alan("kod", ("Malzeme Kodu",)), Alan("miktar", ("Miktar",)), Alan("tutar", ("Tutar",)), Alan("ad", ("Açıklama",), zorunlu=False)]
VERI = [["A-1", "Biber", 10, 125.5], ["A-2", "Hıyar", 4, 80.25], ["A-3", "Tuz", 7, 12.0]]
BELIRSIZ = [["Malzeme Kodu", "Açıklama", "X", "Y"]] + VERI


def _kayit(okuyucu="deneme", **harita) -> KayitliEsleme:
    return KayitliEsleme(okuyucu, harita, "esma", date(2026, 12, 2))


def test_kayit_yoksa_davranis_bugunkuyle_ayni():
    with pytest.raises(DogrulamaHatasi) as h:
        eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    assert "kesinleşemedi" in h.value.mesaj
    eo.kayitli_eslemeleri_ayarla([])
    with pytest.raises(DogrulamaHatasi):
        eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")


def test_kayitli_esleme_uygulanir_ve_not_duser():
    eo.kayitli_eslemeleri_ayarla([_kayit(miktar="x", tutar="y")])
    e = eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.satir == 1 and e.sutun == {"kod": 0, "ad": 1, "miktar": 2, "tutar": 3} and e.eksik_zorunlu == []
    assert e.tahminler == ["'X' sütunu kayıtlı eşlemeyle okundu → Miktar (kaydeden: esma, 02.12.2026).",
                           "'Y' sütunu kayıtlı eşlemeyle okundu → Tutar (kaydeden: esma, 02.12.2026)."]
    assert eo.tahminleri_al() == e.tahminler and eo.tahminleri_al() == []   # sessiz eşleme yok: önizleme uyarılarına gider


def test_kayitli_esleme_yalniz_kendi_okuyucusunda_gecerli():
    eo.kayitli_eslemeleri_ayarla([_kayit("baska", miktar="x", tutar="y")])
    with pytest.raises(DogrulamaHatasi):
        eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    with pytest.raises(DogrulamaHatasi):   # okuyucu kimliği verilmeyen çağrıda hiçbir kayıt uygulanmaz
        eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True)
    assert eo.kayitli_eslestir(BELIRSIZ, ALANLAR, "baska") is not None


def test_haritadaki_basliklardan_biri_dosyada_yoksa_uygulanmaz():
    eo.kayitli_eslemeleri_ayarla([_kayit(miktar="x", tutar="z")])   # dosyada 'Z' yok
    with pytest.raises(DogrulamaHatasi) as h:
        eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    assert "kesinleşemedi" in h.value.mesaj   # bugünkü davranış: akıllı eşleme adayları söyler


def test_harita_zorunlu_alanlari_karsilamiyorsa_uygulanmaz():
    eo.kayitli_eslemeleri_ayarla([_kayit(miktar="x")])   # tutar ne adla ne kayıtla bulunuyor
    assert eo.kayitli_eslestir(BELIRSIZ, ALANLAR, "deneme") is None


def test_tam_eslesme_her_zaman_kazanir():
    # kayıt 'Miktar' alanını X'e bağlıyor; dosyada adıyla 'Miktar' sütunu da var: alan adla okunur, kayıt yalnız eksik alanı tamamlar
    eo.kayitli_eslemeleri_ayarla([_kayit(miktar="x", tutar="y")])
    tablo = [["Malzeme Kodu", "X", "Y", "Miktar"]] + [[r[0], 1, r[3], r[2]] for r in VERI]
    e = eo.baslik_satirini_bul(tablo, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun == {"kod": 0, "miktar": 3, "tutar": 2} and len(e.tahminler) == 1 and "'Y'" in e.tahminler[0]
    eo.tahminleri_al()
    # başlıkları adıyla tam tanınan dosyada kayıt hiç devreye girmez (not da düşmez)
    tam = [["Malzeme Kodu", "Açıklama", "Miktar", "Tutar", "X", "Y"]] + [r + [1, 2] for r in VERI]
    e = eo.baslik_satirini_bul(tam, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun == {"kod": 0, "ad": 1, "miktar": 2, "tutar": 3} and e.tahminler == [] and eo.tahminleri_al() == []


def test_fiyat_listesi_ve_satin_alma_kayitlari_ortaktir():
    eo.kayitli_eslemeleri_ayarla([_kayit("satin_alma", miktar="x", tutar="y")])
    assert eo.kayitli_eslestir(BELIRSIZ, ALANLAR, "fiyat_listesi") is not None
    assert eo.kayitli_eslestir(BELIRSIZ, ALANLAR, "fiyat_listesi", esler=False) is None   # tanıma: yalnız kaydedildiği ekran


def test_kayitlar_tembel_ve_bir_kez_yuklenir():
    sayac = []
    eo.kayitli_eslemeleri_ayarla(lambda: sayac.append(1) or [_kayit(miktar="x", tutar="y")])
    tam = [["Malzeme Kodu", "Miktar", "Tutar"]] + [[r[0], r[2], r[3]] for r in VERI]
    eo.baslik_satirini_bul(tam, ALANLAR, akilli=True, okuyucu="deneme")
    assert sayac == []   # adla tam eşleşen dosyada sorgu çalışmaz
    eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    assert sayac == [1]


OKUYUCU = {"01": "satin_alma", "02": "fiyat_listesi", "03": "uretim_adetleri", "06": "stokta_kalan", "07": "satis_gecmisi", "08": "liste_fiyatlari",
           "10": "smm:alim", "11": "smm:iade", "12": "smm:uretim", "13": "smm:sayim", "14": "smm:sahit", "15": "smm:mizan", "16": "smm:mizan"}


@pytest.mark.parametrize("no", ae.SABLONLAR)
def test_kayitli_esleme_dogru_dosyalarin_okunmasini_degistirmez(no):
    """Şablonların örnek kitapları: en kötü kayıt bile (her zorunlu alanı YANLIŞ sütuna bağlayan) adla tanınan dosyayı etkilemez."""
    alanlar, satirlar = ae._alanlar(no), ae._satirlar(no, None)
    dogru = eo.baslik_satirini_bul(satirlar, alanlar, akilli=True, okuyucu=OKUYUCU[no])
    basliklar = [eo.baslik_anahtari(h) for h in satirlar[dogru.satir - 1] if eo.baslik_anahtari(h)]
    zorunlu = [a.ad for a in alanlar if a.zorunlu]
    yanlis = {ad: basliklar[(i + 1) % len(basliklar)] for i, ad in enumerate(zorunlu)}
    eo.kayitli_eslemeleri_ayarla([KayitliEsleme(OKUYUCU[no], yanlis, "x", date(2026, 12, 2))])
    bulunan = eo.baslik_satirini_bul(satirlar, alanlar, akilli=True, okuyucu=OKUYUCU[no])
    assert (bulunan.satir, bulunan.sutun) == (dogru.satir, dogru.sutun) and bulunan.tahminler == [] and eo.tahminleri_al() == []


def test_okuyucu_kimlikleri_cagiranlarla_ayni():
    """Eşleme listesindeki her kimlik, ilgili okuyucunun ortak eşleştiriciye geçtiği kimliktir (biri değişirse kayıtlar boşa düşer)."""
    from backend.servisler import smm_recete_servisi as sr, smm_veri_servisi as sv
    kimlikler = set(de.okuyucular())
    assert kimlikler == {"urun_agaci", "smm:alim", "smm:iade", "smm:uretim", "smm:sayim", "smm:sahit", "smm:mizan", "satin_alma", "fiyat_listesi",
                         "uretim_adetleri", "stokta_kalan", "satis_gecmisi", "liste_fiyatlari"}
    assert {t.okuyucu for t in sv.TANIMLAR.values()} | {sr.TANIM.okuyucu} <= kimlikler
    assert sv.TANIMLAR["gider_mizan"].okuyucu == sv.TANIMLAR["stok_mizan"].okuyucu == "smm:mizan"


# ---------------------------------------------------------------- API: okuyucular, öneri ayrıntıları, doğrulama
def test_okuyucular_ucu(istemci):  # noqa: F811
    r = istemci.get(f"{TY}/okuyucular")
    assert r.status_code == 200, r.text
    o = {x["kimlik"]: x for x in r.json()["okuyucular"]}
    assert set(o) == set(de.okuyucular())
    sa = o["satin_alma"]
    assert sa["ad"] == "Satın alma fiyat listesi" and sa["ekran"] == "veri_aktar_satin_alma" and "Veri Aktar" in sa["ekran_adi"]
    assert {"ad": "fiyat", "gorunen": "Bütçe Birim Fiyatları", "zorunlu": True, "tur": "sayi"} in sa["alanlar"]
    assert {a["ad"]: a["zorunlu"] for a in sa["alanlar"]}["para"] is True
    assert {a["ad"]: a["zorunlu"] for a in o["fiyat_listesi"]["alanlar"]}["para"] is False
    assert o["smm:sayim"]["ekran_adi"].endswith("Sayım (dönem sonu stok)") and "urun_agaci" in o


def test_oner_baslik_bulunamazsa_en_cok_metinli_satiri_onerir_ve_degistirilebilir(istemci):  # noqa: F811
    wb = Workbook()
    ws = wb.active
    for r in (["Rapor"], ["Bölüm", "Dönem"], ["P", "Q", "R", "S"], ["ZZ-1", "uzun " * 20, 5, date(2026, 10, 15)], ["ZZ-2", "b", 6, None]):
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    o = _oner(istemci, b.getvalue(), "stokta_kalan")
    assert o.status_code == 200, o.text
    o = o.json()
    assert o["baslik_satiri"] == 3 and [s["baslik"] for s in o["sutunlar"]] == ["P", "Q", "R", "S"]
    s = {x["baslik"]: x for x in o["sutunlar"]}
    assert s["Q"]["ornekler"][0] == ("uzun " * 20).strip()[:40] and len(s["Q"]["ornekler"][0]) == 40
    assert s["S"]["ornekler"] == ["15.10.2026"] and s["S"]["tur_tahmini"] == "tarih" and s["R"]["tur_tahmini"] == "sayi"
    assert all(a["onerilen_sira"] is None for a in o["alanlar"])
    o2 = _oner(istemci, b.getvalue(), "stokta_kalan", baslik_satiri=2).json()
    assert o2["baslik_satiri"] == 2 and [x["baslik"] for x in o2["sutunlar"]] == ["Bölüm", "Dönem"]
    assert _oner(istemci, b.getvalue(), "stokta_kalan", baslik_satiri=99).status_code == 422


def test_oner_benzer_ad_ve_icerik_nedenleri(istemci):  # noqa: F811
    # 'Mlzm. Kd.' adının benzerliğinden; tek sayı sütunu içeriğinden tanınır
    icerik = _kitap(["Stk No", "Açıklama", "Syf"], [["ZZ-1", "a", 5.5], ["ZZ-2", "b", 6.5], ["ZZ-3", "c", 7.5]])
    alan = {a["ad"]: a for a in _oner(istemci, icerik, "smm:sayim").json()["alanlar"]}
    assert (alan["kod"]["onerilen_sira"], alan["kod"]["oneri_nedeni"]) == (0, "icerik")
    assert (alan["miktar"]["onerilen_sira"], alan["miktar"]["oneri_nedeni"]) == (2, "icerik")
    # tamamlanamayan dosyada da adı açıkça benzeyen sütun önerilir (kendiliğinden uygulanmaz)
    icerik = _kitap(["Malzme Kodu", "Açıklama", "A", "B"], [["ZZ-1", "a", 5.5, 1.5], ["ZZ-2", "b", 6.5, 2.5], ["ZZ-3", "c", 7.5, 3.5]])
    alan = {a["ad"]: a for a in _oner(istemci, icerik, "smm:iade").json()["alanlar"]}
    assert (alan["kod"]["onerilen_sira"], alan["kod"]["oneri_nedeni"]) == (0, "benzer_ad") and alan["miktar"]["onerilen_sira"] is None


def test_oner_hicbir_sey_yazmaz_ve_okunamayan_dosyayi_aciklar(istemci, oturum):  # noqa: F811
    assert _oner(istemci, _kitap(FIYAT_BASLIK, FIYAT_SATIR), "fiyat_listesi").status_code == 200
    assert oturum.query(m.DosyaEslemesi).count() == 0 and oturum.query(m.DegisiklikKaydi).count() == 0
    assert _oner(istemci, b"", "fiyat_listesi").json()["kod"] == "bos_dosya"
    assert _oner(istemci, b"PK bozuk", "fiyat_listesi").json()["kod"] == "gecersiz_dosya"
    assert _oner(istemci, _kitap(["tek"], [[1], [2]]), "fiyat_listesi").json()["kod"] == "tablo_yok"
    r = _oner(istemci, _kitap(FIYAT_BASLIK, FIYAT_SATIR), "yok_boyle")
    assert r.status_code == 422 and r.json()["kod"] == "bilinmeyen_okuyucu"
    # satış geçmişi CSV de kabul eder; diğer okuyucularda yalnız xlsx
    veri = "Ürün Kodu;Müşteri;Tarih;Para Birimi;X1;X2\nZZ-U-1;C-001;2026-10-01;TL;12,5;100\n".encode()
    r = istemci.post(f"{TY}/esleme/oner", files={"dosya": ("s.csv", veri)}, data={"okuyucu": "satis_gecmisi"})
    assert r.status_code == 200 and r.json()["sayfa"] is None and [s["baslik"] for s in r.json()["sutunlar"]][-2:] == ["X1", "X2"]
    r = istemci.post(f"{TY}/esleme/oner", files={"dosya": ("s.csv", veri)}, data={"okuyucu": "fiyat_listesi"})
    assert r.status_code == 422 and r.json()["kod"] == "gecersiz_dosya"


@pytest.mark.parametrize("okuyucu, harita, basliklar, kod", [
    ("yok_boyle", {"fiyat": "B.Fyt"}, None, "bilinmeyen_okuyucu"),
    ("fiyat_listesi", {"olmayan_alan": "B.Fyt", "kod": "Malzeme Kodu"}, None, "gecersiz_alan"),
    ("fiyat_listesi", {"fiyat": "B.Fyt"}, None, "zorunlu_eksik"),                          # kod ne haritada ne başlıklarda
    ("fiyat_listesi", {"fiyat": "B.Fyt"}, ["Açıklama", "B.Fyt"], "zorunlu_eksik"),          # başlıklarda kod sütunu yok
    ("satin_alma", {"fiyat": "B.Fyt"}, FIYAT_BASLIK, "zorunlu_eksik"),                      # satın almada para birimi de zorunlu
    ("fiyat_listesi", {"kod": "B.Fyt", "fiyat": "b fyt"}, None, "ayni_baslik"),             # aynı başlık (normalize) iki alana
    ("fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "Açıklama"}, None, "tam_eslesme_cakismasi"),   # 'Açıklama' adıyla başka alan
    ("fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "Yok Böyle"}, FIYAT_BASLIK, "baslik_yok"),
    ("fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "  "}, None, "bos_baslik"),
    ("fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "Fiyat"}, None, "esleme_gerekmez"),  # hepsi adıyla zaten tanınıyor
    ("fiyat_listesi", {}, None, "bos_esleme"),
])
def test_kaydet_dogrulama_hatalari(istemci, oturum, okuyucu, harita, basliklar, kod):  # noqa: F811
    r = _kaydet(istemci, okuyucu, harita, basliklar)
    assert r.status_code == 422 and r.json()["kod"] == kod, r.text
    assert r.json()["mesaj"][0].isupper() or r.json()["mesaj"][0] == "'"
    assert oturum.query(m.DosyaEslemesi).count() == 0


def test_baslik_listesi_verilmeden_tum_zorunlu_alanlar_haritada_olmali(istemci):  # noqa: F811
    assert _kaydet(istemci, "fiyat_listesi", {"kod": "Stk", "fiyat": "B.Fyt"}).status_code == 201
    k = istemci.get(f"{TY}/eslemeler").json()["kayitlar"][0]
    assert k["basliklar"] == {"kod": "Stk", "fiyat": "B.Fyt"}


# ---------------------------------------------------------------- rol
def _rollu(oturum):
    from backend.depo.veritabani import oturum_ver
    from backend.tohum import parametreleri_tohumla
    app = uygulama_olustur(giris_zorunlu=True)
    app.dependency_overrides[oturum_ver] = lambda: oturum
    parametreleri_tohumla(oturum)
    istemciler = {}
    for ad, rol in (("alimci", "satin_alma"), ("izleyen", "izleyici"), ("muhasebeci", "muhasebe"), ("direktor", "genel_direktor")):
        ks.kullanici_olustur(oturum, ad, ad, rol, "gecici-sifre", sifre_degismeli=False)
        c = TestClient(app)
        assert c.post(f"{A}/kimlik/giris", json={"kullanici_adi": ad, "sifre": "gecici-sifre"}).status_code == 200
        istemciler[rol] = c
    return istemciler


def test_rol_satin_alma_kaydedemez_silemez_oner_her_rolde_calisir(oturum):
    c = _rollu(oturum)
    icerik = _kitap(FIYAT_BASLIK, FIYAT_SATIR)
    for rol in ("satin_alma", "izleyici", "muhasebe", "genel_direktor"):
        assert _oner(c[rol], icerik, "fiyat_listesi").status_code == 200, rol
        assert c[rol].get(f"{TY}/okuyucular").status_code == 200 and c[rol].get(f"{TY}/eslemeler").status_code == 200
    govde = ("fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "B.Fyt"}, FIYAT_BASLIK)
    assert _kaydet(c["satin_alma"], *govde).status_code == 403 and _kaydet(c["izleyici"], *govde).status_code == 403
    r = _kaydet(c["muhasebe"], *govde)
    assert r.status_code == 201 and r.json()["olusturan"] == "muhasebeci", r.text
    kimlik = r.json()["kimlik"]
    assert c["satin_alma"].delete(f"{TY}/eslemeler/{kimlik}").status_code == 403
    assert c["izleyici"].delete(f"{TY}/eslemeler/{kimlik}").status_code == 403
    assert oturum.query(m.DosyaEslemesi).count() == 1
    # satın alma rolü kaydedemez ama başkasının kaydettiği eşlemeyle kendi ekranında yükleyebilir; notta kaydeden görünür
    sz = m.Sezon(ad="2026-2027", baslangic=date(2026, 6, 1), bitis=date(2027, 5, 31)); oturum.add(sz); oturum.flush()
    sen = m.Senaryo(sezon_id=sz.id, tur="fiyat_calismasi", ad="A"); oturum.add(sen); oturum.flush()
    v = _fiyat_onizle(c["satin_alma"], sen.id, icerik)
    assert v.status_code == 200 and any("kaydeden: muhasebeci" in u for u in v.json()["ozet"]["uyarilar"]), v.text
    assert c["genel_direktor"].delete(f"{TY}/eslemeler/{kimlik}").status_code == 204
    assert _fiyat_onizle(c["satin_alma"], sen.id, icerik).status_code == 422


def test_rol_kurallari_ve_onbellek_istisnasi():
    yol = "/api/v1/toplu-yukleme/esleme/oner"
    assert all(ks.yazabilir_mi(rol, "POST", yol) for rol in ("izleyici", "satin_alma", "muhasebe", "genel_direktor"))
    assert not ks.yazabilir_mi("satin_alma", "POST", "/api/v1/toplu-yukleme/eslemeler")
    assert not ks.yazabilir_mi("satin_alma", "DELETE", "/api/v1/toplu-yukleme/eslemeler/3")
    assert ks.yazabilir_mi("muhasebe", "POST", "/api/v1/toplu-yukleme/eslemeler") and ks.yazabilir_mi("genel_direktor", "DELETE", "/api/v1/toplu-yukleme/eslemeler/3")
    assert onbellegi_temizlemeli_mi("POST", yol) is False and onbellegi_temizlemeli_mi("POST", "/api/v1/toplu-yukleme/eslemeler") is True


# ---------------------------------------------------------------- KVKK: yalnız başlık adları saklanır
def test_kvkk_kayitta_ve_gunlukte_hucre_degeri_yok(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(FIYAT_BASLIK, FIYAT_SATIR)
    assert "ZZ-KOD-771" in _oner(istemci, icerik, "fiyat_listesi").text   # örnekler yalnız yanıtta
    kimlik = _kaydet(istemci, "fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "B.Fyt"}, FIYAT_BASLIK).json()["kimlik"]
    assert _fiyat_onizle(istemci, sid, icerik).status_code == 200
    assert _kaydet(istemci, "fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "B.Fyt"}, FIYAT_BASLIK).status_code == 201   # güncelleme
    assert istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, icerik))]).status_code == 200
    assert istemci.delete(f"{TY}/eslemeler/{kimlik}").status_code == 204
    oturum.flush()
    gunluk = oturum.query(m.DegisiklikKaydi).filter(m.DegisiklikKaydi.tablo == "dosya_eslemesi").order_by(m.DegisiklikKaydi.id).all()
    assert [g.islem for g in gunluk] == ["ekle", "guncelle", "sil"]
    assert gunluk[0].yeni == {"okuyucu": "fiyat_listesi", "basliklar": {"fiyat": "B.Fyt"}} and gunluk[2].eski == gunluk[0].yeni and gunluk[2].yeni is None
    # test veritabanının TAMAMINDA (her tablo, her sütun) dosyadaki hücre değerleri aranır
    degerler = [str(v) for r in FIYAT_SATIR for v in r]
    baglanti = oturum.connection()
    for tablo in inspect(baglanti).get_table_names():
        dokum = " ".join(str(satir) for satir in baglanti.execute(text(f'SELECT * FROM "{tablo}"')))
        assert not [d for d in degerler if d in dokum], tablo


def test_kvkk_kayit_yalniz_baslik_adlarini_tasir(istemci, oturum):  # noqa: F811
    assert _kaydet(istemci, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201
    k = oturum.query(m.DosyaEslemesi).one()
    assert {c.name for c in m.DosyaEslemesi.__table__.columns} == {"id", "olusturma_zamani", "olusturan", "okuyucu", "baslik_imzasi", "harita",
                                                                   "basliklar", "guncelleme_zamani"}
    assert (k.okuyucu, k.baslik_imzasi, k.harita, k.basliklar, k.olusturan) == ("satis_gecmisi", "x1|x2", {"fiyat": "x1", "adet": "x2"},
                                                                               {"fiyat": "X1", "adet": "X2"}, "sistem")


# ---------------------------------------------------------------- tanıma ucu
def test_tani_kayitli_eslemeyle_tanir_ve_not_duser(istemci):  # noqa: F811
    icerik = _kitap(FIYAT_BASLIK, FIYAT_SATIR)
    s = istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, icerik))]).json()["dosyalar"][0]
    assert s["taninan"] is False and s["eslenebilir"] is True and s["basliklar"] == FIYAT_BASLIK, s
    assert _kaydet(istemci, "fiyat_listesi", {"kod": "Malzeme Kodu", "fiyat": "B.Fyt"}, FIYAT_BASLIK).status_code == 201
    s = istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, icerik))]).json()["dosyalar"][0]
    assert s["taninan"] is True and (s["tur"], s["ekran"], s["bicim"]) == ("fiyat_listesi", "malzeme_fiyatlari", "tablo"), s
    assert s["yukleme"] == {"tip": "fiyat_listesi", "kaynak": None} and s["gereken"] == ["calisma", "gecerlilik_basi", "neden"]
    assert any("kayıtlı eşlemeyle okundu" in n for n in s["notlar"]) and s["eslenebilir"] is False
    # satış geçmişi: kayıt o okuyucuda; başka türde aynı başlıklar tanınmaz
    satis = _kitap(SATIS_BASLIK, SATIS_SATIR)
    assert istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, satis))]).json()["dosyalar"][0]["taninan"] is False
    assert _kaydet(istemci, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201
    s = istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, satis))]).json()["dosyalar"][0]
    assert (s["taninan"], s["tur"], s["yukleme"]) == (True, "satis_gecmisi", {"tip": "satis_gecmisi", "kaynak": None}), s
    assert sum("kayıtlı eşlemeyle okundu" in n for n in s["notlar"]) == 2


def test_tani_adla_taninan_dosyada_kayit_devreye_girmez(istemci):  # noqa: F811
    from tests.backend.test_dosya_tanima import _sablon, dd
    assert _kaydet(istemci, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201
    s = istemci.post(f"{TY}/tani", files=[("dosyalar", (AD, _sablon("07", dd.p_sade)))]).json()["dosyalar"][0]
    assert s["taninan"] and s["tur"] == "satis_gecmisi" and s["notlar"] == []


def test_tani_eslenebilir_yalniz_okunabilir_tabloda():
    tablo = dt.tani(_kitap(["Ad", "Soyad", "Şehir"], [["a", "b", "c"], ["d", "e", "f"]]), AD)
    assert tablo["taninan"] is False and tablo["eslenebilir"] is True
    assert dt.tani(_kitap(["Ad", "Soyad", "Şehir"], []), AD)["eslenebilir"] is False      # yalnız başlık, veri yok
    assert dt.tani(_kitap(["tek sütun"], [[1], [2]]), AD)["eslenebilir"] is False
    assert dt.tani(b"", AD)["eslenebilir"] is False and dt.tani(b"PK bozuk", AD)["eslenebilir"] is False
    assert dt.tani(b"bu excel degil", "not.txt")["eslenebilir"] is False
    taninan = dt.tani(_kitap(["urun_kodu", "musteri", "tarih", "fiyat", "para_birimi", "adet"], [["U", "C", "2026-10-01", 1, "TL", 2]]), AD)
    assert taninan["taninan"] is True and taninan["eslenebilir"] is False


# ---------------------------------------------------------------- şema yükseltme: eski veritabanına tablo eklenir
def test_eski_veritabaninda_uygulama_acilisi_tabloyu_olusturur(tmp_path, monkeypatch):
    """Canlıdaki kalıp: ilk istekte `oturum_ver` → `Base.metadata.create_all` (yalnız EKSİK tabloları oluşturur, var olana dokunmaz)."""
    engine = vt.motor_olustur(f"sqlite:///{tmp_path / 'eski.db'}")
    vt.Base.metadata.create_all(engine)
    with engine.begin() as c:   # eşleme tablosu olmayan eski kurulum + içinde veri
        c.execute(text("DROP TABLE dosya_eslemesi"))
        c.execute(text("INSERT INTO sezon (ad, baslangic, bitis, olusturan) VALUES ('2025-2026', '2025-06-01', '2026-05-31', 'eski')"))
    assert "dosya_eslemesi" not in inspect(engine).get_table_names()
    from backend.depo import yedek
    monkeypatch.setattr(yedek, "gunluk_yedek_al", lambda *a, **k: None)   # gerçek veritabanı yedeğine dokunulmasın
    monkeypatch.setattr(vt, "motor_olustur", lambda *a, **k: engine)
    monkeypatch.setattr(vt, "_ENGINE", None)
    monkeypatch.setattr(vt, "_SESSION", None)
    c = TestClient(uygulama_olustur(giris_zorunlu=False))   # gerçek oturum_ver (override yok)
    assert c.get(f"{TY}/eslemeler").json() == {"kayitlar": []}
    assert "dosya_eslemesi" in inspect(engine).get_table_names()
    kolonlar = {k["name"] for k in inspect(engine).get_columns("dosya_eslemesi")}
    assert kolonlar == {c.name for c in m.DosyaEslemesi.__table__.columns}
    assert _kaydet(c, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201
    r = c.post(f"{A}/satis-gecmisi/onizle", files={"dosya": (AD, _kitap(SATIS_BASLIK, SATIS_SATIR))})
    assert r.status_code == 200 and "kayıtlı eşlemeyle okundu" in r.text   # gerçek oturumla: istek bağlamı + ayrı oturumda kayıt
    with engine.connect() as b:
        assert b.execute(text("SELECT ad FROM sezon WHERE olusturan = 'eski'")).scalar() == "2025-2026"   # eski veri yerinde
        assert b.execute(text("SELECT COUNT(*) FROM dosya_eslemesi")).scalar() == 1
    assert _kaydet(c, "satis_gecmisi", {"fiyat": "X1", "adet": "X2"}, SATIS_BASLIK).status_code == 201   # ikinci açılış / güncelleme
    engine.dispose()


def test_tablo_hic_yoksa_okuma_bugunku_gibi_calisir(tmp_path):
    """Savunma: eşleme tablosu olmayan bir oturumda (create_all çalışmamış betik) kayıt yüklemesi hata vermez, boş döner."""
    engine = vt.motor_olustur(f"sqlite:///{tmp_path / 'tablosuz.db'}")
    vt.Base.metadata.create_all(engine, tables=[m.Sezon.__table__])
    with vt.oturum_fabrikasi(engine)() as s:
        assert de.kayitlari_yukle(s) == []
        de.baglam_kur(s)
        with pytest.raises(DogrulamaHatasi):
            eo.baslik_satirini_bul(BELIRSIZ, ALANLAR, akilli=True, okuyucu="deneme")
    engine.dispose()


def test_zorunlular_adla_bulununca_kayitli_istege_bagli_sutun_yine_okunur():
    # 03.12.2026: tanıma "kayıtlı eşlemeyle okundu → Açıklama" derken okuyucu sütunu yok sayıyordu (zorunlular adla eşleşince erken dönüş)
    eo.kayitli_eslemeleri_ayarla([_kayit(ad="tanim")])
    tablo = [["Malzeme Kodu", "Miktar", "Tutar", "Tanım"]] + [[r[0], r[2], r[3], r[1]] for r in VERI]
    e = eo.baslik_satirini_bul(tablo, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun == {"kod": 0, "miktar": 1, "tutar": 2, "ad": 3} and e.eksik_istege_bagli == []
    assert e.tahminler == ["'Tanım' sütunu kayıtlı eşlemeyle okundu → Açıklama (kaydeden: esma, 02.12.2026)."]
    assert eo.tahminleri_al() == e.tahminler
    assert eo.baslik_satirini_bul(tablo, ALANLAR, akilli=True, okuyucu="baska").sutun == {"kod": 0, "miktar": 1, "tutar": 2}   # başka okuyucu
    assert eo.tahminleri_al() == []
