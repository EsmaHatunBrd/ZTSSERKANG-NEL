"""Canias raporlarını OLDUĞU GİBİ okuyan yardımcılar (Fiyat Çalışması yüklemeleri).

- "Alımlar Detay" (sayfa TBLDTLRESULT): Malzeme Fiyatları › Fiyat listesi yükle. Malzeme başına SON alış fiyatı.
- "Stok Raporu Detay" (sayfa IASINVITEMLIST): Veri Aktar › Stokta kalan. Ürün başına depolar toplamı ve 'Rapor PB.' ortalaması.
- "Stok Raporu Özet" (sayfa Pivot): birim maliyet içermez; stokta kalan için açık bir hatayla reddedilir.

Biçim başlıklarla tanınır (ilk 30 satır). Yalnız gereken sütunlar okunur: Tedarikçi Num. / Tedarikçi Adı gibi sütunlar HİÇ okunmaz,
saklanmaz (KVKK, veri en azı). Para tutarları Decimal; hesaplanan ortalamalar 6 ondalığa (ROUND_HALF_UP) yuvarlanır.

Doğrulanmamış muhasebe kuralları (önizlemede "doğrulanmalı" notuyla gösterilir):
- Son alış mı, ortalama mı? Son alış (belge tarihine göre) alınır.
- Masraflar (Toplam Masraf / Diğer Masraflar) fiyata eklenmez.
- A1 dışındaki fatura tipleri (MT1, D1 ...) süzülmez.
- Stokta 'Rapor PB.' birim maliyet sayılır; adet tüm depoların toplamıdır (depo süzmesi yok).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from . import mutabakat as mb
from .excel_ortak import baslik_anahtari, sayi_cevir
from .hatalar import DogrulamaHatasi

BASLIK_ARAMA_SATIRI = 30
ORTALAMA_HASSASIYETI = Decimal("0.000001")
_EXCEL_SIFIR = date(1899, 12, 30)   # Excel seri gün tabanı (46175 = 02.06.2026)
_PARA_ES = {"TRY": "TL", "YTL": "TL", "TRL": "TL", "₺": "TL"}

ALIMLAR_SAYFASI = "TBLDTLRESULT"
STOK_DETAY_SAYFASI = "IASINVITEMLIST"
STOK_OZET_SAYFASI = "Pivot"

# alan -> Canias başlığı. Yalnız bunlar okunur.
ALIM_SUTUNLARI = {"tip": "Gelen Fatura Tipi", "tarih": "Belge Tarihi", "kod": "Malzeme", "miktar": "Miktar", "birim": "Miktar Br.",
                  "fiyat": "Satın Alma Fiyatı", "para": "Satın Alma Para Birimi"}
ALIM_ISTEGE_BAGLI = ("tip", "birim")
ALIM_IMZA = ("Malzeme", "Belge Tarihi", "Satın Alma Fiyatı", "Satın Alma Para Birimi")

STOK_SUTUNLARI = {"depo": "Depo", "kod": "Malzeme", "miktar": "Toplam Stok", "birim": "Stok Birimi", "maliyet": "Rapor PB.",
                  "para": "Para Birimi"}
STOK_ISTEGE_BAGLI = ("depo", "birim", "para")
STOK_IMZA = ("Malzeme", "Toplam Stok", "Rapor PB.")
STOK_OZET_IMZA = ("Malzeme", "Toplam Stok")   # Rapor PB. yoksa özet rapor

NOT_SON_ALIS = "Son alış fiyatı (belge tarihine göre) alındı; ortalama alınmadı — doğrulanmalı."
NOT_MASRAF = "Masraflar (Toplam Masraf, Diğer Masraflar) fiyata dahil edilmedi — doğrulanmalı."
NOT_PARA = ("Fiyat malzemenin satın alma para biriminde yazılır (Satın Alma Fiyatı + Satın Alma Para Birimi); "
            "'Satın Alma Fiyatı(TL)' sütunu kullanılmadı.")
NOT_TEDARIKCI = "Tedarikçi numarası ve adı okunmadı, saklanmadı."
NOT_RAPOR_PB = "Birim maliyet 'Rapor PB.' sütunundan alındı (aynı ürünün depo satırlarında miktar ağırlıklı ortalama) — doğrulanmalı."
NOT_DEPO = "Ürün başına stok adedi tüm depoların 'Toplam Stok' toplamıdır; depo süzmesi yapılmadı — doğrulanmalı."
NOT_ENFLASYON = "Canias raporunda enflasyon ve üretim adedi yok: ürünün mevcut kaydında elle girilmiş değerler korunur."
OZET_RAPOR_HATASI = ("Bu dosya Canias 'Stok Raporu Özet' (Pivot); birim maliyet içermiyor. Stokta kalan için birim maliyet gerekir; "
                     "Canias'tan 'Stok Raporu Detay' raporunu olduğu gibi yükleyin.")


# ---------------------------------------------------------------- ortak
@dataclass
class Rapor:
    tur: str               # "alimlar_detay" | "stok_detay" | "stok_ozet"
    ws: object
    baslik_satiri: int     # 1 tabanlı
    sutun: dict[str, int]  # alan -> 0 tabanlı sütun


def _anahtarlar(hucreler) -> list[str]:
    return [baslik_anahtari(h) for h in hucreler or ()]


def _imza_var(anahtarlar: list[str], imza: tuple[str, ...]) -> bool:
    kume = set(anahtarlar)
    return all(baslik_anahtari(b) in kume for b in imza)


def _sutunlar(anahtarlar: list[str], harita: dict[str, str], istege_bagli: tuple[str, ...], rapor_adi: str) -> dict[str, int]:
    """Aynı adlı başlık birden çok kez varsa ilki. Zorunlu sütun eksikse anlaşılır 422."""
    sutun, eksik = {}, []
    for alan, ad in harita.items():
        k = baslik_anahtari(ad)
        i = next((j for j, a in enumerate(anahtarlar) if a == k), None)
        if i is None:
            if alan not in istege_bagli:
                eksik.append(ad)
        else:
            sutun[alan] = i
    if eksik:
        raise DogrulamaHatasi(f"Canias {rapor_adi} düzeninde şu sütunlar bulunamadı: {', '.join(eksik)}.",
                              {"eksik_sutunlar": eksik, "beklenen": list(harita.values())}, kod="eksik_sutun")
    return sutun


def rapor_bul(wb) -> Rapor | None:
    """Kitapta bir Canias raporu varsa türü, sayfası ve sütunları; yoksa None (şablon / kullanıcı Excel'i yolu devam eder).
    Bilinen sayfa adları önce denenir; sonra tüm sayfalar. Başlık ilk 30 satırda aranır."""
    bilinen = {baslik_anahtari(x) for x in (ALIMLAR_SAYFASI, STOK_DETAY_SAYFASI, STOK_OZET_SAYFASI)}
    sayfalar = sorted(wb.worksheets, key=lambda w: 0 if baslik_anahtari(w.title) in bilinen else 1)
    for ws in sayfalar:
        for no, hucreler in enumerate(ws.iter_rows(max_row=BASLIK_ARAMA_SATIRI, values_only=True), start=1):
            a = _anahtarlar(hucreler)
            if _imza_var(a, ALIM_IMZA):
                return Rapor("alimlar_detay", ws, no, _sutunlar(a, ALIM_SUTUNLARI, ALIM_ISTEGE_BAGLI, "Alımlar Detay"))
            if _imza_var(a, STOK_IMZA):
                return Rapor("stok_detay", ws, no, _sutunlar(a, STOK_SUTUNLARI, STOK_ISTEGE_BAGLI, "Stok Raporu Detay"))
            if _imza_var(a, STOK_OZET_IMZA) and baslik_anahtari("Stok Birimi") in a:
                return Rapor("stok_ozet", ws, no, {})
    return None


def kod_metni(v) -> str | None:
    """Kod hücresi her zaman metin; sayı olarak gelmiş tam sayı '.0' almaz."""
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    k = str(v).strip()
    return k or None


def tarih_cevir(v) -> date | None:
    """Excel seri gün sayısı (46175 = 02.06.2026), tarih hücresi ya da metin (GG.AA.YYYY / YYYY-AA-GG)."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if v != int(v) or not 61 <= v <= 2958465:
            return None
        return _EXCEL_SIFIR + timedelta(days=int(v))
    metin = str(v or "").strip()
    if metin.isdigit() and len(metin) == 5:
        return tarih_cevir(int(metin))
    for bicim in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(metin[:10], bicim).date()
        except ValueError:
            pass
    return None


def para_metni(v) -> str | None:
    p = str(v or "").strip().upper()
    return _PARA_ES.get(p, p) or None


def _hucre(r, i):
    return r[i] if i is not None and i < len(r) else None


def _bos_satir(r) -> bool:
    return all(v is None or (isinstance(v, str) and not v.strip()) for v in r)


def _tr_tarih(t: date) -> str:
    return t.strftime("%d.%m.%Y")


def _ortalama(pay: Decimal, payda: Decimal) -> Decimal:
    """6 ondalık, ROUND_HALF_UP; sondaki sıfırlar atılır (12.000000 -> 12, 6.250000 -> 6.25)."""
    d = (pay / payda).quantize(ORTALAMA_HASSASIYETI, rounding=ROUND_HALF_UP)
    return d.to_integral_value() if d == d.to_integral_value() else d.normalize()


def _sayi_cevir(v, alan: str):
    """sayi_cevir + metin dışı tipler için Decimal(str(v)); bool sayı sayılmaz."""
    if isinstance(v, bool):
        return None, f"{alan}: sayı değil"
    return sayi_cevir(v, alan)


def _bicimle_sayac(sayac: Counter) -> str:
    return ", ".join(f"{k} {n}" for k, n in sorted(sayac.items(), key=lambda x: (-x[1], x[0])))


# ---------------------------------------------------------------- Alımlar Detay -> malzeme başına son alış fiyatı
def alimlar_oku(rapor: Rapor) -> dict:
    """Dönüş:
    fiyatlar: {kod: {fiyat, para, belge_tarihi, satir, satir_sayisi, yontem}}  (yontem: tek | agirlikli_ortalama | en_buyuk_miktar)
    sorunlu: [sorunlu satır]; okunan: kodu dolu satır sayısı; tipler: {fatura tipi: satır}; sifir_fiyat / sifir_miktar: atlanan satır;
    farkli_para: [kod]; tarih_araligi: (en eski, en yeni) | None; uyarilar: [metin]; notlar: [metin].
    Kural: malzemenin EN SON belge tarihli satırları; aynı gün aynı para birimindeyse miktar ağırlıklı ortalama, farklıysa en büyük
    miktarlı satır (uyarı). Fiyatı 0 / eksi ya da miktarı 0 / eksi olan satır seçime katılmaz (sayılır)."""
    from .yukleme_guvenligi import sorunlu as sorunlu_satir
    c = rapor.sutun
    sorunlu, tipler = [], Counter()
    okunan = sifir_fiyat = sifir_miktar = 0
    adaylar: dict[str, list[dict]] = {}
    tarihler: list[date] = []
    # mutabakat (kural 4): satır sayısı (fiyat toplanmaz). Tamamen boş satır sayılmaz; kutular döngüden sonra sayaçlardan doldurulur.
    mut = mb.Mutabakat("satir")
    kodsuz = 0
    for no, r in enumerate(rapor.ws.iter_rows(min_row=rapor.baslik_satiri + 1, values_only=True), start=rapor.baslik_satiri + 1):
        r = r or ()
        if _bos_satir(r):
            continue
        mut.ham()
        kod = kod_metni(_hucre(r, c["kod"]))
        if kod is None:
            kodsuz += 1
            continue
        okunan += 1
        tip = str(_hucre(r, c.get("tip")) or "").strip() or "(boş)"
        tipler[tip] += 1
        ham_tarih = _hucre(r, c["tarih"])
        t = tarih_cevir(ham_tarih)
        if t is None:
            sorunlu.append(sorunlu_satir(no, kod, "Belge Tarihi", ham_tarih, "Belge Tarihi geçersiz (Excel tarihi, GG.AA.YYYY ya da YYYY-AA-GG)"))
            continue
        ham_fiyat, ham_miktar = _hucre(r, c["fiyat"]), _hucre(r, c["miktar"])
        fiyat, hata = _sayi_cevir(ham_fiyat, "Satın Alma Fiyatı")
        if hata or fiyat is None:
            sorunlu.append(sorunlu_satir(no, kod, "Satın Alma Fiyatı", ham_fiyat, hata or "Satın Alma Fiyatı boş")); continue
        miktar, hata = _sayi_cevir(ham_miktar, "Miktar")
        if hata or miktar is None:
            sorunlu.append(sorunlu_satir(no, kod, "Miktar", ham_miktar, hata or "Miktar boş")); continue
        para = para_metni(_hucre(r, c["para"]))
        if para is None:
            sorunlu.append(sorunlu_satir(no, kod, "Satın Alma Para Birimi", None, "Satın Alma Para Birimi boş")); continue
        if not fiyat.is_finite() or fiyat <= 0:
            sifir_fiyat += 1; continue
        if not miktar.is_finite() or miktar <= 0:
            sifir_miktar += 1; continue
        tarihler.append(t)
        adaylar.setdefault(kod, []).append({"satir": no, "tarih": t, "fiyat": fiyat, "miktar": miktar, "para": para})

    mut.atla("kodu_bos", satir=kodsuz)
    mut.atla("okunamadi", satir=len(sorunlu))   # her sorunlu kayıt tam bir satırdır
    mut.atla("sifir_fiyat", satir=sifir_fiyat)
    mut.atla("sifir_miktar", satir=sifir_miktar)
    fiyatlar, farkli_para, uyarilar = {}, [], []
    for kod, satirlar in adaylar.items():
        son = max(x["tarih"] for x in satirlar)
        gun = [x for x in satirlar if x["tarih"] == son]
        mut.atla("secilmedi", satir=len(satirlar) - len(gun))
        paralar = {x["para"] for x in gun}
        if len(gun) == 1:
            x = gun[0]
            fiyat, para, satir, yontem = x["fiyat"], x["para"], x["satir"], "tek"
        elif len(paralar) == 1:
            toplam = sum((x["miktar"] for x in gun), Decimal(0))
            fiyat = _ortalama(sum((x["fiyat"] * x["miktar"] for x in gun), Decimal(0)), toplam)
            para, satir, yontem = gun[0]["para"], gun[-1]["satir"], "agirlikli_ortalama"
        else:
            x = max(gun, key=lambda y: (y["miktar"], y["satir"]))
            fiyat, para, satir, yontem = x["fiyat"], x["para"], x["satir"], "en_buyuk_miktar"
            farkli_para.append(kod)
            mut.atla("secilmedi", satir=len(gun) - 1)   # aynı günün diğer satırları fiyata girmedi
            uyarilar.append(f"{kod}: {_tr_tarih(son)} tarihinde farklı para birimlerinde {len(gun)} alış var "
                            f"({', '.join(sorted(paralar))}); en büyük miktarlı satır (satır {satir}, {para}) alındı.")
        fiyatlar[kod] = {"fiyat": fiyat, "para": para, "belge_tarihi": son, "satir": satir, "satir_sayisi": len(gun), "yontem": yontem,
                         "mut_satir": 1 if yontem == "en_buyuk_miktar" else len(gun)}   # fiyata gerçekten giren satır sayısı

    notlar = [NOT_SON_ALIS, NOT_MASRAF, NOT_PARA, NOT_TEDARIKCI]
    if tipler:
        diger = sorted(t for t in tipler if t != "A1")
        metin = f"Gelen Fatura Tipi: {_bicimle_sayac(tipler)}."
        if diger:
            metin += (f" A1 dışındaki tipler ({', '.join(diger)}) iade/masraf faturası olabilir — doğrulanmalı; süzülmedi "
                      "(fiyatı 0 ya da eksi olan satırlar seçime katılmadı).")
        notlar.append(metin)
    if sifir_fiyat:
        uyarilar.append(f"Fiyatı 0 ya da eksi olan {sifir_fiyat} satır son fiyat seçimine katılmadı.")
    if sifir_miktar:
        uyarilar.append(f"Miktarı 0 ya da eksi olan {sifir_miktar} satır son fiyat seçimine katılmadı.")
    araligi = (min(tarihler), max(tarihler)) if tarihler else None
    if araligi:
        notlar.append(f"Belge tarihleri {_tr_tarih(araligi[0])} – {_tr_tarih(araligi[1])}. Fiyatlar ekranda seçilen geçerlilik tarihiyle "
                      "yazılır; belge tarihi bilgi içindir.")
    return {"fiyatlar": fiyatlar, "sorunlu": sorunlu, "okunan": okunan, "tipler": dict(tipler), "sifir_fiyat": sifir_fiyat,
            "sifir_miktar": sifir_miktar, "farkli_para": farkli_para, "tarih_araligi": araligi, "uyarilar": uyarilar, "notlar": notlar,
            "mutabakat": mut}


# ---------------------------------------------------------------- Stok Raporu Detay -> ürün başına adet ve birim maliyet
def stok_oku(rapor: Rapor) -> dict:
    """Satırları koda göre toplar (kart denetimi çağıranda). Dönüş:
    urunler: {kod: {satir (ilk), satirlar, adet, birim_maliyet, eksi_satir, birimler, paralar, depolar, hatalar}}; okunan;
    depolar: Counter (tüm satırlar).
    adet = Σ Toplam Stok (tüm depolar, eksi satırlar dahil). birim_maliyet = Σ(stok × Rapor PB.) / Σ stok, yalnız stoku > 0 olan
    satırlarla (eksi satırın ağırlığı ortalamayı bozmasın); 6 ondalık. Rapor PB. boşsa satır ortalamaya katılmaz."""
    c = rapor.sutun
    urunler: dict[str, dict] = {}
    depolar: Counter = Counter()
    okunan = 0
    # mutabakat (kural 4): Toplam Stok sütunu, sütundan olduğu gibi (okunamayan hücre 0). Kod bazında dağıtımı çağıran yapar.
    mut = mb.Mutabakat("miktar")
    ham_m = lambda r: _sayi_cevir(_hucre(r, c["miktar"]), "")[0] or Decimal(0)
    for no, r in enumerate(rapor.ws.iter_rows(min_row=rapor.baslik_satiri + 1, values_only=True), start=rapor.baslik_satiri + 1):
        r = r or ()
        if _bos_satir(r):
            continue
        mut.ham(ham_m(r))
        kod = kod_metni(_hucre(r, c["kod"]))
        if kod is None:
            mut.atla("kodu_bos", ham_m(r))
            continue
        okunan += 1
        u = urunler.setdefault(kod, {"satir": no, "satirlar": 0, "adet": Decimal(0), "_pay": Decimal(0), "_payda": Decimal(0), "ham": Decimal(0),
                                     "eksi_satir": 0, "birimler": set(), "paralar": set(), "depolar": set(), "hatalar": []})
        u["satirlar"] += 1
        u["ham"] += ham_m(r)
        depo = kod_metni(_hucre(r, c.get("depo")))
        if depo:
            depolar[depo] += 1
            u["depolar"].add(depo)
        birim = str(_hucre(r, c.get("birim")) or "").strip().upper()
        if birim:
            u["birimler"].add(birim)
        para = para_metni(_hucre(r, c.get("para")))
        if para:
            u["paralar"].add(para)
        miktar, hata = _sayi_cevir(_hucre(r, c["miktar"]), "Toplam Stok")
        if hata:
            u["hatalar"].append(f"satır {no}: {hata}"); continue
        miktar = miktar or Decimal(0)
        maliyet, hata = _sayi_cevir(_hucre(r, c["maliyet"]), "Rapor PB.")
        if hata:
            u["hatalar"].append(f"satır {no}: {hata}"); continue
        u["adet"] += miktar
        if miktar < 0:
            u["eksi_satir"] += 1
        elif miktar > 0 and maliyet is not None:
            u["_pay"] += miktar * maliyet
            u["_payda"] += miktar
    for u in urunler.values():
        pay, payda = u.pop("_pay"), u.pop("_payda")
        u["birim_maliyet"] = _ortalama(pay, payda) if payda > 0 else None
    return {"urunler": urunler, "okunan": okunan, "depolar": depolar, "mutabakat": mut}
