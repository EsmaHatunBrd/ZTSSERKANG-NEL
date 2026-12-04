"""Ürün ağacı yüklemesi: gerçek hayatta karşılaşılabilecek farklı Excel düzenleri (kodla üretilir, şirket verisi içermez).

Her çeşit SMM › Reçeteler önizleme ucundan geçer. Beklenen: dosya biçim farkı yüzünden reddedilmez; reddedilecekse (boş, bozuk,
başka dosya) anlaşılır 422 döner ve veri değişmez."""
from io import BytesIO
import pytest
from openpyxl import Workbook
from tests.backend.test_api import istemci  # noqa: F401  (fixture)

A = "/api/v1"
F_BASLIK = ["Ü.Ağacı Sev", "Ürün  Ağacı Tipi", "Malzeme", "Açıklama", "Alternatif Numarası", "Miktar", "Miktar Br.", "Seçenek Açıklaması", "Statu"]
# 03-1 (mamul) -> 02-1 (yarı mamul) -> 16-1 (turşu, 0,2 kg) -> HM-1
F_SATIRLAR = [
    ["03-1", "0 - 10.000.000", "03-1", "Biber 370 etiketli", "00", 1, "AD", None, 1],
    ["0", "20-1", "02-1", "Biber 370", "00", 1, "AD", None, 1],
    ["0*", "50-2", "ETK-1", "Etiket", "00", 1, "AD", None, 1],
    ["02-1", "0 - 10.000.000", "02-1", "Biber 370", "00", 1, "AD", None, 1],
    ["1", "10-1", "16-1", "Biber turşu", "00", 0.2, "KG", None, 1],
    ["1*", "20-2", "AMB-1", "Kavanoz", "00", 1, "AD", None, 1],
    ["16-1", "0 - 10.000.000", "16-1", "Biber turşu", "00", 0.2, "KG", None, 1],
    ["2*", "10-8", "HM-1", "Taze biber", "00", 0.19, "KG", None, 1],
]
T_BASLIK = ["Alternatif Numarası", "Malzeme Kodu", "Malzeme Açıklaması", "Satır No", "Ürün Ağacı Kalem Tipi", "Tüketim Malzeme Kodu",
            "Tüketim Malzeme Adı", "Tüketim Miktarı", "Tüketim Birimi", "Fire Oranı", "Fireli Miktar"]
T_SATIRLAR = [
    [None, "03-1", "Biber 370 etiketli", 0, 0, None, None, 0, None, 0, 0],
    ["00", "03-1", "Biber 370 etiketli", 1, 2, "02-1", "Biber 370", 1, "AD", 0, 1],
    ["00", "03-1", "Biber 370 etiketli", 2, 2, "ETK-1", "Etiket", 1, "AD", 0, 1],
    [None, "02-1", "Biber 370", 0, 0, None, None, 0, None, 0, 0],
    ["00", "02-1", "Biber 370", 1, 2, "16-1", "Biber turşu", 0.2, "KG", 4.17, 0.20834],
    ["00", "02-1", "Biber 370", 2, 2, "AMB-1", "Kavanoz", 1, "AD", 0, 1],
]


def kitap(sayfalar: list[tuple[str, list[list]]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for ad, satirlar in sayfalar:
        ws = wb.create_sheet(ad)
        for r in satirlar:
            ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def sutun_sirasi(baslik: list, satirlar: list[list], sira: list[int]) -> tuple[list, list[list]]:
    return [baslik[i] for i in sira], [[r[i] for i in sira] for r in satirlar]


def _f(baslik=None, satirlar=None, sayfa="FINALLIST", ust: list[list] | None = None, alt: list[list] | None = None) -> bytes:
    return kitap([(sayfa, (ust or []) + [baslik or F_BASLIK] + (satirlar or F_SATIRLAR) + (alt or []))])


def _f_metin_sayi() -> bytes:
    return _f(satirlar=[r[:5] + [str(r[5]).replace(".", ",")] + r[6:] for r in F_SATIRLAR])


def _f_sayisal_seviye() -> bytes:
    """Excel yıldızsız seviyeyi sayı hücresi olarak saklarsa: '0' -> 0, '1' -> 1."""
    return _f(satirlar=[[int(r[0]) if r[0] in ("0", "1", "2") else r[0]] + r[1:] for r in F_SATIRLAR])


def _f_ters_sutun() -> bytes:
    b, s = sutun_sirasi(F_BASLIK, F_SATIRLAR, [8, 7, 6, 5, 4, 3, 2, 1, 0])
    return _f(baslik=b, satirlar=s)


def _f_ek_sutun() -> bytes:
    return _f(baslik=["Sıra"] + F_BASLIK + ["Not"], satirlar=[[i] + r + ["x"] for i, r in enumerate(F_SATIRLAR, 1)])


def _f_baslik_yazimi() -> bytes:
    return _f(baslik=["ü.ağacı sev", "ÜRÜN AĞACI TİPİ", " Malzeme ", "AÇIKLAMA", "alternatif numarası", "MİKTAR", "Miktar Br", "Seçenek", "Statü"])


def _f_bos_satirli() -> bytes:
    s = []
    for r in F_SATIRLAR:
        s += [r, [None] * 9]
    return _f(satirlar=s)


def _f_birimsiz() -> bytes:
    b, s = sutun_sirasi(F_BASLIK, F_SATIRLAR, [0, 1, 2, 3, 4, 5, 8])
    return _f(baslik=b, satirlar=s)


def _f_cok_urunlu() -> bytes:
    """İkinci mamul aynı yarı mamulü kullanır: 02-1 ve 16-1 blokları dosyada ikinci kez açılır."""
    ikinci = [["03-2", "0 - 10.000.000", "03-2", "Biber 370 koli", "00", 1, "AD", None, 1],
              ["0", "20-1", "02-1", "Biber 370", "00", 1, "AD", None, 1],
              ["0*", "60-2", "KOLI-1", "Koli", "00", 0.0833, "AD", None, 1]] + F_SATIRLAR[3:]
    return _f(satirlar=F_SATIRLAR + ikinci)


def _f_sayisal_alternatif() -> bytes:
    return _f(satirlar=[r[:4] + [0] + r[5:] for r in F_SATIRLAR])


FINALLIST_CESITLERI = {
    "oldugu_gibi": _f,
    "baslik_dorduncu_satirda": lambda: _f(ust=[["Ürün Ağacı Raporu"], ["Firma: Deneme"], [None]]),
    "sutunlar_ters_sirada": _f_ters_sutun,
    "fazladan_sutunlar": _f_ek_sutun,
    "baslik_yazimi_farkli": _f_baslik_yazimi,
    "sayfa_adi_farkli": lambda: _f(sayfa="Sayfa1"),
    "ikinci_sayfada": lambda: kitap([("Kapak", [["Ürün ağacı raporu"], ["Tarih", "01.12.2026"]]), ("Liste", [F_BASLIK] + F_SATIRLAR)]),
    "sayilar_virgullu_metin": _f_metin_sayi,
    "seviye_sayi_hucresi": _f_sayisal_seviye,
    "alternatif_sayi_hucresi": _f_sayisal_alternatif,
    "aralarda_bos_satir": _f_bos_satirli,
    "sonda_toplam_satiri": lambda: _f(alt=[[None] * 9, ["Toplam", None, None, None, None, 5, None, None, None]]),
    "birim_sutunu_yok": _f_birimsiz,
}


@pytest.mark.parametrize("ad", list(FINALLIST_CESITLERI))
def test_finallist_cesidi_okunur(istemci, ad):  # noqa: F811
    r = istemci.post(f"{A}/smm/receteler/onizle", files={"dosya": (f"{ad}.xlsx", FINALLIST_CESITLERI[ad]())})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["bicim"] == "finallist" and o["kapsam"] == "kismi"
    assert (o["urun_sayisi"], o["satir_sayisi"], o["atlanan"], o["sorunlu"]) == (3, 5, 0, []), o
    r = istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": (f"{ad}.xlsx", FINALLIST_CESITLERI[ad]())})
    assert r.status_code == 200, r.text
    d = istemci.get(f"{A}/smm/receteler/16-1").json()
    assert float(d["alternatifler"][0]["satirlar"][0]["miktar"]) == pytest.approx(0.95)


def test_finallist_cok_urunlu_dosya(istemci):  # noqa: F811
    r = istemci.post(f"{A}/smm/receteler/onizle", files={"dosya": ("cok.xlsx", _f_cok_urunlu())})
    assert r.status_code == 200, r.text
    o = r.json()
    assert (o["urun_sayisi"], o["satir_sayisi"], o["sorunlu"]) == (4, 7, []), o   # 03-1, 03-2, 02-1, 16-1; tekrar eden bloklar bir kez


# ---------------------------------------------------------------- TBLRESULT (düz döküm) çeşitleri
def _t(baslik=None, satirlar=None, sayfa="TBLRESULT", ust: list[list] | None = None) -> bytes:
    return kitap([(sayfa, (ust or []) + [baslik or T_BASLIK] + (satirlar or T_SATIRLAR))])


def _t_ters_sutun() -> bytes:
    b, s = sutun_sirasi(T_BASLIK, T_SATIRLAR, list(range(10, -1, -1)))
    return _t(baslik=b, satirlar=s)


def _t_es_anlamli() -> bytes:
    b = ["Alternatif No", "Mamul Kodu", "Mamul Adı", "Sıra No", "Kalem Tipi", "Bileşen Kodu", "Bileşen Adı", "Bileşen Miktarı", "Bileşen Birimi",
         "Fire %", "Fireli Miktar"]
    return _t(baslik=b)


def _t_metin_sayi() -> bytes:
    return _t(satirlar=[r[:7] + [str(r[7]).replace(".", ",")] + [r[8]] + [f"%{str(r[9]).replace('.', ',')}"] + [r[10]] for r in T_SATIRLAR])


TBLRESULT_CESITLERI = {
    "oldugu_gibi": _t,
    "baslik_ucuncu_satirda": lambda: _t(ust=[["Reçete dökümü"], [None]]),
    "sutunlar_ters_sirada": _t_ters_sutun,
    "es_anlamli_basliklar": _t_es_anlamli,
    "sayfa_adi_farkli": lambda: _t(sayfa="Sheet1"),
    "sayilar_virgullu_metin_ve_yuzde": _t_metin_sayi,
}


@pytest.mark.parametrize("ad", list(TBLRESULT_CESITLERI))
def test_tblresult_cesidi_okunur(istemci, ad):  # noqa: F811
    r = istemci.post(f"{A}/smm/receteler/onizle", files={"dosya": (f"{ad}.xlsx", TBLRESULT_CESITLERI[ad]())})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["bicim"] == "tblresult" and o["kapsam"] == "tam"
    assert (o["urun_sayisi"], o["satir_sayisi"], o["atlanan"], o["sorunlu"]) == (2, 4, 0, []), o
    satir = next(x for x in o["ornek"] if x["malzeme_kod"] == "16-1")
    assert float(satir["fire_orani"]) == pytest.approx(0.0417)


# ---------------------------------------------------------------- reddedilmesi gerekenler: anlaşılır hata, veri değişmez
RED_CESITLERI = {
    "yalniz_baslik_finallist": lambda: _f(satirlar=[["x", None, None, None, None, None, None, None, None]][:0] or [[None] * 9]),
    "yalniz_baslik_tblresult": lambda: _t(satirlar=[[None] * 11]),
    "alakasiz_tablo": lambda: kitap([("Sayfa1", [["Ad", "Soyad", "Tutar"], ["a", "b", 1]])]),
    "bos_kitap": lambda: kitap([("Sayfa1", [])]),
    "xlsx_degil": lambda: b"bu bir excel dosyasi degil",
}


@pytest.mark.parametrize("ad", list(RED_CESITLERI))
def test_reddedilen_dosya_veriyi_degistirmez(istemci, ad):  # noqa: F811
    assert istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("iyi.xlsx", _t())}).status_code == 200
    r = istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": (f"{ad}.xlsx", RED_CESITLERI[ad]())})
    assert r.status_code == 422, r.text
    assert len(r.json()["mesaj"]) > 20   # açıklamalı mesaj
    assert {x["ana_kod"] for x in istemci.get(f"{A}/smm/receteler").json()["kayitlar"]} == {"02-1", "03-1"}


def test_finallist_bozuk_satir_atlanir_kalani_yuklenir(istemci):  # noqa: F811
    s = [list(r) for r in F_SATIRLAR]
    s[2][5] = "yok"   # ETK-1 miktarı sayı değil
    # okunamayan satır açık onay olmadan yazılmaz (risksiz yükleme, kural 2); onayla kalan satırlar yüklenir
    r = istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("bozuk.xlsx", _f(satirlar=s))})
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi", r.text
    r = istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("bozuk.xlsx", _f(satirlar=s))}, data={"sorunlu_onay": "true"})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["atlanan"] == 1 and o["sorunlu"][0]["kod"] == "03-1 / ETK-1" and o["satir_sayisi"] == 4


# ---------------------------------------------------------------- sınır durumları: sessiz kayıp olmaz
def _oku(icerik: bytes):
    from backend.servisler import smm_recete_servisi as sr
    return sr.dosya_oku_bicimli(icerik)


def test_sifirla_baslayan_noktali_metin_ondaliktir():
    satirlar, ozet, _ = _oku(_f(satirlar=[r[:5] + [("0.195" if r[5] == 0.2 else str(r[5]))] + r[6:] for r in F_SATIRLAR]))
    assert len(satirlar) == 5 and ozet.sorunlu == []


def test_binlik_gibi_gorunen_metin_hala_belirsizdir():
    satirlar, ozet, _ = _oku(_f(satirlar=[r[:5] + [("2.000" if r[0] == "0*" else r[5])] + r[6:] for r in F_SATIRLAR]))
    assert len(satirlar) == 4 and len(ozet.sorunlu) == 1 and "belirsiz" in ozet.sorunlu[0]["neden"]


def test_seviye_boslukla_yazilmissa_okunur():
    satirlar, ozet, _ = _oku(_f(satirlar=[[r[0].replace("*", " *")] + r[1:] for r in F_SATIRLAR]))
    assert len(satirlar) == 5 and ozet.sorunlu == []


def test_taninmayan_seviye_sorunlu_listelenir():
    s = [list(r) for r in F_SATIRLAR]
    s[2][0] = "A-B"
    satirlar, ozet, _ = _oku(_f(satirlar=s))
    assert len(satirlar) == 4 and ozet.atlanan == 1 and "Seviye tanınmadı" in ozet.sorunlu[0]["neden"]


def test_eksi_miktar_sorunlu_listelenir():
    satirlar, ozet, _ = _oku(_f(satirlar=[r[:5] + [-r[5] if r[0] == "2*" else r[5]] + r[6:] for r in F_SATIRLAR]))
    assert len(satirlar) == 4 and "eksi" in ozet.sorunlu[0]["neden"]


def test_urun_satirindan_once_gelen_satirlar_bildirilir():
    satirlar, ozet, _ = _oku(_f(satirlar=[F_SATIRLAR[1], F_SATIRLAR[2]] + F_SATIRLAR))
    assert len(satirlar) == 5 and ozet.atlanan == 2 and len(ozet.sorunlu) == 1 and "üst kalem" in ozet.sorunlu[0]["neden"]


def test_araya_giren_baslik_satiri_atlanir():
    satirlar, ozet, _ = _oku(_f(satirlar=F_SATIRLAR[:3] + [F_BASLIK] + F_SATIRLAR[3:]))
    assert len(satirlar) == 5 and ozet.sorunlu == []


def test_tip_sutunu_yoksa_da_okunur():
    icerik = kitap([("FINALLIST", [[b for i, b in enumerate(F_BASLIK) if i != 1]] + [[c for i, c in enumerate(r) if i != 1] for r in F_SATIRLAR])])
    satirlar, ozet, bicim = _oku(icerik)
    assert bicim == "finallist" and len(satirlar) == 5 and satirlar[0]["satir_no"] == 0 and satirlar[0]["kalem_tipi"] is None


def test_taninmayan_dosyada_mesaj_iki_duzeni_de_soyler(istemci):  # noqa: F811
    r = istemci.post(f"{A}/smm/receteler/onizle", files={"dosya": ("x.xlsx", kitap([("Sayfa1", [["Ad", "Soyad", "Tutar"], ["a", "b", 1]])]))})
    assert r.status_code == 422
    assert "Tüketim Malzeme Kodu" in r.json()["mesaj"] and "Ü.Ağacı Sev" in r.json()["mesaj"]


# ---------------------------------------------------------------- ortak sayı çevirici ve satış / liste okuyucusu
def test_tl_ekli_metin_fiyat_okunur():
    from decimal import Decimal
    from backend.servisler.satis_okuyucu import _sayi
    assert _sayi("18,50 TL") == Decimal("18.50") and _sayi("₺1.234,56") == Decimal("1234.56") and _sayi("12 try") == Decimal("12")
    assert _sayi("18,50 USD") is None   # başka para birimi eki ayıklanmaz: para birimi sütunuyla çelişebilir


def test_satis_dosyasinda_araya_giren_baslik_satiri_atlanir():
    from backend.servisler import satis_okuyucu
    baslik = ["urun_kodu", "musteri", "tarih", "fiyat", "para_birimi", "adet"]
    satirlar = [baslik, ["U-1", "M-1", "01.10.2025", "18,50 TL", "TL", 10], baslik, ["U-2", "M-1", "02.10.2025", 20, "TL", 5]]
    okunan = satis_okuyucu.oku(kitap([("Sayfa1", satirlar)]), "satis" + ".xlsx")
    assert [(x["urun_kodu"], str(x["fiyat"])) for x in okunan] == [("U-1", "18.50"), ("U-2", "20")]
