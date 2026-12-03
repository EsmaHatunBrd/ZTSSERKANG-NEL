"""Akıllı sütun eşleme (excel_ortak.akilli_eslestir): başlık adı tanınmayınca sütun, adının benzerliğinden ve içeriğinden tanınır.

Güvence: (1) tahmin edilen eşleme, başlıklar doğru yazılmış dosyadaki eşlemeyle sütun sütun AYNIDIR; (2) kararsızlıkta tahmin
edilmez, hata mesajı adayları söyler; (3) tanınan her sütun önizleme uyarısında görünür. Dosyalar kodla üretilir."""
import importlib.util
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook

from backend.servisler import excel_ortak as eo
from backend.servisler.excel_ortak import Alan
from backend.servisler.hatalar import DogrulamaHatasi
from tests.backend.test_api import istemci  # noqa: F401  (fixture)

KOK = Path(__file__).resolve().parents[2]


def _yukle(ad: str):
    spec = importlib.util.spec_from_file_location(ad.replace("-", "_"), KOK / "scripts" / f"{ad}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ay = _yukle("12-02-2026-esleme-ayikla")
dd = ay.dd


def _alanlar(no: str) -> list[Alan]:
    if no == "06":
        from backend.servisler import stok_devri_servisi as sd
        return [Alan(a, (a,) + sd.ESANLAMLAR.get(a, ()), zorunlu=a in sd.ZORUNLU_SUTUNLAR) for a in sd.SUTUNLAR]
    if no == "07":
        from backend.servisler import satis_okuyucu as so
        return [Alan(b, (b,) + so.ESANLAMLAR.get(b, ())) for b in so.BASLIKLAR]
    if no == "08":
        from backend.servisler import liste_servisi as ls, satis_okuyucu as so
        return [Alan(b, (b,) + so.ESANLAMLAR.get(b, ()), zorunlu=b not in ls.ISTEGE_BAGLI) for b in ls.BASLIKLAR]
    return ay.alanlar_bul(no)


SABLONLAR = ["01", "02", "03", "06", "07", "08", "10", "11", "12", "13", "14", "15", "16"]


def _satirlar(no: str, duzen: str | None) -> list[list]:
    t = next(x for x in dd.uret.SABLONLAR if x.no == no)
    wb = dd.uret.kitap(t, dolu=True)
    ad = wb.sheetnames[0]
    if duzen:
        dd.ZOR_DUZEN[duzen](wb, ad)
    return [list(r) for r in wb[ad].iter_rows(values_only=True)]


@pytest.mark.parametrize("no", SABLONLAR)
@pytest.mark.parametrize("duzen", ["kisaltma", "yazim_hatasi"])
def test_tahmin_edilen_esleme_dogru_eslemeyle_ayni(no, duzen):
    alanlar = _alanlar(no)
    dogru = eo.baslik_satirini_bul(_satirlar(no, None), alanlar)
    bulunan = eo.baslik_satirini_bul(_satirlar(no, duzen), alanlar, akilli=True)
    eo.tahminleri_al()
    assert bulunan.satir == dogru.satir
    for alan, sutun in bulunan.sutun.items():
        assert dogru.sutun.get(alan) == sutun, f"{alan}: yanlış sütun {sutun} (doğrusu {dogru.sutun.get(alan)})"
    zorunlu = {a.ad for a in alanlar if a.zorunlu}
    assert zorunlu <= set(bulunan.sutun)
    assert bulunan.tahminler and all("tanındı" in t for t in bulunan.tahminler)


@pytest.mark.parametrize("no", SABLONLAR)
def test_baslik_adlari_tamamen_yoksa_tahmin_edilmez_ya_da_dogru_eslenir(no):
    """Başlıklar 'Sütun 1, Sütun 2 ...' ise: ya reddedilir ya da bulunan eşleme doğrudur. Yanlış eşleme hiçbir zaman dönmez."""
    alanlar = _alanlar(no)
    dogru = eo.baslik_satirini_bul(_satirlar(no, None), alanlar)
    try:
        bulunan = eo.baslik_satirini_bul(_satirlar(no, "adsiz"), alanlar, akilli=True)
    except DogrulamaHatasi:
        return
    finally:
        eo.tahminleri_al()
    assert {a: bulunan.sutun[a] for a in bulunan.sutun} == {a: dogru.sutun[a] for a in bulunan.sutun}


# ---------------------------------------------------------------- yapı taşları
def test_kodlar_tarih_sanilmaz():
    p = eo.sutun_profili(["99.10.001", "99.11.003", "03.004.001.002.00010"])
    assert p["tarih"] == 0 and p["kod"] == 1 and eo.tur_uyumu("kod", p) == 1
    assert eo.sutun_profili(["15.10.2026", "2026-10-16", "01.02.26"])["tarih"] == 1
    assert eo.sutun_profili(["32.13.2026"])["tarih"] == 0   # olmayan gün / ay


def test_sutun_profili_turleri_ayirir():
    assert eo.sutun_profili(["TL", "USD", "tl"])["para"] == 1
    assert eo.sutun_profili(["KG", "AD", "Mt"])["birim"] == 1
    assert eo.sutun_profili([1.5, "2,75", "18,50 TL"])["sayi"] == 1
    assert eo.sutun_profili([2024, 2025])["yil"] == 1
    assert eo.tur_uyumu("kod", eo.sutun_profili([1.5, 2.25])) == 0   # kesirli sayılar kod değildir
    assert eo.sutun_profili([None, "", "  "]) == {"n": 0}


def test_ad_benzerligi_kisaltma_ve_yazim_hatasi():
    a = Alan("kod", ("Malzeme Kodu", "Stok Kodu"))
    assert eo.ad_benzerligi("MALZEME KODU", a) == 1.0
    assert eo.ad_benzerligi("Mlzm. Kd.", a) >= eo.AD_ESIGI
    assert eo.ad_benzerligi("Malzme Kodu", a) >= eo.AD_ESIGI
    assert eo.ad_benzerligi("Müşteri Adı", a) < eo.AD_ESIGI
    assert eo.ad_benzerligi(None, a) == 0


def test_alan_turu_addan_cikarilir():
    tur = lambda ad, gorunen: eo.alan_turu(Alan(ad, (gorunen,)))   # noqa: E731
    assert tur("kod", "Malzeme") == "kod" and tur("urun_kodu", "urun_kodu") == "kod" and tur("hesap", "Hesap Kodu") == "kod"
    assert tur("fiyat", "Bütçe Birim Fiyatları") == "sayi" and tur("stok_birim_maliyet", "stok_birim_maliyet") == "sayi"
    assert tur("birim", "Stok Birimi") == "birim" and tur("para", "Para Birimi") == "para"
    assert tur("tarih", "Belge Tarihi") == "tarih" and tur("yil", "yil") == "yil" and tur("ad", "Açıklama") == "metin"
    assert eo.alan_turu(Alan("x", ("Açıklama",), tur="kod")) == "kod"   # açıkça verilen tür geçerlidir


def _tablo(baslik: list, satirlar: list[list]) -> list[list]:
    return [baslik] + satirlar


ALANLAR = [Alan("kod", ("Malzeme Kodu",)), Alan("miktar", ("Miktar",)), Alan("tutar", ("Tutar",)), Alan("ad", ("Açıklama",), zorunlu=False)]
VERI = [["A-1", "Biber", 10, 125.5], ["A-2", "Hıyar", 4, 80.25], ["A-3", "Tuz", 7, 12.0]]


def test_iki_sayi_sutunu_adsizsa_tahmin_edilmez_adaylar_soylenir():
    with pytest.raises(DogrulamaHatasi) as h:
        eo.baslik_satirini_bul(_tablo(["Malzeme Kodu", "Açıklama", "X", "Y"], VERI), ALANLAR, akilli=True)
    assert "kesinleşemedi" in h.value.mesaj and "'X'" in h.value.mesaj and "'Y'" in h.value.mesaj


def test_tek_eksik_alan_iceriginden_taninir():
    alanlar = [Alan("kod", ("Malzeme Kodu",)), Alan("miktar", ("Miktar",)), Alan("ad", ("Açıklama",), zorunlu=False)]
    e = eo.baslik_satirini_bul(_tablo(["Stk No", "Açıklama", "Miktar"], [r[:3] for r in VERI]), alanlar, akilli=True)
    assert e.sutun["kod"] == 0 and e.tahminler == ["'Stk No' sütunu içeriğinden tanındı → Malzeme Kodu. Önizlemeyi kontrol edin."]
    assert eo.tahminleri_al() == e.tahminler and eo.tahminleri_al() == []   # bir kez okunur


def test_iki_alana_esit_benzeyen_baslik_tahmin_edilmez():
    alanlar = [Alan("kod", ("Malzeme Kodu",)), Alan("giris", ("Giriş Miktarı",)), Alan("cikis", ("Çıkış Miktarı",))]
    with pytest.raises(DogrulamaHatasi):
        eo.baslik_satirini_bul(_tablo(["Malzeme Kodu", "Miktarı", "Miktarı 2"], [r[:1] + [1, 2] for r in VERI]), alanlar, akilli=True)
    eo.tahminleri_al()


def test_akilli_kapaliyken_davranis_degismez():
    with pytest.raises(DogrulamaHatasi) as h:
        eo.baslik_satirini_bul(_tablo(["Stk No", "Açıklama", "Miktar"], [r[:3] for r in VERI]), ALANLAR[:2])
    assert h.value.kod == "eksik_sutun" and "kesinleşemedi" not in h.value.mesaj


def test_alakasiz_tablo_yine_reddedilir():
    with pytest.raises(DogrulamaHatasi):
        eo.baslik_satirini_bul(_tablo(["Ad", "Soyad", "Şehir"], [["a", "b", "c"], ["d", "e", "f"]]), ALANLAR, akilli=True)


# ---------------------------------------------------------------- uçtan uca: uyarı önizlemede görünür
def test_onizlemede_tahmin_uyarisi_gorunur(istemci):  # noqa: F811
    sid = istemci.post("/api/v1/senaryolar", json={"sezon_ad": "2026-2027", "tur": "fiyat_calismasi", "ad": "A"}).json()["id"]
    wb = Workbook()
    ws = wb.active
    ws.title = "S.ALMA BF"
    ws.append(["Mlzm.", "Açklm.", "Mlzm. Tp.", "Stk. Brm.", "Pr. Brm.", "Btç. Brm. Fytlr."])
    ws.append(["99.10.001", "Test Hıyar", "0001-Hammadde", "KG", "TL", 18.5])
    ws.append(["99.11.001", "Test Tuz", "0017-Yardımcı Malzeme", "KG", "TL", 4.2])
    b = BytesIO()
    wb.save(b)
    r = istemci.post("/api/v1/aktarim/satin-alma/onizle", files={"dosya": ("liste" + ".xlsx", b.getvalue())}, data={"senaryo": str(sid)})
    assert r.status_code == 200, r.text
    uyarilar = " | ".join(r.json()["ozet"]["uyarilar"])
    assert "'Mlzm.' sütunu adının benzerliğinden tanındı → Malzeme" in uyarilar and "'Btç. Brm. Fytlr.'" in uyarilar
    assert r.json()["ozet"]["okunan"] == 2 and r.json()["ozet"]["sorunlu"] == []


# ---------------------------------------------------------------- 03.12.2026 inceleme bulguları
def test_yil_sutunu_iceriginden_miktar_sanilmaz():
    alanlar = [Alan("kod", ("Ürün Kodu",)), Alan("adet", ("Stok Adedi",)), Alan("maliyet", ("Maliyet",))]
    satirlar = [[f"03.00{i}", 2026, 10.5 + i] for i in range(8)]
    for baslik in ("Yıl", "Dönem", "Sıra No", "X"):   # 'X': adı bir şey söylemese de değerler yıl
        with pytest.raises(DogrulamaHatasi):
            eo.baslik_satirini_bul(_tablo(["Ürün Kodu", baslik, "Maliyet"], satirlar), alanlar, akilli=True)
        eo.tahminleri_al()
    # başlığı ölçü olmayan bir ad taşıyan sütun, değerleri yıl olmasa da miktar sanılmaz
    with pytest.raises(DogrulamaHatasi):
        eo.baslik_satirini_bul(_tablo(["Ürün Kodu", "Sıra No", "Maliyet"], [[f"03.00{i}", i + 1, 10.5] for i in range(8)]), alanlar, akilli=True)
    eo.tahminleri_al()
    # gerçek bir miktar sütunu bugünkü gibi içeriğinden tanınır
    e = eo.baslik_satirini_bul(_tablo(["Ürün Kodu", "X", "Maliyet"], [[f"03.00{i}", 120 + i, 10.5] for i in range(8)]), alanlar, akilli=True)
    assert e.sutun["adet"] == 1 and any("içeriğinden" in t for t in eo.tahminleri_al())


def test_yil_sutunlu_tablo_stokta_kalan_diye_taninmaz():
    from backend.servisler import dosya_tanima as dt
    wb = Workbook(); ws = wb.active
    for r in [["Ürün Kodu", "Yıl", "Maliyet"]] + [[f"03.00{i}", 2026, 10.5 + i] for i in range(8)]:
        ws.append(r)
    b = BytesIO(); wb.save(b)
    s = dt.tani(b.getvalue(), "tablo")
    assert s["yukleme"] is None and s["tur"] != "stokta_kalan", s
