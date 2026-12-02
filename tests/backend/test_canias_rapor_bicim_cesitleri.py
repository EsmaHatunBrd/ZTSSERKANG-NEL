"""SMM › Veri Girişi: Canias raporlarının (Alımlar Detay / Özet, Satış, Stok Detay / Özet) farklı Excel düzenleri.

Her rapor önce olduğu gibi önizlenir (taban); sonra aynı içerik farklı bir düzenle (başlık aşağıda, sütunlar karışık, fazladan sütun,
başka sayfa adı, metin sayılar, metin tarihler ...) yeniden önizlenir. Beklenen: sonuç tabanla aynıdır. Dosyalar kodla üretilir."""
from datetime import datetime, timedelta
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_canias_raporlari import EKIM, alim_detay, alim_ozet, satis_raporu, stok_detay, stok_ozet
from tests.backend.test_smm_veri import _ekim

A = "/api/v1"

RAPORLAR = {
    "alim_detay": ("alim", lambda: alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, 5.5, 10), ("A1", EKIM, "AMB-1", 3, "AD", 1.5, 4.5, None, None),
                                               ("D1", EKIM, "ETK-1", 2, "AD", 2.25, 4.5, None, None)])),
    "alim_ozet": ("alim", lambda: alim_ozet([("HM-1", 100, "KG", 0.8333, "USD", 39.93, 0.41), ("AMB-1", 3, "AD", 1.115, "TL", 1.115, 0)])),
    "satis": ("satis", lambda: satis_raporu([("TA", EKIM, "HM-1", 5), ("TA", EKIM, "AMB-1", 2.5)])),
    "stok_detay": ("sayim", lambda: stok_detay([("002", "HM-1", "P1", 20), ("003", "HM-1", "P2", 15.5), ("002", "AMB-1", "P1", 10)])),
    "stok_ozet": ("sayim", lambda: stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", 12.5)])),
}


def _satirlar(icerik: bytes) -> tuple[str, list[list]]:
    wb = load_workbook(BytesIO(icerik))
    ws = wb.worksheets[0]
    return ws.title, [list(r) for r in ws.iter_rows(values_only=True)]


def _kitap(sayfalar: list[tuple[str, list[list]]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for ad, satirlar in sayfalar:
        ws = wb.create_sheet(ad)
        for r in satirlar:
            ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _baslik_no(satirlar: list[list]) -> int:
    """Başlık satırının sırası: 'Malzeme' hücresi olan ilk satır (stok özetinde üstte tek hücrelik 'Toplam Stok' satırı vardır)."""
    return next(i for i, r in enumerate(satirlar) if "Malzeme" in r)


def _genislet(satirlar: list[list]) -> list[list]:
    n = max(len(r) for r in satirlar)
    return [r + [None] * (n - len(r)) for r in satirlar]


def _veri_donustur(satirlar: list[list], f) -> list[list]:
    """Başlıktan sonraki satırlarda her hücreye f(başlık, değer) uygular."""
    b = _baslik_no(satirlar)
    bas = satirlar[b]
    return satirlar[:b + 1] + [[f(bas[j] if j < len(bas) else None, v) for j, v in enumerate(r)] for r in satirlar[b + 1:]]


def ust_satir(n):
    return lambda ad, s: _kitap([(ad, [["Rapor"]] * n + s)])


def sutun_ters(ad, s):
    s = _genislet(s)
    b = _baslik_no(s)
    return _kitap([(ad, s[:b] + [r[::-1] for r in s[b:]])])


def ek_sutun(ad, s):
    b = _baslik_no(s)
    return _kitap([(ad, s[:b] + [["Sıra No"] + s[b] + ["Açıklama 2"]] + [[i] + r + ["x"] for i, r in enumerate(_genislet(s)[b + 1:], 1)])])


def sayfa_adi(ad, s):
    return _kitap([("Sheet1", s)])


def ikinci_sayfa(ad, s):
    return _kitap([("Kapak", [["Canias raporu"], ["Hazırlayan", "muhasebe"]]), ("Veri", s)])


def metin_sayi(ad, s):
    def f(baslik, v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or "Tarih" in str(baslik or "") or "Kalem" in str(baslik or ""):
            return v
        return str(v).replace(".", ",")
    return _kitap([(ad, _veri_donustur(s, f))])


def tarih_metin(ad, s):
    def f(baslik, v):
        if "Tarih" in str(baslik or "") and isinstance(v, int):
            return (datetime(1899, 12, 30) + timedelta(days=v)).strftime("%d.%m.%Y")
        return v
    return _kitap([(ad, _veri_donustur(s, f))])


def tarih_hucresi(ad, s):
    def f(baslik, v):
        if "Tarih" in str(baslik or "") and isinstance(v, int):
            return datetime(1899, 12, 30) + timedelta(days=v)
        return v
    return _kitap([(ad, _veri_donustur(s, f))])


def bos_satir(ad, s):
    b = _baslik_no(s)
    out = s[:b + 1]
    for r in s[b + 1:]:
        out += [r, [None] * len(r)]
    return _kitap([(ad, out)])


def kod_bosluk(ad, s):
    return _kitap([(ad, _veri_donustur(s, lambda baslik, v: f" {v}  " if baslik == "Malzeme" else v))])


def baslik_buyuk(ad, s):
    b = _baslik_no(s)
    return _kitap([(ad, s[:b] + [[str(h).upper() if h else h for h in s[b]]] + s[b + 1:])])


DUZENLER = {
    "baslik_3_satir_asagida": ust_satir(3),
    "baslik_10_satir_asagida": ust_satir(10),
    "sutunlar_ters": sutun_ters,
    "fazladan_sutun": ek_sutun,
    "sayfa_adi_farkli": sayfa_adi,
    "ikinci_sayfada": ikinci_sayfa,
    "sayilar_virgullu_metin": metin_sayi,
    "tarih_metin": tarih_metin,
    "tarih_hucresi": tarih_hucresi,
    "aralarda_bos_satir": bos_satir,
    "kodlarda_bosluk": kod_bosluk,
    "basliklar_buyuk_harf": baslik_buyuk,
}
# Alımlar Özet'te TL fiyat sütunu konumla bulunur ('P. Br.' sütunundan SONRAKİ aynı adlı sütun): sütunları ters çevirmek anlamı değiştirir.
GECERSIZ = {("alim_ozet", "sutunlar_ters")}
KIYAS = ("bicim", "okunan", "dosyadaki", "yeni", "degisen", "atlanan")


def _onizle(c, did, kaynak, icerik):
    return c.post(f"{A}/smm/donemler/{did}/veri/{kaynak}/onizle", files={"dosya": ("rapor.xlsx", icerik)})


@pytest.mark.parametrize("rapor", list(RAPORLAR))
@pytest.mark.parametrize("duzen", list(DUZENLER))
def test_canias_raporu_farkli_duzende_ayni_sonucu_verir(istemci, rapor, duzen):  # noqa: F811
    if (rapor, duzen) in GECERSIZ:
        pytest.skip("bu düzen raporun anlamını değiştirir")
    did = _ekim(istemci)
    kaynak, uret = RAPORLAR[rapor]
    taban = _onizle(istemci, did, kaynak, uret())
    assert taban.status_code == 200, taban.text
    t = taban.json()
    assert t["bicim"] == rapor and t["sorunlu"] == [], t
    ad, satirlar = _satirlar(uret())
    r = _onizle(istemci, did, kaynak, DUZENLER[duzen](ad, satirlar))
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["sorunlu"] == [], o["sorunlu"]
    assert {k: o.get(k) for k in KIYAS} == {k: t.get(k) for k in KIYAS}
