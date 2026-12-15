"""Risksiz yükleme, kural 4 (Plan 2d): Fiyat Çalışması okuyucularında mutabakat. Dosyalar bellekte üretilen uydurma küçük kitaplardır;
beklenen rakamlar elle hesaplanmıştır."""
from decimal import Decimal as D_

from sqlalchemy import select

from backend.depo import modeller as m
from backend.servisler import mutabakat as mb
from tests.backend.test_api import _senaryo, istemci  # noqa: F401  (fixture)
from tests.backend.test_canias_alim_stok_raporu import TUZ, URUN_A, URUN_B, _alim, _alimlar, _stok, _stoklar, _urunler
from tests.backend.test_canias_alim_stok_raporu import _malzeme as _canias_malzeme
from tests.backend.test_yukleme_guvenligi_fiyat import FL, SA, SD, UA, _gecerli, _kitap, _malzeme, _urun, _yolla


def _mu(r):
    assert r.status_code == 200, r.text
    return r.json()["ozet"]["mutabakat"]


def _atlanan(mu) -> dict:
    return {a["neden"]: (a["satir"], None if a["toplam"] is None else D_(a["toplam"])) for a in mu["atlanan"]}


def _satir(mu):
    return mu["dosyada"]["satir"], mu["yazilacak"]["satir"], mu["yazilacak"]["kalem"]


# ---------------------------------------------------------------- fiyat listesi (şablon / S.ALMA BF düzeni): satır sayısı
FIYAT_LISTESI = [["M-1", 6], ["M-2", 5], ["M-3", 7], ["Y-9", 3], ["M-4", "abc"], [None, 99], ["M-1", 8], ["M-5", None]]


def _fiyat_listesi_hazirla(c, oturum):
    sid = _senaryo(c)
    for kod, kaynak in (("M-1", "import"), ("M-2", "import"), ("M-3", "elle"), ("M-4", "import")):
        _malzeme(c, oturum, sid, kod, "5", kaynak=kaynak)
    return sid


def test_fiyat_listesi_mutabakati_her_satir_bir_kutuda(istemci, oturum):  # noqa: F811
    sid = _fiyat_listesi_hazirla(istemci, oturum)
    icerik = _kitap(["Malzeme", "Fiyat"], FIYAT_LISTESI)
    mu = _mu(_yolla(istemci, FL, icerik, senaryo=sid, gecerlilik_basi="2026-10-01"))
    assert mu["birim"] == "satir" and mu["tutuyor"] is True and mu["dosyada"]["toplam"] is None
    assert _satir(mu) == (8, 1, 1)   # yalnız M-1 (son satırı: 8) yazılır
    assert _atlanan(mu) == {"fiyati_yok": (1, None), "elle_korunan": (1, None), "degismedi": (1, None), "fiyati_bos": (1, None),
                            "yinelenen": (1, None), "kodu_bos": (1, None), "okunamadi": (1, None)}
    r = _yolla(istemci, FL + "/uygula", icerik, senaryo=sid, gecerlilik_basi="2026-10-01", neden="zam")
    assert r.status_code == 200 and r.json()["kodlar"] == ["M-1"] and _gecerli(oturum, sid, "M-1") == D_(8)


def test_fiyat_listesi_canias_alimlar_mutabakati_secilmeyen_satirlar(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    _canias_malzeme(istemci, oturum, sid, "A-1", "5")
    icerik = _alimlar([_alim("A-1", "01.06.2026", 10, 4, "TL"),      # önceki alış: seçilmedi
                       _alim("A-1", "02.06.2026", 10, 6, "TL"),      # son alış: yazılır
                       _alim("B-9", "02.06.2026", 5, 3, "TL"),       # kartı yok
                       _alim("A-1", "02.06.2026", 0, 6, "TL"),       # miktarı sıfır
                       _alim("A-1", "02.06.2026", 5, 0, "TL"),       # fiyatı sıfır
                       _alim("A-1", "x", 5, 6, "TL")])               # tarihi okunamadı
    mu = _mu(_yolla(istemci, FL, icerik, senaryo=sid, gecerlilik_basi="2026-10-01"))
    assert mu["birim"] == "satir" and mu["tutuyor"] is True and _satir(mu) == (6, 1, 1)
    assert _atlanan(mu) == {"kart_yok": (1, None), "secilmedi": (1, None), "sifir_fiyat": (1, None), "sifir_miktar": (1, None),
                            "okunamadi": (1, None)}


# ---------------------------------------------------------------- satın alma (Veri Aktar): satır sayısı
def test_satin_alma_mutabakati_bozuk_kodun_diger_satiri_da_yazilmaz(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    icerik = _kitap(["Malzeme", "Açıklama", "Para Birimi", "Fiyat"],
                    [["Y-1", "Tuz", "TL", 4], ["Y-2", "Şeker", "TL", "abc"], ["Y-2", "Şeker", "TL", 5], [None, "Ara toplam", None, 9],
                     ["Y-1", "Tuz", "TL", 4.5]])
    mu = _mu(_yolla(istemci, SA + "/onizle", icerik, senaryo=sid))
    assert mu["birim"] == "satir" and mu["tutuyor"] is True and _satir(mu) == (5, 1, 1)
    # Y-2'nin bozuk satırı + aynı kodun okunabilen satırı (kod listeden çıkar): 2 satır okunamadı
    assert _atlanan(mu) == {"yinelenen": (1, None), "kodu_bos": (1, None), "okunamadi": (2, None)}


# ---------------------------------------------------------------- üretim adetleri: Hedef Üretim toplamı
URETIM_BASLIK = ["Ürün Kodu", "Ürün Adı", "Hedef Vardiyalık Üretim"]
URETIM = [["U-1", "A", 90], ["U-2", "B", 50], ["U-3", "C", "#DIV/0!"], [None, "Toplam", 140], ["U-2", "B", 60]]


def test_uretim_adetleri_mutabakati_miktarla(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    assert _yolla(istemci, UA + "/uygula", _kitap(URETIM_BASLIK, [["U-1", "A", 90]]), senaryo=sid, neden="ilk").status_code == 200
    mu = _mu(_yolla(istemci, UA + "/onizle", _kitap(URETIM_BASLIK, URETIM), senaryo=sid))
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (5, 340)
    assert (*_satir(mu)[1:], D_(mu["yazilacak"]["toplam"])) == (1, 1, 50)   # U-2'nin ilk satırı
    assert _atlanan(mu) == {"degismedi": (1, D_(90)), "yinelenen": (1, D_(60)), "kodu_bos": (1, D_(140)), "okunamadi": (1, D_(0))}


# ---------------------------------------------------------------- stokta kalan: şablon (satır) ve Canias Stok Raporu Detay (miktar)
def test_stokta_kalan_sablon_mutabakati(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    _urun(istemci, "S-1")
    icerik = _kitap(["Ürün Kodu", "Stok Adedi", "Birim Maliyet"], [["S-1", 10, 5], ["X-9", 1, 1]])
    mu = _mu(_yolla(istemci, SD + "/onizle", icerik, senaryo=sid))
    assert mu["birim"] == "satir" and mu["tutuyor"] is True and _satir(mu) == (2, 1, 1)
    assert _atlanan(mu) == {"hatali": (1, None)}   # ürün bulunamadı


def test_stokta_kalan_canias_stok_detay_mutabakati(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A, URUN_B)
    icerik = _stoklar([_stok(URUN_A, "D01", 1000, 17.73), _stok(URUN_A, "D02", 500, 20), _stok(URUN_A, "D03", -10, 25),
                       _stok(URUN_B, "D01", 0, None), _stok(TUZ, "D01", 300, 4, birim="KG"), _stok("PLT.00004", "D09", 10, 15)])
    mu = _mu(_yolla(istemci, SD + "/onizle", icerik, ad="Stok Raporu Detay.xl" + "sx", senaryo=sid))
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"])) == (6, 1800)
    assert (*_satir(mu)[1:], D_(mu["yazilacak"]["toplam"])) == (3, 1, 1490)   # üç depo satırı tek ürüne toplanır
    assert _atlanan(mu) == {"kart_yok": (2, D_(310)), "sifir_miktar": (1, D_(0))}


# ---------------------------------------------------------------- satış geçmişi: adet toplamı
def test_satis_gecmisi_mutabakati_hatali_ve_zaten_kayitli(istemci, oturum):  # noqa: F811
    _urun(istemci, "S-1")
    b = ["Ürün Kodu", "Müşteri", "Fatura Tarihi", "Birim Fiyat", "Döviz", "Miktar"]
    iyi = ["S-1", "Test Market", "15.06.2025", "35,40", "TL", 100]
    mu = _mu(_yolla(istemci, "satis-gecmisi/onizle", _kitap(b, [iyi, ["X-9", "Test Market", "15.06.2025", "1", "TL", 5]])))
    assert mu["birim"] == "miktar" and mu["tutuyor"] is True
    assert (mu["dosyada"]["satir"], D_(mu["dosyada"]["toplam"]), mu["yazilacak"]["satir"], D_(mu["yazilacak"]["toplam"])) == (2, 105, 1, 100)
    assert _atlanan(mu) == {"hatali": (1, D_(5))}   # ürün bulunamadı
    assert _yolla(istemci, "satis-gecmisi/yukle", _kitap(b, [iyi])).status_code == 200
    mu = _mu(_yolla(istemci, "satis-gecmisi/onizle", _kitap(b, [iyi])))
    assert mu["tutuyor"] is True and mu["yazilacak"]["satir"] == 0 and _atlanan(mu) == {"zaten_kayitli": (1, D_(100))}


# ---------------------------------------------------------------- liste fiyatları: satır sayısı
def test_liste_fiyatlari_mutabakati(istemci, oturum):  # noqa: F811
    _urun(istemci, "B-1", ad="Berrak Turşu 370 ml")
    b = ["Ürün Kodu", "Yıl", "Liste Fiyatı"]
    assert _yolla(istemci, "liste-fiyatlari/yukle", _kitap(b, [["B-1", 2025, "49,90"], ["B-1", 2022, "30"]])).status_code == 200
    icerik = _kitap(b, [["B-1", 2025, "54,90"], ["B-1", 2024, "39,90"], ["B-1", 2022, "30"], ["B-1", 2023, "x"]])
    mu = _mu(_yolla(istemci, "liste-fiyatlari/onizle", icerik))
    assert mu["birim"] == "satir" and mu["tutuyor"] is True and mu["dosyada"]["satir"] == 4 and mu["yazilacak"]["satir"] == 2
    assert _atlanan(mu) == {"degismedi": (1, None), "hatali": (1, None)}


# ---------------------------------------------------------------- sessiz eleme: fark görünür, yazan istek reddedilir
def test_fiyat_okuyucusu_satiri_sessizce_elerse_yukleme_reddedilir(istemci, oturum, monkeypatch):  # noqa: F811
    sid = _fiyat_listesi_hazirla(istemci, oturum)
    assert _yolla(istemci, UA + "/uygula", _kitap(URETIM_BASLIK, [["U-1", "A", 90]]), senaryo=sid, neden="ilk").status_code == 200
    gercek = mb.Mutabakat.atla
    monkeypatch.setattr(mb.Mutabakat, "atla",
                        lambda self, neden, deger=None, satir=1: None if neden == "okunamadi" else gercek(self, neden, deger, satir))
    fiyat = _kitap(["Malzeme", "Fiyat"], FIYAT_LISTESI)
    mu = _mu(_yolla(istemci, FL, fiyat, senaryo=sid, gecerlilik_basi="2026-10-01"))
    assert mu["tutuyor"] is False and mu["fark"]["satir"] == 1
    r = _yolla(istemci, FL + "/uygula", fiyat, senaryo=sid, gecerlilik_basi="2026-10-01", neden="zam")
    assert r.status_code == 422 and r.json()["kod"] == "mutabakat_farki", r.text
    assert _gecerli(oturum, sid, "M-1") == D_(5)   # hiçbir şey yazılmadı
    uretim = _kitap(URETIM_BASLIK, URETIM)
    assert _mu(_yolla(istemci, UA + "/onizle", uretim, senaryo=sid))["tutuyor"] is False
    r = _yolla(istemci, UA + "/uygula", uretim, senaryo=sid, neden="rev", sorunlu_onay="true")
    assert r.status_code == 422 and r.json()["kod"] == "mutabakat_farki", r.text
    assert {k.urun_kodu for k in oturum.scalars(select(m.UretimKapasitesi).where(m.UretimKapasitesi.senaryo_id == sid))} == {"U-1"}


# ---------------------------------------------------------------- okunmayan sütunlar notu (Plan 2e): bilgi, onay istemez
def test_okunmayan_sutunlar_fiyat_okuyucularinda_listelenir(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    _malzeme(istemci, oturum, sid, "M-1", "5")
    _urun(istemci, "S-1")
    r = _yolla(istemci, FL, _kitap(["Malzeme", "Not", "Fiyat", "Ambar  Çıkan", "Not"], [["M-1", "x", 6, 3, "y"]]), senaryo=sid,
               gecerlilik_basi="2026-10-01")
    assert r.status_code == 200 and r.json()["ozet"]["okunmayan_sutunlar"] == ["Not", "Ambar Çıkan"]   # yinelenen ad bir kez, boşluk sade
    assert r.json()["ozet"]["tahminli"] is False and r.json()["degisen"] == [{"kod": "M-1", "eski": "5", "yeni": "6"}]
    r = _yolla(istemci, UA + "/onizle", _kitap(URETIM_BASLIK + ["Depo"], [["U-1", "A", 90, "D1"]]), senaryo=sid)
    assert r.json()["ozet"]["okunmayan_sutunlar"] == ["Depo"]
    r = _yolla(istemci, SD + "/onizle", _kitap(["Ürün Kodu", "Stok Adedi", "Birim Maliyet", "Raf"], [["S-1", 10, 5, "R1"]]), senaryo=sid)
    assert r.json()["ozet"]["okunmayan_sutunlar"] == ["Raf"]
    b = ["Ürün Kodu", "Müşteri", "Fatura Tarihi", "Birim Fiyat", "Döviz", "Miktar", "Fatura No"]
    r = _yolla(istemci, "satis-gecmisi/onizle", _kitap(b, [["S-1", "Test Market", "15.06.2025", "35,40", "TL", 100, "F-1"]]))
    assert r.json()["ozet"]["okunmayan_sutunlar"] == ["Fatura No"]
    r = _yolla(istemci, UA + "/onizle", _kitap(URETIM_BASLIK, [["U-1", "A", 90]]), senaryo=sid)   # hepsi okunan dosyada not yok
    assert r.json()["ozet"]["okunmayan_sutunlar"] == []


# ---------------------------------------------------------------- Plan 2g: denetim (2f) bulguları
def test_uretim_ilk_satir_kodu_doluysa_birim_satiri_sayilmaz_gorunur(istemci, oturum):  # noqa: F811
    """Başlığın altındaki ilk satırın sayıları boşsa 'birim satırı' diye geçilir; kodu doluysa gizli kutuya değil 'miktarı boş'a girer."""
    sid = _senaryo(istemci)
    mu = _mu(_yolla(istemci, UA + "/onizle", _kitap(URETIM_BASLIK, [["U-9", "Dokuz", None], ["U-1", "A", 90]]), senaryo=sid))
    assert mu["tutuyor"] is True and mu["dosyada"]["satir"] == 2 and mu["veri_disi_satir"] == 0
    assert _atlanan(mu) == {"miktari_bos": (1, D_(0))}
    mu = _mu(_yolla(istemci, UA + "/onizle", _kitap(URETIM_BASLIK, [[None, None, "(adet)"], ["U-1", "A", 90]]), senaryo=sid))
    assert mu["tutuyor"] is True and mu["dosyada"]["satir"] == 1 and mu["veri_disi_satir"] == 1 and _atlanan(mu) == {}


def test_satin_alma_yalniz_kart_farki_yazilacak_sayilmaz(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    _malzeme(istemci, oturum, sid, "M-1", "5")
    icerik = _kitap(["Malzeme", "Açıklama", "Para Birimi", "Fiyat"], [["M-1", "Yeni ad", "TL", 5]])
    mu = _mu(_yolla(istemci, SA + "/onizle", icerik, senaryo=sid))
    assert mu["tutuyor"] is True and _satir(mu) == (1, 0, 0) and _atlanan(mu) == {"kart_farki": (1, None)}
    r = _yolla(istemci, SA + "/uygula", icerik, senaryo=sid, gecerlilik_basi="2026-10-01", neden="kart")
    assert r.status_code == 200, r.text
    assert r.json()["kart_guncellenen"] == 0 and r.json()["mutabakat"]["yazilacak"]["satir"] == 0
    r = _yolla(istemci, SA + "/uygula", icerik, senaryo=sid, gecerlilik_basi="2026-10-01", neden="kart", kartlari_guncelle="true")
    assert r.status_code == 200, r.text
    assert r.json()["kart_guncellenen"] == 1 and r.json()["mutabakat"]["yazilacak"]["satir"] == 1 and r.json()["mutabakat"]["tutuyor"] is True


def test_canias_alimlar_ayni_gun_farkli_para_tek_satir_yazilir(istemci, oturum):  # noqa: F811
    sid = _senaryo(istemci)
    _canias_malzeme(istemci, oturum, sid, "A-1", "5")
    icerik = _alimlar([_alim("A-1", "02.06.2026", 10, 6, "TL"), _alim("A-1", "02.06.2026", 5, 1, "USD")])
    mu = _mu(_yolla(istemci, FL, icerik, senaryo=sid, gecerlilik_basi="2026-10-01"))
    assert mu["tutuyor"] is True and _satir(mu) == (2, 1, 1) and _atlanan(mu) == {"secilmedi": (1, None)}


def test_fiyat_yukleme_sonucunda_mutabakat_doner(istemci, oturum):  # noqa: F811
    sid = _fiyat_listesi_hazirla(istemci, oturum)
    _urun(istemci, "S-1")
    r = _yolla(istemci, FL + "/uygula", _kitap(["Malzeme", "Fiyat"], FIYAT_LISTESI), senaryo=sid, gecerlilik_basi="2026-10-01", neden="zam")
    assert r.status_code == 200 and _satir(r.json()["mutabakat"]) == (8, 1, 1) and r.json()["mutabakat"]["tutuyor"] is True, r.text
    r = _yolla(istemci, UA + "/uygula", _kitap(URETIM_BASLIK, [["U-1", "A", 90]]), senaryo=sid, neden="ilk")
    assert r.status_code == 200 and D_(r.json()["mutabakat"]["yazilacak"]["toplam"]) == 90, r.text
    r = _yolla(istemci, SD + "/uygula", _kitap(["Ürün Kodu", "Stok Adedi", "Birim Maliyet"], [["S-1", 10, 5]]), senaryo=sid, neden="devir")
    assert r.status_code == 200 and _satir(r.json()["mutabakat"]) == (1, 1, 1), r.text


def test_fiyat_yazan_her_uc_fark_varsa_reddeder(istemci, oturum, monkeypatch):  # noqa: F811
    """Okuyucu hatası benzetimi: yazılan satırlar sayılmıyor. `mb.denetle` çağrısı olan her yazan uç 422 dönmeli ve bir şey yazmamalı."""
    sid = _senaryo(istemci)
    _urun(istemci, "S-1")
    _urunler(istemci, URUN_A, URUN_B)
    _canias_malzeme(istemci, oturum, sid, "A-1", "5")
    monkeypatch.setattr(mb.Mutabakat, "yaz", lambda self, deger=None, satir=1: None)
    denemeler = [
        (SA + "/uygula", _kitap(["Malzeme", "Açıklama", "Para Birimi", "Fiyat"], [["Y-1", "Tuz", "TL", 4]]), "d.xl" + "sx",
         {"gecerlilik_basi": "2026-10-01", "neden": "x"}),
        (SD + "/uygula", _kitap(["Ürün Kodu", "Stok Adedi", "Birim Maliyet"], [["S-1", 10, 5]]), "d.xl" + "sx", {"neden": "x"}),
        (SD + "/uygula", _stoklar([_stok(URUN_A, "D01", 1000, 17.73)]), "Stok Raporu Detay.xl" + "sx", {"neden": "x"}),
        (FL + "/uygula", _alimlar([_alim("A-1", "02.06.2026", 10, 6, "TL")]), "d.xl" + "sx", {"gecerlilik_basi": "2026-10-01", "neden": "x"}),
    ]
    for yol, icerik, ad, alan in denemeler:
        r = _yolla(istemci, yol, icerik, ad=ad, senaryo=sid, **alan)
        assert r.status_code == 422 and r.json()["kod"] == "mutabakat_farki", (yol, ad, r.text)
    assert oturum.scalar(select(m.Malzeme).where(m.Malzeme.kod == "Y-1")) is None   # kart açılmadı
    assert _gecerli(oturum, sid, "A-1") == D_(5)                                      # fiyat yazılmadı
