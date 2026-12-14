"""Satış geçmişi dosyası okuyucu: CSV (`;` veya `,`; UTF-8/UTF-8-BOM/cp1254) ve xlsx.

Çıktı satırları `{satir_no, urun_kodu, musteri, tarih, fiyat, para_birimi, adet, hatalar}` biçimindedir;
ayrıştırılamayan hücre `None` olur ve `hatalar` listesine Türkçe mesaj eklenir (satır atlanmaz, sessizce düşmez).
Sayı biçimi: virgül varsa `1.234,56`, yoksa `1234.56` (tek nokta ondalık, birden çok nokta binlik).

İki dosya düzeni tanınır: (1) uygulamanın şablonu (urun_kodu, musteri, tarih, fiyat, para_birimi, adet; eş anlamlılarla),
(2) Canias "Satış Raporu" dökümü olduğu gibi (başlıkta Malzeme + Satış Fiyatı + P. Br. + Başlangıç Tarihi). Canias düzeninde
yalnız eşlenen sütunlar okunur (KVKK veri en azı: Müşteri Adı, adres, posta kodu vb. hiç okunmaz); satırlara `belge_tipi` eklenir.
"""
import csv
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from .hatalar import DogrulamaHatasi

BASLIKLAR = ("urun_kodu", "musteri", "tarih", "fiyat", "para_birimi", "adet")
MAKS_BAYT = 20 * 1024 * 1024   # Canias Satış Raporu bir yıllık dökümü ~3 MB xlsx
MAKS_SATIR = 100000            # Canias raporu 20.000 satırı aşabilir; süre/bellek ölçümü: tests/backend/test_satis_canias_raporu.py
_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g"})


def _baslik_anahtari(b) -> str:
    """Büyük/küçük ve Türkçe harf duyarsız; `Ürün Kodu`, `urun_kodu`, `URUNKODU` aynı anahtar."""
    metin = str(b or "").translate(_TR).lower()
    return "".join(c for c in metin if c.isalnum())


def _tarih(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    metin = str(v or "").strip()
    for bicim in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(metin, bicim).date()
        except ValueError:
            continue
    return None


class BelirsizSayi(ValueError):
    """Binlik/ondalık ayırıcısı belirsiz sayı metni."""


_BINLIK = re.compile(r"^[+-]?\d{1,3}(\.\d{3})+$")   # Türkçe binlik gruplama: 1.234 / 12.345.678
_TL_EKLERI = ("TL", "TRY", "₺")
_ONDALIK_NOKTA_UC = re.compile(r"^[+-]?\d+\.\d{3}$")
_SIFIR_ONDALIK = re.compile(r"^[+-]?0\.\d+$")   # "0.195": binlik olamaz (binlik grup 0 ile başlamaz), ondalıktır


def _sayi(v) -> Decimal | None:
    """Kabul: `1234.56`, `1.234,56`, `1234,56`, `1.234.567` ve xlsx sayı hücreleri.
    Reddedilir (BelirsizSayi): tek noktadan sonra tam 3 hane ve virgül yok (`2.000`); virgül noktadan önce gelen (`1,234.56`).
    Ayrıştırılamayan metin için None döner."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        metin = str(v)
    else:
        metin = str(v or "").strip().replace(" ", "")
        buyuk = metin.upper()
        for ek in _TL_EKLERI:   # '18,50 TL', '₺18,50': TL eki sayıyı bozmaz (başka para birimi eki bilerek ayıklanmaz)
            if buyuk.endswith(ek):
                metin = metin[:-len(ek)]
                break
            if buyuk.startswith(ek):
                metin = metin[len(ek):]
                break
        if "," in metin and "." in metin:
            if metin.index(",") < metin.index("."):
                raise BelirsizSayi(metin)
            tam, _, kesir = metin.partition(",")
            if not _BINLIK.match(tam):   # "1.2.3,5" gibi gruplanmamış noktalar sessizce birleştirilmez
                raise BelirsizSayi(metin)
            metin = tam.replace(".", "") + "." + kesir
        elif "," in metin:
            metin = metin.replace(",", ".")
        elif _ONDALIK_NOKTA_UC.match(metin) and not _SIFIR_ONDALIK.match(metin):
            raise BelirsizSayi(metin)
        elif metin.count(".") > 1:
            if not _BINLIK.match(metin):   # "1.234.56", "1.2.3", "01.02.2025" belirsiz/geçersiz
                raise BelirsizSayi(metin)
            metin = metin.replace(".", "")
    try:
        d = Decimal(metin)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _sayi_alani(ham: dict, alan: str, hatalar: list[str]) -> Decimal | None:
    try:
        d = _sayi(ham.get(alan))
    except BelirsizSayi:
        hatalar.append(f"{alan}: belirsiz sayı biçimi '{str(ham.get(alan)).strip()}' — binlik ayırıcı kullanmayın ya da ondalık için virgül yazın")
        return None
    if d is None:
        hatalar.append(f"{alan} sayı olmalı")
    return d


def _satir(no: int, ham: dict) -> dict:
    hatalar = []
    tarih = _tarih(ham.get("tarih"))
    if tarih is None:
        hatalar.append("tarih geçersiz (YYYY-AA-GG veya GG.AA.YYYY)")
    fiyat, adet = _sayi_alani(ham, "fiyat", hatalar), _sayi_alani(ham, "adet", hatalar)
    return {"satir_no": no, "urun_kodu": str(ham.get("urun_kodu") or "").strip(), "musteri": str(ham.get("musteri") or "").strip(),
            "tarih": tarih, "fiyat": fiyat, "para_birimi": str(ham.get("para_birimi") or "").strip().upper(), "adet": adet, "hatalar": hatalar}


ESANLAMLAR = {
    "urun_kodu": ("Ürün Kodu", "Stok Kodu", "Malzeme Kodu", "Mamul Kodu", "Kod"),
    "musteri": ("Müşteri", "Müşteri Adı", "Cari", "Cari Adı", "Cari Hesap", "Cari Unvan", "Firma"),
    "tarih": ("Tarih", "Fatura Tarihi", "Satış Tarihi", "İşlem Tarihi"),
    "fiyat": ("Fiyat", "Birim Fiyat", "Birim Fiyatı", "Satış Fiyatı", "Net Fiyat"),
    "para_birimi": ("Para Birimi", "Döviz", "Döviz Cinsi", "PB", "Para", "Döviz Kodu"),
    "adet": ("Adet", "Miktar", "Satış Adedi", "Satış Miktarı"),
    "yil": ("Yıl",),
    "liste_fiyati": ("Liste Fiyatı", "Liste Fiyat", "Liste"),
    "birim_maliyet": ("Birim Maliyet", "Birim Maliyeti", "Maliyet"),
    "pazar": ("Pazar", "Yurtiçi/Yurtdışı"),
}
BASLIK_ARAMA_SATIRI = 30


def _satirlara(baslik: list, govde, basliklar: tuple = BASLIKLAR, satir_fn=None, istege_bagli: tuple = (), ust: list | None = None,
               okuyucu: str | None = None) -> list[dict]:
    """Başlık satırı + (satir_no, hücreler) üreteci -> çözümlenmiş satırlar. Tamamen boş satırlar atlanır.
    `basliklar`/`satir_fn`: başka bir tablo biçimi (ör. liste fiyatları) aynı okuyucuyla okunur; `istege_bagli` başlıklar eksik olabilir.
    `okuyucu`: kayıtlı sütun eşlemesi için okuyucu kimliği (verilmezse varsayılan biçimde `satis_gecmisi`).
    Başlıklar esnektir (büyük/küçük, Türkçe harf, boşluk; ESANLAMLAR): ilk satır başlık değilse sonraki satırlarda (ilk 30) aranır."""
    from .excel_ortak import Alan, baslik_satirini_bul
    satir_fn = satir_fn or _satir
    alanlar = [Alan(b, (b,) + ESANLAMLAR.get(b, ()), zorunlu=b not in istege_bagli) for b in basliklar]
    ust = [] if ust is None else ust
    govde = iter(govde)
    adaylar = [(1, list(baslik))] + list(ust)
    while len(adaylar) < BASLIK_ARAMA_SATIRI:   # başlık ilk satırda değilse sonraki satırlara da bakılır
        sonraki = next(govde, None)
        if sonraki is None:
            break
        adaylar.append((sonraki[0], list(sonraki[1])))
    try:
        e = baslik_satirini_bul((h for _, h in adaylar), alanlar, ilk_n=BASLIK_ARAMA_SATIRI, ne="dosya", akilli=True,
                                okuyucu=okuyucu or ("satis_gecmisi" if basliklar is BASLIKLAR else None))
    except DogrulamaHatasi as h:   # eski istemciler `eksik_basliklar` / `beklenen` alanlarını okur
        h.alanlar = {**h.alanlar, "eksik_basliklar": h.alanlar.get("eksik_sutunlar", []), "beklenen": list(basliklar)}
        raise
    sutun = {i: a for a, i in e.sutun.items()}
    baslik_hucreleri = adaylar[e.satir - 1][1]
    baslik_anahtarlari = {i: _baslik_anahtari(baslik_hucreleri[i]) for i in sutun}
    from .excel_ortak import okunmayan_bildir
    okunmayan_bildir(baslik_hucreleri, sutun.keys())
    kalan = adaylar[e.satir:]   # başlıktan sonraki, önceden okunmuş satırlar
    from itertools import chain
    govde = chain(kalan, govde)
    sonuc = []
    for no, hucreler in govde:
        if no - 1 > MAKS_SATIR:   # no = dosyadaki satır (başlık 1); bellek şişmesin diye daha fazla ayrıştırılmaz
            raise DogrulamaHatasi(f"En fazla {MAKS_SATIR} satır yüklenebilir.", {"en_fazla_satir": MAKS_SATIR})
        ham = {ad: (hucreler[i] if i < len(hucreler) else None) for i, ad in sutun.items()}
        if all(v is None or str(v).strip() == "" for v in ham.values()):
            continue
        if all(i < len(hucreler) and _baslik_anahtari(hucreler[i]) == k for i, k in baslik_anahtarlari.items()):
            continue   # çok sayfalı dökümde araya giren başlık satırı
        sonuc.append(satir_fn(no, ham))
    if not sonuc:
        raise DogrulamaHatasi("Dosyada veri satırı yok; mevcut veri değiştirilmedi.", kod="bos_dosya")
    return sonuc


# ---------------------------------------------------------------- Canias "Satış Raporu" (IASSALHEADLIST) olduğu gibi
CANIAS_IMZA = ("Malzeme", "Satış Fiyatı", "P. Br.", "Başlangıç Tarihi")   # bu dört başlık birlikte varsa Canias düzeni
# alan -> Canias başlığı. Yalnız bunlar okunur; diğer 40+ sütun (Müşteri Adı, Posta Kodu, Fatura Alıcı Adı ...) hiç okunmaz.
CANIAS_SUTUNLARI = {"urun_kodu": "Malzeme", "musteri": "Müşteri", "tarih": "Başlangıç Tarihi", "fiyat": "Satış Fiyatı",
                    "fiyat_faktoru": "Fiyat Faktörü", "para_birimi": "P. Br.", "adet": "Miktar", "belge_tipi": "Satış Belge Tipi"}
CANIAS_ISTEGE_BAGLI = ("fiyat_faktoru", "belge_tipi")
_EXCEL_SIFIR = date(1899, 12, 30)   # Excel seri gün sayısı tabanı (1900 artık yıl hatası dahil; 61 ve sonrası doğru)


def canias_mi(baslik) -> bool:
    anahtarlar = {_baslik_anahtari(h) for h in baslik or ()}
    return all(_baslik_anahtari(b) in anahtarlar for b in CANIAS_IMZA)


def _canias_sutunlari(baslik) -> dict[str, int]:
    """alan -> sütun sırası; aynı adlı başlık birden çok kez varsa (ör. iki 'Genel Toplam') İLKİ alınır."""
    anahtarlar = [_baslik_anahtari(h) for h in baslik]
    sutun, eksik = {}, []
    for alan, ad in CANIAS_SUTUNLARI.items():
        k = _baslik_anahtari(ad)
        i = next((j for j, a in enumerate(anahtarlar) if a == k), None)
        if i is None:
            if alan not in CANIAS_ISTEGE_BAGLI:
                eksik.append(ad)
        else:
            sutun[alan] = i
    if eksik:
        raise DogrulamaHatasi(f"Canias Satış Raporu düzeninde şu sütunlar bulunamadı: {', '.join(eksik)}.",
                              {"eksik_sutunlar": eksik, "eksik_basliklar": eksik, "beklenen": list(CANIAS_SUTUNLARI.values())}, kod="eksik_sutun")
    return sutun


def _canias_tarih(v) -> date | None:
    """Excel seri gün sayısı (46317 = 22.10.2026), tarih hücresi ya da metin (GG.AA.YYYY / YYYY-AA-GG)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if v != int(v) or not 61 <= v <= 2958465:
            return None
        return _EXCEL_SIFIR + timedelta(days=int(v))
    metin = str(v or "").strip()
    if re.fullmatch(r"\d{5}", metin):   # CSV'ye düşmüş seri sayı
        return _canias_tarih(int(metin))
    return _tarih(v)


def _canias_satir(no: int, ham: dict) -> dict:
    """fiyat = Satış Fiyatı ÷ Fiyat Faktörü (boş/0 ise 1); Decimal, yuvarlama yok."""
    hatalar = []
    tarih = _canias_tarih(ham.get("tarih"))
    if tarih is None:
        hatalar.append("Başlangıç Tarihi geçersiz (Excel tarihi, GG.AA.YYYY veya YYYY-AA-GG)")
    fiyat, adet = _sayi_alani(ham, "fiyat", hatalar), _sayi_alani(ham, "adet", hatalar)
    try:
        faktor = _sayi(ham.get("fiyat_faktoru"))
    except BelirsizSayi:
        faktor = None
        hatalar.append(f"Fiyat Faktörü belirsiz sayı '{str(ham.get('fiyat_faktoru')).strip()}'")
    if faktor is None or faktor == 0:
        faktor = Decimal(1)
    elif faktor < 0:
        hatalar.append("Fiyat Faktörü eksi olamaz")
        faktor = Decimal(1)
    if fiyat is not None:
        fiyat = fiyat / faktor
    iade = adet is not None and adet < 0   # eksi miktar: iade olabilir; satış geçmişinde atlanır (hata değil, yüklemeyi durdurmaz)
    belge = str(ham.get("belge_tipi") or "").strip().upper() or None
    return {"satir_no": no, "urun_kodu": str(ham.get("urun_kodu") or "").strip(), "musteri": str(ham.get("musteri") or "").strip(),
            "tarih": tarih, "fiyat": fiyat, "para_birimi": str(ham.get("para_birimi") or "").strip().upper(), "adet": adet,
            "belge_tipi": belge[:8] if belge else None, "kaynak": "canias", "iade": iade, "hatalar": hatalar}


def _canias_satirlara(baslik: list, govde) -> list[dict]:
    sutun = _canias_sutunlari(baslik)
    sonuc = []
    for no, hucreler in govde:
        if no - 1 > MAKS_SATIR:
            raise DogrulamaHatasi(f"En fazla {MAKS_SATIR} satır yüklenebilir.", {"en_fazla_satir": MAKS_SATIR})
        ham = {ad: (hucreler[i] if i < len(hucreler) else None) for ad, i in sutun.items()}
        if all(v is None or str(v).strip() == "" for v in ham.values()):
            continue
        if all(i < len(hucreler) and _baslik_anahtari(hucreler[i]) == _baslik_anahtari(baslik[i]) for i in sutun.values()):
            continue   # çok sayfalı dökümde araya giren başlık satırı
        sonuc.append(_canias_satir(no, ham))
    if not sonuc:
        raise DogrulamaHatasi("Dosyada veri satırı yok; mevcut veri değiştirilmedi.", kod="bos_dosya")
    return sonuc


def _tabloya(baslik: list, govde, **bicim) -> list[dict]:
    """Varsayılan (satış geçmişi) biçimde Canias Satış Raporu başlığı tanınırsa Canias eşlemesi, değilse şablon okuyucusu."""
    if not bicim and canias_mi(baslik):
        return _canias_satirlara(baslik, govde)
    return _satirlara(baslik, govde, **bicim)


def _csv_oku(icerik: bytes, **bicim) -> list[dict]:
    try:
        metin = icerik.decode("utf-8-sig")
    except UnicodeDecodeError:
        metin = icerik.decode("cp1254", errors="replace")
    if not metin.strip():
        raise DogrulamaHatasi("Dosya boş.")
    ilk = metin.splitlines()[0]
    ayirac = ";" if ilk.count(";") >= ilk.count(",") and ";" in ilk else ","
    okuyucu = csv.reader(io.StringIO(metin), delimiter=ayirac)
    baslik = next(okuyucu)
    return _tabloya(baslik, ((i, r) for i, r in enumerate(okuyucu, start=2)), **bicim)


def _xlsx_oku(icerik: bytes, sablon: str = "satis_gecmisi", **bicim) -> list[dict]:
    try:
        wb = load_workbook(io.BytesIO(icerik), read_only=True, data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError):
        raise DogrulamaHatasi("Dosya geçerli bir .xlsx değil.")
    try:
        from .excel_ortak import sablon_denetle
        from .yukleme_guvenligi import veri_sayfalari
        sablon_denetle(wb, sablon)
        veri = veri_sayfalari(wb)
        satirlar = (veri[0] if veri else wb.worksheets[0]).iter_rows(values_only=True)
        baslik = next(satirlar, None)
        if baslik is None:
            raise DogrulamaHatasi("Dosya boş.")
        return _tabloya(list(baslik), ((i, r) for i, r in enumerate(satirlar, start=2)), **bicim)
    finally:
        wb.close()


def oku(icerik: bytes, dosya_adi: str = "", **bicim) -> list[dict]:
    """`bicim`: `_satirlara` seçenekleri (basliklar, satir_fn, istege_bagli); verilmezse satış geçmişi biçimi."""
    if len(icerik) > MAKS_BAYT:
        raise DogrulamaHatasi(f"Dosya {MAKS_BAYT // (1024 * 1024)} MB'den büyük.")
    ad = (dosya_adi or "").lower()
    sablon = bicim.pop("sablon", "satis_gecmisi")   # şablon kimliği (yanlış ekrana yüklenen şablonu tanımak için)
    if ad.endswith(".csv") or (not ad.endswith(".xlsx") and not icerik.startswith(b"PK")):
        return _csv_oku(icerik, **bicim)
    return _xlsx_oku(icerik, sablon=sablon, **bicim)
