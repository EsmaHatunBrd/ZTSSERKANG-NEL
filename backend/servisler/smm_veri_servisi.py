"""Maliyet muhasebesi: aylık veri girişi (kaynak bazında yükleme ve elle düzeltme) ve dönem kapanışı (kilit, fiş Excel'i).

Kaynaklar bugünkü SMM Excel'inin sayfa biçimlerini ve şablonları (sablonlar/11-16-2026-10..16) okur; Canias rapor örnekleri gelince
TANIMLAR'daki eş anlamlılara eklenir. Dosya, ilgili sayfayı içeren bir SMM Excel'i de olabilir, tek sayfalık bir rapor da: sayfa adı
esnek aranır (büyük/küçük, Türkçe harf, boşluk), yoksa tek veri sayfası okunur; başlık ilk 30 satırda adla (eş anlamlılarla) aranır,
bulunamayan sütun SMM Excel düzenindeki yerinden okunur (uyarıyla). Bkz. smm_excel_okuyucu.

Yükleme güvenliği: önce önizleme (`kaynak_onizle`: yeni / değişen / aynı / silinecek, sorunlu satırlar); okunabilen satır yoksa red
(mevcut veri DEĞİŞMEZ); mevcut verinin yarısından azı gelirse `onay` olmadan yazılmaz (409 `satir_kaybi_onayi`). Sayıya çevrilemeyen
hücre 0 sayılmaz: satır sorunlu listelenir ve yazılmaz. Yazmadan önce o kaynağın dönemdeki verisi yedeklenir; `son_yuklemeyi_geri_al`
bir önceki hâli birebir geri yazar. Bir kaynak yüklenince o kaynağın alanları dönemin tüm kalemlerinde sıfırlanıp dosyadakilerle yazılır.

Canias raporları olduğu gibi (11-30-2026; bkz. smm_canias_okuyucu): alım kaynağı 'Alımlar Detay' / 'Alımlar Özet', satış kaynağı 'Satış
Raporu', sayım kaynağı 'Stok Raporu Detay' / 'Özet'. Önce Canias raporu tanınır; tanınmazsa bugünkü şablon / SMM Excel düzeni okunur
(yedek yol). Alım ve satış ayrı kaynaktır; eski birleşik alım-satış dosyası alım kaynağına yüklenince ikisini birden yazar. Alımlar
raporunda masrafın alım tutarına dahil olup olmadığı DOĞRULANMADI: varsayılan DAHİL (en olası kural), kullanıcı 'Hayır' seçebilir (`masraf_dahil`)."""
import io
from collections import defaultdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..depo import modeller as m
from . import mutabakat as mb
from . import smm_canias_okuyucu as co
from . import smm_excel_okuyucu as eo
from . import yukleme_yedegi as yy
from .donusum import decimal_str
from .excel_ortak import akilli_tahmin_var_mi, baslik_anahtari, satir_kaybi_denetle, sayi_cevir, sorunlu_onayi_denetle
from .hatalar import CatismaHatasi, DogrulamaHatasi
from .smm_mizan_servisi import elle_sayisi, elle_uyarisi
from .smm_servisi import MAKS_BAYT, SIFIR, _d, _metin, donem_adi, donem_cikis, donem_getir, kilit_denetle

# kaynak -> ad, şablon kimliği, sıfırlanacak kalem alanları
# Alım ve satış ayrı kaynaktır (Canias'ta ayrı raporlar): biri yüklenince diğerinin alanı değişmez. Eski birleşik şablon (10, HM-YM ALIŞ
# SATIŞ düzeni) alım kaynağına yüklenince ikisini birden yazar (BIRLESIK_ALANLAR; o zaman satış kaynağının "son yükleme"si de o dosyadır).
KAYNAKLAR = {
    "alim": {"ad": "Alımlar", "sablon": "smm_alim_satis", "alanlar": ("alim_miktar", "alim_tutar")},
    "satis": {"ad": "Satışlar (hammadde / yarı mamul)", "sablon": None, "alanlar": ("satis_miktar",)},
    "iade": {"ad": "Alım iadeleri", "sablon": "smm_iadeler", "alanlar": ("iade_miktar", "iade_tutar")},
    "uretim": {"ad": "Üretim miktarları", "sablon": "smm_uretim", "alanlar": ("uretim_miktar",)},
    "sayim": {"ad": "Sayım (dönem sonu stok)", "sablon": "smm_sayim", "alanlar": ("sayim_miktar",)},
    "sahit": {"ad": "Şahit numune", "sablon": "smm_sahit_numune", "alanlar": ("sahit_miktar",)},
    "gider_mizan": {"ad": "Gider mizanı (720 / 730)", "sablon": "smm_gider_mizani", "alanlar": ()},
    "stok_mizan": {"ad": "Stok mizanı (150 / 151 / 152)", "sablon": "smm_stok_mizani", "alanlar": ()},
}
ZORUNLU = ("alim", "uretim", "sayim", "gider_mizan")   # bunlar olmadan SMM hesabı anlamsız
BIRLESIK_ALANLAR = ("alim_miktar", "alim_tutar", "satis_miktar")   # eski birleşik alım-satış dosyasının yazdığı alanlar
SATIS_GRUPLARI = ("150", "151")   # satış miktarı SMM'de yalnız bu grupların hareketinden düşülür (bkz. _satis_dosyasi)
MIZANLAR = ("gider_mizan", "stok_mizan")

# ---------------------------------------------------------------- dosya tanımları (Canias raporu gelince: eş anlamlıyı buraya ekleyin)
S = eo.Sutun
_AD = ("Malzeme Açıklaması", "Açıklama", "Malzeme Adı", "Stok Adı", "Stok Kartı Adı", "StokKartıAdı", "StokAdı", "Ürün Adı", "Ad")
_BIRIM = ("Birim", "Birimi", "Stok Birimi", "Ölçü Birimi", "Ölçü Br")
_MIZAN = [S("hesap", ("Hesap Kodu", "Hesap No", "Hesap Numarası", "Hesap"), konum=0),
          S("ad", ("Hesap Adı", "Hesap Açıklaması", "Açıklama"), zorunlu=False, konum=1),
          S("bakiye", ("Bakiye", "Bakiye (TL)", "Bakiye TL", "Net Bakiye", "Bakiye Tutarı"), konum=6)]
TANIMLAR: dict[str, eo.Tanim] = {
    "alim": eo.Tanim("alim", "Alım ve satış", "smm_alim_satis", ("HM-YM ALIŞ SATIŞ", "ALIŞ SATIŞ", "HM-YM ALIS SATIS"), [
        S("kod", ("Malzeme(Sınıf)Kodu", "Malzeme Sınıf Kodu", "Malzeme Kodu", "Stok Kodu", "Stok Kartı Kodu"), konum=1),
        S("ad", _AD, zorunlu=False, konum=2),
        S("birim", _BIRIM, zorunlu=False, konum=5),
        S("giris", ("Giriş Miktarı", "Giren Miktar", "Giriş Miktar", "Alış Miktarı", "Alım Miktarı"), konum=6),
        S("tutar", ("Tutar (TL)", "Tutar TL", "TL Tutar", "Tutar", "Giriş Maliyeti", "Giriş Tutarı", "Alış Tutarı", "Alım Tutarı"), konum=10),
        S("cikis", ("Çıkış Miktarı", "Çıkan Miktar", "Çıkış Miktar", "Satış Miktarı"), zorunlu=False, konum=11),
        S("tur", ("Hareket Türü", "Hareket Tipi", "İşlem Türü", "Fiş Türü", "Hareket", "Tür"), konum=19)]),
    "iade": eo.Tanim("iade", "Alım iadeleri", "smm_iadeler", ("İADELER", "İADE", "ALIM İADELERİ"), [
        S("kod", ("Malzeme (Sınıf) Kodu", "Malzeme Kodu", "Stok Kodu", "Stok Kartı Kodu"), konum=0),
        S("ad", _AD, zorunlu=False, konum=1),
        S("birim", _BIRIM, zorunlu=False, konum=4),
        S("miktar", ("İade Miktarı", "İade Miktar", "İade Edilen Miktar"), konum=7),
        S("tutar", ("İade Tutarı", "İade Tutar", "İade Tutarı (TL)"), konum=8)]),
    "uretim": eo.Tanim("uretim", "Üretim miktarları", "smm_uretim", ("ÜRETİM", "ÜRETİM MİKTARLARI"), [
        S("kod", ("MalzemeKodu", "Malzeme Kodu", "Mamul Kodu", "Ürün Kodu", "Stok Kodu"), konum=0),
        S("ad", _AD, zorunlu=False, konum=1),
        S("miktar", ("Üretim Miktarı", "Üretilen Miktar", "Üretim Miktar", "Yıl İçi Toplam", "Toplam Üretim"), konum=14)]),
    "sayim": eo.Tanim("sayim", "Sayım (dönem sonu stok)", "smm_sayim", ("DSS", "SAYIM", "DÖNEM SONU SAYIM"), [
        S("kod", ("StokKartıKodu", "Stok Kartı Kodu", "Stok Kodu", "Malzeme Kodu"), konum=0),
        S("ad", _AD, zorunlu=False, konum=1),
        S("miktar", ("Sayım Miktarı", "Sayılan Miktar", "Sayım Miktar", "Fiili Miktar", "Sayım"), konum=2)]),
    "sahit": eo.Tanim("sahit", "Şahit numune", "smm_sahit_numune", ("ŞAHİT", "ŞAHİT NUMUNE"), [
        S("kod", ("StokKodu", "Stok Kodu", "Stok Kartı Kodu", "Malzeme Kodu"), konum=0),
        S("ad", _AD, zorunlu=False, konum=1),
        S("miktar", ("Toplam Miktar", "Şahit Miktarı", "Şahit Numune Miktarı", "Numune Miktarı"), konum=9)]),
    "gider_mizan": eo.Tanim("gider_mizan", "Gider mizanı (720 / 730)", "smm_gider_mizani", ("GİDER MİZAN", "GİDER MİZANI"), _MIZAN,
                            kod="hesap"),
    "stok_mizan": eo.Tanim("stok_mizan", "Stok mizanı (150 / 151 / 152)", "smm_stok_mizani", ("STOK MİZAN", "STOK MİZANI"), _MIZAN,
                           kod="hesap"),
}
# Aynı düzendeki iki mizanı başlıktan ayırmak mümkün değil (içerikten ayrılır: 7xx / 15x); "başka kaynağın dosyası" denetiminde birbirine bakmazlar.
_DIGER = {k: [t for kk, t in TANIMLAR.items() if kk != k and not (k in MIZANLAR and kk in MIZANLAR)] for k in TANIMLAR}
# Kalem kaynaklarında satırın sayı alanları: (iç ad, kalem alanı)
_SAYILAR = {"alim": (("giris", "alim_miktar"), ("tutar", "alim_tutar"), ("cikis", "satis_miktar")), "iade": (("miktar", "iade_miktar"), ("tutar", "iade_tutar")),
            "uretim": (("miktar", "uretim_miktar"),), "sayim": (("miktar", "sayim_miktar"),), "sahit": (("miktar", "sahit_miktar"),)}


def _gecerli_kaynak(kaynak: str) -> dict:
    if kaynak not in KAYNAKLAR:
        raise DogrulamaHatasi(f"Bilinmeyen veri kaynağı: {kaynak}.", {"kaynak": kaynak, "gecerli": list(KAYNAKLAR)})
    return KAYNAKLAR[kaynak]


def _kalemler(s: Session, d: m.SmmDonem) -> dict[str, m.SmmKalem]:
    return {k.kod: k for k in s.scalars(select(m.SmmKalem).where(m.SmmKalem.donem_id == d.id))}


def _kaydet_kaynak(d: m.SmmDonem, kaynak: str, dosya: str | None, satir: int, kullanici: str, ek: dict | None = None,
                   anahtarlar: tuple[str, ...] | None = None) -> None:
    """Kaynağın son yüklemesi. `anahtarlar`: aynı dosyanın yazdığı kaynaklar (eski birleşik alım-satış dosyası: alim + satis)."""
    v = dict(d.veri_kaynaklari or {})
    ek = ek or {}
    bilgi = {"dosya": (dosya or "")[-200:] or None, "zaman": datetime.now().isoformat(timespec="seconds"), "kullanici": kullanici,
             "satir": satir, "excel": False, **({"bicim": ek["bicim"]} if ek.get("bicim") else {}),
             **({"masraf_dahil": ek["masraf_dahil"]} if ek.get("masraf_dahil") is not None else {})}
    for a in anahtarlar or (kaynak,):
        v[a] = {**bilgi, **({"birlesik": True} if a != kaynak else {})}
    d.veri_kaynaklari = v


# ---------------------------------------------------------------- dosyayı okuma (yazmaz)
def _oku(icerik: bytes, kaynak: str, wb=None) -> tuple[eo.Okunan, eo.Ozet]:
    t = TANIMLAR[kaynak]
    kendi = wb is None
    wb = eo.calisma_kitabi(icerik, MAKS_BAYT) if kendi else wb
    try:
        o = eo.oku(wb, t, _DIGER[kaynak])
    finally:
        if kendi:
            wb.close()
    ozet = eo.Ozet(okunan=len(o.satirlar), uyarilar=list(o.uyarilar), tahminli=akilli_tahmin_var_mi(), okunmayan_sutunlar=list(o.okunmayan))
    if baslik_anahtari(o.sayfa) not in {baslik_anahtari(a) for a in t.sayfalar}:
        ozet.uyarilar.insert(0, f"'{t.sayfalar[0]}' adlı sayfa yok; '{o.sayfa}' sayfası okundu.")
    return o, ozet


def _kalem_dosyasi(icerik: bytes, kaynak: str, wb=None) -> tuple[dict[str, dict[str, Decimal]], dict[str, dict], eo.Ozet]:
    """Kalem kaynağı: kod -> {kalem alanı: toplam}; kod -> {ad, birim}; özet (okunan, atlanan, sorunlu, uyarılar)."""
    o, ozet = _oku(icerik, kaynak, wb)
    toplam: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: SIFIR))
    adlar: dict[str, dict] = {}
    t = TANIMLAR[kaynak]
    # mutabakat (kural 4): tutar sütunu varsa TL, yoksa ilk miktar sütunu. Ham değer sütundan olduğu gibi, okuyucudan bağımsız alınır.
    ic_m, alan_m = next(((ic, a) for ic, a in _SAYILAR[kaynak] if ic == "tutar" and ic in o.sutun), _SAYILAR[kaynak][0])
    mut = ozet.mutabakat = mb.Mutabakat("TL" if ic_m == "tutar" else "miktar")
    ham_m = lambda r: sayi_cevir(o.hucre(r, ic_m), "")[0] if ic_m in o.sutun else None
    for _, r in o.satirlar:
        mut.ham(ham_m(r))
    for satir_no, r in o.satirlar:
        kod = eo.kod_metni(o.hucre(r, "kod"))
        degerler, hatali = {}, False
        for ic, alan in _SAYILAR[kaynak]:
            if ic not in o.sutun:
                continue
            ham = o.hucre(r, ic)
            v, hata = sayi_cevir(ham, t.sutun(ic).gorunen)
            if hata:
                ozet.sorun(satir_no, kod, t.sutun(ic).gorunen, ham, hata + "; satır yazılmadı")
                hatali = True
            elif v is not None:
                degerler[alan] = v
        if not kod:
            if degerler or hatali:
                ozet.atlanan += 1
                ozet.sorun(satir_no, None, t.sutun("kod").gorunen, None, "kod boş (toplam / ara satır olabilir); satır atlandı")
                mut.atla("kodu_bos", ham_m(r))
            else:
                ozet.okunan -= 1   # kodu da sayısı da olmayan satır (açıklama, boş görünen satır): sayılmaz
                mut.atla("aciklama", ham_m(r))
            continue
        if hatali:
            ozet.atlanan += 1
            mut.atla("okunamadi", ham_m(r))
            continue
        dolu = bool(degerler)
        if kaynak == "alim":   # G ve K her satırda alıma; L yalnız hareket türü 'Satış' ('SATIŞ', 'Satis' de) olan satırda satışa
            satis = baslik_anahtari(o.hucre(r, "tur")) == "satis"
            degerler = {"alim_miktar": degerler.get("alim_miktar", SIFIR), "alim_tutar": degerler.get("alim_tutar", SIFIR),
                        **({"satis_miktar": degerler.get("satis_miktar", SIFIR)} if satis else {})}
        if not dolu:
            ozet.atlanan += 1
            ozet.sorun(satir_no, kod, t.sutun(_SAYILAR[kaynak][0][0]).gorunen, None, "miktar boş; satır atlandı")
            mut.atla("miktari_bos", ham_m(r))
            continue
        mut.yaz(degerler.get(alan_m))
        x = toplam[kod]
        for alan, v in degerler.items():
            x[alan] += v
        ad = _metin(o.hucre(r, "ad")) if "ad" in o.sutun else None
        birim = _metin(o.hucre(r, "birim")) if "birim" in o.sutun else None
        a = adlar.setdefault(kod, {})
        if ad and not a.get("ad"):
            a["ad"] = ad
        if birim and not a.get("birim"):
            a["birim"] = birim
    mut.kalem = len(toplam)
    return {k: dict(v) for k, v in toplam.items()}, adlar, ozet


# ---------------------------------------------------------------- Canias raporları olduğu gibi (bkz. smm_canias_okuyucu)
_KURUS = Decimal("0.01")
MASRAF_OZET_HATASI = ("Özet raporunda masraf sütununun anlamı doğrulanmadı (birim başına TL mi, yüzde mi belli değil); masraf dahil için "
                      "Detay raporunu yükleyin ya da 'Hayır' seçin.")


def _sayi(ozet: eo.Ozet, satir_no: int, kod, ham, gorunen: str, bos_hata: bool = True) -> tuple[Decimal | None, bool]:
    """(değer, hatalı). Çevrilemeyen hücre ve (bos_hata ise) boş hücre sorunlu listelenir; satır yazılmaz."""
    v, hata = sayi_cevir(ham, gorunen)
    if hata:
        ozet.sorun(satir_no, kod, gorunen, ham, hata + "; satır yazılmadı")
        return None, True
    if v is None and bos_hata:
        ozet.sorun(satir_no, kod, gorunen, None, f"{gorunen} boş; satır yazılmadı")
        return None, True
    return v, False


def _ornek(kodlar, n: int = 5) -> str:
    k = sorted(kodlar)
    return ", ".join(k[:n]) + (" …" if len(k) > n else "")


def _ad_birim(adlar: dict, kod: str, ad, birim) -> None:
    a = adlar.setdefault(kod, {})
    if _metin(ad) and not a.get("ad"):
        a["ad"] = _metin(ad)
    if _metin(birim) and not a.get("birim"):
        a["birim"] = _metin(birim)


def _donem_ici(d: m.SmmDonem, t) -> bool:
    return t.year == d.yil and t.month == d.ay


def _alim_ham_degeri(r: co.Rapor, h: tuple, masraf_dahil: bool) -> Decimal | None:
    """Satırın alım tutarı, sütunlardan olduğu gibi (mutabakatın ham toplamı; okuyucunun atlama kararlarından bağımsız).
    Detay: Toplam Net(TL) (+ masraflar). Özet: Miktar × TL fiyat (+ Miktar × masraf), kuruşa yuvarlı. Okunamayan hücre 0 sayılır."""
    v = lambda ad: sayi_cevir(r.hucre(h, ad), "")[0] if ad in r.sutun else None
    if r.bicim == "alim_detay":
        return (v("tutar") or SIFIR) + (((v("masraf") or SIFIR) + (v("diger") or SIFIR)) if masraf_dahil else SIFIR)
    miktar, fiyat = v("miktar"), v("fiyat_tl")
    if miktar is None or fiyat is None:
        return None
    masraf = (miktar * (v("masraf") or SIFIR)).quantize(_KURUS, rounding=ROUND_HALF_UP)
    return (miktar * fiyat).quantize(_KURUS, rounding=ROUND_HALF_UP) + (masraf if masraf_dahil else SIFIR)


def _canias_alim(r: co.Rapor, d: m.SmmDonem, masraf_dahil: bool | None) -> tuple[dict, dict, eo.Ozet, dict]:
    """Alımlar Detay / Özet -> kod -> {alim_miktar, alim_tutar}. Masraf: varsayılan DAHİL (alış maliyetine nakliye vb. masraflar eklenir;
    en olası kural, doğrulanmalı); kullanıcı 'Hayır' seçerse hariç. Özet'te 'Toplam Masraf (TL)' birim başına TL kabul edilir."""
    from .satis_okuyucu import _canias_tarih
    detay = r.bicim == "alim_detay"
    if masraf_dahil is None:
        masraf_dahil = True
    ozet = eo.Ozet()
    toplam: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: SIFIR))
    adlar: dict[str, dict] = {}
    tipler: dict[str, int] = defaultdict(int)
    pbr: dict[str, int] = defaultdict(int)
    masraf_top, eksi, donem_disi = SIFIR, 0, 0
    hizmet: dict[str, int] = defaultdict(int)
    sut = co.SUTUNLAR[r.bicim]
    mut = ozet.mutabakat = mb.Mutabakat("TL")
    ham = lambda h: _alim_ham_degeri(r, h, masraf_dahil)
    for _, h in r.satirlar:
        mut.ham(ham(h))
    for satir_no, h in r.satirlar:
        kod = eo.kod_metni(r.hucre(h, "kod"))
        ozet.okunan += 1
        if not kod:
            ozet.atlanan += 1
            ozet.sorun(satir_no, None, "Malzeme", None, "Malzeme boş (toplam / ara satır olabilir); satır atlandı")
            mut.atla("kodu_bos", ham(h))
            continue
        if kod.upper().startswith("H."):   # hizmet kodu (nakliye, bakım vb.): stoklu malzeme değil, SMM stok alımına girmez
            hizmet[kod] += 1
            ozet.atlanan += 1
            mut.atla("hizmet_kodu", ham(h))
            continue
        if detay and "tarih" in r.sutun:   # aylık SMM: yalnız dönem ayındaki faturalar (rapor birkaç ayı kapsayabilir)
            t = _canias_tarih(r.hucre(h, "tarih"))
            if t is not None and not _donem_ici(d, t):
                donem_disi += 1
                ozet.atlanan += 1
                mut.atla("donem_disi", ham(h))
                continue
        miktar, h1 = _sayi(ozet, satir_no, kod, r.hucre(h, "miktar"), "Miktar")
        if detay:
            tutar, h2 = _sayi(ozet, satir_no, kod, r.hucre(h, "tutar"), sut["tutar"][0])
            masraf, h3 = _sayi(ozet, satir_no, kod, r.hucre(h, "masraf"), sut["masraf"][0], bos_hata=False)
            diger, h4 = _sayi(ozet, satir_no, kod, r.hucre(h, "diger"), sut["diger"][0], bos_hata=False)
            hatali = h1 or h2 or h3 or h4
        else:
            fiyat, h2 = _sayi(ozet, satir_no, kod, r.hucre(h, "fiyat_tl"), co.FIYAT_TL + " (TL karşılığı)")
            birim_masraf, h3 = (_sayi(ozet, satir_no, kod, r.hucre(h, "masraf"), "Toplam Masraf (TL)", bos_hata=False)
                                if "masraf" in r.sutun else (None, False))
            hatali = h1 or h2 or h3
        if hatali:
            ozet.atlanan += 1
            mut.atla("okunamadi", ham(h))
            continue
        if detay:
            satir_masraf = (masraf or SIFIR) + (diger or SIFIR)
            masraf_top += satir_masraf
            tutar = tutar + (satir_masraf if masraf_dahil else SIFIR)
            tipler[_metin(r.hucre(h, "tip")) or "(boş)"] += 1
        else:
            satir_masraf = (miktar * (birim_masraf or SIFIR)).quantize(_KURUS, rounding=ROUND_HALF_UP)
            masraf_top += satir_masraf
            tutar = (miktar * fiyat).quantize(_KURUS, rounding=ROUND_HALF_UP) + (satir_masraf if masraf_dahil else SIFIR)
            pbr[(_metin(r.hucre(h, "pbr")) or "(boş)").upper()] += 1
        if miktar < 0:
            eksi += 1
        x = toplam[kod]
        x["alim_miktar"] += miktar
        x["alim_tutar"] += tutar
        mut.yaz(tutar)
        _ad_birim(adlar, kod, r.hucre(h, "ad"), r.hucre(h, "birim"))
    mut.kalem = len(toplam)
    u = ozet.uyarilar
    u.append(f"{r.ad} raporu okundu ('{r.sayfa}' sayfası). Tutarlar TL sütunlarından alındı; kur çevrimi yapılmadı. Tedarikçi bilgisi okunmadı.")
    if detay:
        u.append("Alım tutarı = 'Toplam Net(TL)' toplamı (Miktar × birim fiyat değil).")
        if tipler:
            dagilim = ", ".join(f"{k} {v}" for k, v in sorted(tipler.items(), key=lambda x: (-x[1], x[0])))
            u.append(f"Gelen Fatura Tipi (satır sayısı): {dagilim}.")
            diger_tipler = sorted(k for k in tipler if k != "A1")
            if diger_tipler:
                u.append(f"A1 dışındaki fatura tipleri ({', '.join(diger_tipler)}) iade / masraf faturası olabilir — doğrulanmalı. "
                         "Şimdilik hiçbiri süzülmedi, hepsi alım olarak toplandı.")
        mt = _tl(masraf_top)
        if masraf_dahil:
            u.append(f"Masraflar alım tutarına DAHİL edildi: +{mt} TL (Toplam Masraf + Diğer Masraflar). Varsayılan budur — doğrulanmalı; "
                     "istemiyorsanız 'Hayır' seçip yeniden yükleyin.")
        else:
            u.append(f"Masraflar alım tutarına dahil EDİLMEDİ ({mt} TL; seçiminiz).")
        if donem_disi:
            u.append(f"{donem_disi} satırın Belge Tarihi {donem_adi(d)} dışında; bu satırlar atlandı (yalnız dönem ayının faturaları alınır).")
    else:
        u.append("Özet raporunda alım tutarı Miktar × 'Satın Alma Fiyatı (TL)' (TL karşılığı sütunu) ile hesaplanır ve kuruşa yuvarlanır; birim fiyat "
                 "yuvarlanmış olabileceğinden fatura toplamından küçük fark çıkabilir. Kesin tutar için Detay raporunu yükleyin.")
        if "masraf" in r.sutun:
            mt = _tl(masraf_top)
            u.append(f"Özet raporundaki 'Toplam Masraf (TL)' birim başına TL kabul edildi (Miktar × masraf = {mt} TL) — doğrulanmalı. "
                     + ("Alım tutarına DAHİL edildi (varsayılan)." if masraf_dahil else "Alım tutarına dahil EDİLMEDİ (seçiminiz)."))
        if pbr:
            u.append(f"Para birimi (P. Br.) dağılımı: {', '.join(f'{k} {v}' for k, v in sorted(pbr.items()))} satır.")
    if eksi:
        u.append(f"{eksi} satırda miktar eksi (iade olabilir — doğrulanmalı); toplama dahil edildi.")
    if hizmet:
        u.append(f"Hizmet kodları (H.…) stoklu malzeme olmadığı için alınmadı: {len(hizmet)} kod, {sum(hizmet.values())} satır. "
                 f"Örnek: {_ornek(hizmet)}.")
    if not detay:
        u.append("Özet raporunda tarih yok: raporu Canias'tan yalnız dönem ayı için alın.")
    ek = {"bicim": r.bicim, "bicim_ad": r.ad, "masraf_secimi_gerekli": True, "masraf_dahil_secilebilir": True,
          "masraf_tutari": masraf_top, "masraf_dahil": masraf_dahil}
    return {k: dict(v) for k, v in toplam.items()}, adlar, ozet, ek


def _canias_stok(r: co.Rapor, kalemler: dict[str, m.SmmKalem]) -> tuple[dict, dict, eo.Ozet, dict]:
    """Stok Raporu Özet / Detay -> kod -> {sayim_miktar}. Detay'da depo / parti satırları malzeme başına toplanır (depo süzmesi yok)."""
    detay = r.bicim == "stok_detay"
    ozet = eo.Ozet()
    toplam: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    adlar: dict[str, dict] = {}
    eksi_satir, toplam_satiri, depolar = 0, 0, set()
    # mutabakat (kural 4): miktar toplamı. Ham değer 'Toplam Stok' sütunundan olduğu gibi alınır.
    mut = ozet.mutabakat = mb.Mutabakat("miktar")
    ham = lambda h: sayi_cevir(r.hucre(h, "miktar"), "")[0]
    kod_satir: dict[str, int] = defaultdict(int)   # kod -> toplanan satır sayısı (kod bazında elenenleri satıra bağlamak için)
    for _, h in r.satirlar:
        mut.ham(ham(h))
    for satir_no, h in r.satirlar:
        kod = eo.kod_metni(r.hucre(h, "kod"))
        if kod and co.toplam_satiri_mi(kod):
            toplam_satiri += 1
            mut.atla("toplam_satiri", ham(h))
            continue
        if not kod:
            if r.hucre(h, "miktar") in (None, ""):
                mut.atla("aciklama")
                continue   # kodu da miktarı da olmayan satır sayılmaz
            ozet.okunan += 1
            ozet.atlanan += 1
            ozet.sorun(satir_no, None, "Malzeme", None, "Malzeme boş (toplam / ara satır olabilir); satır atlandı")
            mut.atla("kodu_bos", ham(h))
            continue
        ozet.okunan += 1
        v, hatali = _sayi(ozet, satir_no, kod, r.hucre(h, "miktar"), "Toplam Stok")
        if hatali:
            ozet.atlanan += 1
            mut.atla("okunamadi", ham(h))
            continue
        if v < 0:
            eksi_satir += 1
        toplam[kod] += v
        kod_satir[kod] += 1
        if detay and _metin(r.hucre(h, "depo")):
            depolar.add(eo.kod_metni(r.hucre(h, "depo")))
        _ad_birim(adlar, kod, r.hucre(h, "ad"), r.hucre(h, "birim"))
    # dönemde kalemi olmayan ve stoku 0 olan kod için kart açılmaz (raporda stoku sıfır çok kod olabilir)
    sifir_kartsiz = sorted(k for k, v in toplam.items() if v == 0 and k not in kalemler)
    for k in sifir_kartsiz:
        mut.atla("sifir_kartsiz", toplam.pop(k), satir=kod_satir.pop(k))
    for k, v in toplam.items():
        mut.yaz(v, satir=kod_satir[k])
    mut.kalem = len(toplam)
    u = ozet.uyarilar
    u.append("Canias kayıt stoku yüklendi; fiziki sayımla aynı olduğu doğrulanmalı.")
    u.append(f"{r.ad} raporu okundu ('{r.sayfa}' sayfası).")
    if detay:
        u.append(f"Tüm depolar toplandı (depo süzmesi yok: {', '.join(sorted(depolar)) or '—'}) — doğrulanmalı.")
    if toplam_satiri:
        u.append(f"{toplam_satiri} toplam satırı ('Genel Toplam' vb.) okunmadı.")
    if eksi_satir:
        u.append(f"{eksi_satir} satırda Toplam Stok eksi ({'depo bazında eksi stok' if detay else 'eksi stok'}); toplama dahil edildi.")
    eksi_kod = sorted(k for k, v in toplam.items() if v < 0)
    if eksi_kod:
        u.append(f"{len(eksi_kod)} malzemenin toplam stoku eksi çıktı; sayım miktarı eksi yazılır — kontrol edin. Örnek: {_ornek(eksi_kod)}.")
    if sifir_kartsiz:
        u.append(f"{len(sifir_kartsiz)} kodun stoku 0 ve dönemde kalemi yok; kart açılmadı.")
    ek = {"bicim": r.bicim, "bicim_ad": r.ad, "masraf_secimi_gerekli": False, "masraf_dahil_secilebilir": False}
    return {k: {"sayim_miktar": v} for k, v in toplam.items()}, adlar, ozet, ek


def _satis_dosyasi(r: co.Rapor, d: m.SmmDonem, kalemler: dict[str, m.SmmKalem]) -> tuple[dict, dict, eo.Ozet, dict]:
    """Canias Satış Raporu -> kod -> {satis_miktar}. Okuma satis_okuyucu'nun Canias bloğuyla (aynı sütunlar: Malzeme, Miktar, Başlangıç
    Tarihi, Satış Belge Tipi; müşteri adı vb. okunmaz).

    Bugünkü kaynak (SMM Excel'i 'HM-YM ALIŞ SATIŞ', T = 'Satış' satırlarının L çıkış miktarı) yalnız hammadde / yarı mamul satışlarını
    taşır; satış miktarı SMM'de 150 / 151 hareketinden (envanter fiyatıyla) düşülür. Mamul (152) satışı SMM'nin kendisidir (620: üretilen
    + 152 hareketi); Satış Raporu'ndaki mamul satırları alınsaydı 620'den bir kez daha düşülürdü. Bu yüzden yalnız dönemde kalemi olan ve
    grubu 150 / 151 olan kodların satırları alınır; diğerleri atlanır ve önizlemede sayısıyla söylenir. Dönem (ay) dışındaki satırlar atlanır."""
    from .satis_okuyucu import BelirsizSayi, _canias_satirlara, _canias_sutunlari, _sayi as _satis_sayi
    from .satis_servisi import BILINEN_BELGE_TIPLERI
    from .smm_ozet_servisi import grup
    ozet = eo.Ozet()
    try:
        satirlar = _canias_satirlara(r.baslik, iter(r.satirlar))
    except DogrulamaHatasi as h:
        if h.kod != "bos_dosya":
            raise
        satirlar = []
    toplam: dict[str, Decimal] = defaultdict(lambda: SIFIR)
    belge: dict[str, int] = defaultdict(int)
    donem_disi, alinan_satir = 0, 0
    mamul, kartsiz, tursuz = set(), set(), set()
    # mutabakat (kural 4): miktar toplamı. Ham değer 'Miktar' sütunundan olduğu gibi, başlığın altındaki her satır için alınır.
    mut = ozet.mutabakat = mb.Mutabakat("miktar")
    miktar_i = _canias_sutunlari(r.baslik)["adet"]

    def ham_miktar(h: tuple) -> Decimal | None:
        try:
            return _satis_sayi(h[miktar_i] if miktar_i < len(h) else None)
        except BelirsizSayi:
            return None

    for _, h in r.satirlar:
        mut.ham(ham_miktar(h))
    mut.atla("aciklama", satir=len(r.satirlar) - len(satirlar))   # okunan sütunlarının hepsi boş olan satırlar
    for x in satirlar:
        no, kod = x["satir_no"], x["urun_kodu"] or None
        ozet.okunan += 1
        if not kod:
            ozet.atlanan += 1
            ozet.sorun(no, None, "Malzeme", None, "Malzeme boş (toplam / ara satır olabilir); satır atlandı")
            mut.atla("kodu_bos", x["adet"])
            continue
        if x["adet"] is None:
            ozet.atlanan += 1
            ozet.sorun(no, kod, "Miktar", None, "Miktar boş ya da sayı değil; satır yazılmadı")
            mut.atla("okunamadi")
            continue
        if x["adet"] < 0:
            ozet.atlanan += 1
            ozet.sorun(no, kod, "Miktar", str(x["adet"]), "Miktar eksi (iade olabilir — doğrulanmalı); satır yazılmadı")
            mut.atla("eksi_miktar", x["adet"])
            continue
        if x["tarih"] is None:
            ozet.atlanan += 1
            ozet.sorun(no, kod, "Başlangıç Tarihi", None, "Tarih okunamadı; dönem belirlenemedi, satır yazılmadı")
            mut.atla("okunamadi", x["adet"])
            continue
        if not _donem_ici(d, x["tarih"]):
            donem_disi += 1
            mut.atla("donem_disi", x["adet"])
            continue
        belge[x.get("belge_tipi") or "(boş)"] += 1
        k = kalemler.get(kod)
        g = grup(k.tur, k.mizan_kodu) if k is not None else None
        if k is None:
            kartsiz.add(kod)
            mut.atla("karti_yok", x["adet"])
        elif g is None:
            tursuz.add(kod)
            mut.atla("turu_bos", x["adet"])
        elif g not in SATIS_GRUPLARI:
            mamul.add(kod)
            mut.atla("mamul", x["adet"])
        else:
            toplam[kod] += x["adet"]
            alinan_satir += 1
            mut.yaz(x["adet"])
    mut.kalem = len(toplam)
    u = ozet.uyarilar
    u.append(f"Canias Satış Raporu okundu ('{r.sayfa}' sayfası). Yalnız dönemde kalemi olan hammadde / yarı mamul (150 / 151) kodların "
             f"satış miktarı alınır: {len(toplam)} kalem, {alinan_satir} satır.")
    if donem_disi:
        u.append(f"{donem_disi} satırın tarihi (Başlangıç Tarihi) {donem_adi(d)} dışında; bu satırlar atlandı.")
    if mamul:
        u.append(f"{len(mamul)} kod mamul / ticari mal grubunda; satışları SMM'de 620 hesabıyla (üretim ve sayımdan) bulunduğu için alınmadı. "
                 f"Örnek: {_ornek(mamul)}.")
    if kartsiz:
        u.append(f"{len(kartsiz)} kodun dönemde kalemi yok; alınmadı (gerekiyorsa önce alım / sayımı yükleyip satışı yeniden yükleyin). "
                 f"Örnek: {_ornek(kartsiz)}.")
    if tursuz:
        u.append(f"{len(tursuz)} kalemin türü / mizan kodu boş; grubu belli olmadığı için satışı alınmadı (Stok ve Envanter'de türünü girin). "
                 f"Örnek: {_ornek(tursuz)}.")
    diger = {b: n for b, n in belge.items() if b not in BILINEN_BELGE_TIPLERI}
    if diger:
        u.append(f"{', '.join(sorted(diger))} belge tipindeki {sum(diger.values())} satırın satış sayılıp sayılmayacağı doğrulanmalı "
                 "(iade / numune olabilir); şimdilik satış olarak sayıldı.")
    ek = {"bicim": r.bicim, "bicim_ad": r.ad, "masraf_secimi_gerekli": False, "masraf_dahil_secilebilir": False, "donem_disi": donem_disi}
    return {k: {"satis_miktar": v} for k, v in toplam.items()}, {}, ozet, ek


def _mizan_dosyasi(icerik: bytes, kaynak: str) -> tuple[list[dict], eo.Ozet]:
    """Mizan: [{hesap, ad, bakiye}] (gider: 3 haneli ana hesaplar, ilk geçen; stok: 15 ile başlayanlar)."""
    o, ozet = _oku(icerik, kaynak)
    t = TANIMLAR[kaynak]
    out, gorulen = [], set()
    okunan = 0
    # mutabakat (kural 4): Bakiye sütunu, TL. Ham değer sütundan olduğu gibi alınır; alt hesaplar ana hesabın içinde olduğu için
    # "dosyada" toplamı mizanın genel toplamı değildir, yalnız satırların toplamıdır (kapsam dışı satırlar ayrı gösterilir).
    mut = ozet.mutabakat = mb.Mutabakat("TL")
    ham_b = lambda r: sayi_cevir(o.hucre(r, "bakiye"), "")[0]
    for _, r in o.satirlar:
        mut.ham(ham_b(r))
    for satir_no, r in o.satirlar:
        h = eo.kod_metni(o.hucre(r, "hesap"))
        if kaynak == "gider_mizan":
            uygun = bool(h) and len(h) == 3 and h.isdigit()
        else:
            uygun = bool(h) and h[:2] == "15"
        if not uygun:   # başka hesaplar ve alt hesaplar okunmaz (okunan sayısına girmez); mutabakatta rakamla görünür
            mut.atla("kapsam_disi" if h else ("kodu_bos" if ham_b(r) is not None else "aciklama"), ham_b(r))
            continue
        okunan += 1
        ham = o.hucre(r, "bakiye")
        v, hata = sayi_cevir(ham, t.sutun("bakiye").gorunen)
        if hata or v is None:
            ozet.atlanan += 1
            ozet.sorun(satir_no, h, t.sutun("bakiye").gorunen, ham, (hata or "bakiye boş") + "; satır yazılmadı")
            mut.atla("okunamadi", ham_b(r))
            continue
        if kaynak == "gider_mizan" and h in gorulen:
            mut.atla("yinelenen", v)
            continue   # aynı hesap iki kez: ilk satır geçerli (önceki davranış)
        gorulen.add(h)
        mut.yaz(v)
        out.append({"hesap": h, "ad": _metin(o.hucre(r, "ad")) if "ad" in o.sutun else None, "bakiye": v})
    ozet.okunan = okunan
    mut.kalem = len(out)
    return out, ozet


def _mevcut_kalem_degerleri(kalemler: dict[str, m.SmmKalem], alanlar: tuple[str, ...]) -> dict[str, dict[str, Decimal]]:
    return {kod: {a: getattr(x, a) or SIFIR for a in alanlar} for kod, x in kalemler.items() if any(getattr(x, a) for a in alanlar)}


def _mevcut_mizan(d: m.SmmDonem, kaynak: str) -> dict[str, Decimal]:
    from .smm_mizan_servisi import satirlar as mizan_satirlari
    return {x["hesap"]: x["bakiye"] for x in mizan_satirlari(d, "gider" if kaynak == "gider_mizan" else "stok", isaretsiz=True)}


def _karsilastir(ozet: eo.Ozet, mevcut: dict[str, dict], yeni: dict[str, dict]) -> None:
    for kod, v in yeni.items():
        e = mevcut.get(kod)
        if e is None:
            ozet.yeni += 1
        elif all(_d(e.get(a)) == _d(v.get(a)) for a in set(e) | set(v)):
            ozet.ayni += 1
        else:
            ozet.degisen += 1
    ozet.silinecek = len(set(mevcut) - set(yeni))


_SABLON_EK = {"bicim": "sablon", "bicim_ad": None, "masraf_secimi_gerekli": False, "masraf_dahil_secilebilir": False}


def _kalem_kaynagi_oku(icerik: bytes, kaynak: str, d: m.SmmDonem, kalemler: dict[str, m.SmmKalem], masraf_dahil: bool | None):
    """(toplam, adlar, özet, ek). Önce Canias raporu tanınır (alım: Alımlar Özet / Detay; satış: Satış Raporu; sayım: Stok Raporu Özet /
    Detay); tanınmazsa bugünkü şablon / SMM Excel düzeni okunur. Başka kaynağın Canias raporu 422 `yanlis_kaynak`."""
    wb = eo.calisma_kitabi(icerik, MAKS_BAYT)
    try:
        r = co.tani(wb)
        if r is not None and r.kaynak != kaynak:
            raise co.yanlis_kaynak(r, kaynak, KAYNAKLAR[kaynak]["ad"])
        if r is not None:
            co.oku(wb, r)
            if r.kaynak == "alim":
                return _canias_alim(r, d, masraf_dahil)
            if r.kaynak == "sayim":
                return _canias_stok(r, kalemler)
            return _satis_dosyasi(r, d, kalemler)
        if kaynak == "satis":
            raise DogrulamaHatasi("Bu dosya Canias Satış Raporu olarak tanınmadı: başlıkta Malzeme, Satış Fiyatı, P. Br. ve Başlangıç Tarihi "
                                  "sütunları bekleniyor. Canias'tan 'Satış Raporu'nu olduğu gibi yükleyin (eski birleşik alım-satış dosyası "
                                  "Alımlar satırından yüklenir).", {"sayfalar": list(wb.sheetnames)}, kod="bicim_taninmadi")
        toplam, adlar, ozet = _kalem_dosyasi(icerik, kaynak, wb)
        ek = dict(_SABLON_EK)
        if kaynak == "alim":
            ek.update(bicim="birlesik", bicim_ad="Alım-satış şablonu / SMM Excel düzeni")
            ozet.uyarilar.append("Eski birleşik alım-satış dosyası (HM-YM ALIŞ SATIŞ düzeni): alımlar ve 'Satış' satırlarının miktarı (Satışlar "
                                 "kaynağı) birlikte yazılır.")
        return toplam, adlar, ozet, ek
    finally:
        wb.close()


def _hazirla(s: Session, d: m.SmmDonem, kaynak: str, icerik: bytes, masraf_dahil: bool | None = None) -> dict:
    """Dosyayı okur, mevcut veriyle karşılaştırır. Yazmaz. Dönüş: özet + yazmak için gereken ara veriler."""
    if kaynak in MIZANLAR:
        satirlar, ozet = _mizan_dosyasi(icerik, kaynak)
        mevcut = _mevcut_mizan(d, kaynak)
        _karsilastir(ozet, {h: {"b": v} for h, v in mevcut.items()}, {x["hesap"]: {"b": x["bakiye"]} for x in satirlar})
        if kaynak == "gider_mizan" and satirlar and not ({"720", "730"} & {x["hesap"] for x in satirlar}):
            raise DogrulamaHatasi("Gider mizanında 720 / 730 hesapları bulunamadı.", {"hesaplar": [x["hesap"] for x in satirlar][:20]}, kod="mizan_hesap_yok")
        elle = elle_sayisi(d, kaynak)
        if elle:
            ozet.uyarilar.append(f"{elle} elle girilmiş / düzeltilmiş mizan satırı var; yükleme bunları siler (eski değerler günlükte kalır).")
        return {"ozet": ozet, "mizan": satirlar, "mevcut_sayi": len(mevcut), "yeni_sayi": len(satirlar), "elle": elle, "ek": dict(_SABLON_EK)}
    kalemler = _kalemler(s, d)
    toplam, adlar, ozet, ek = _kalem_kaynagi_oku(icerik, kaynak, d, kalemler, masraf_dahil)
    birlesik = ek["bicim"] == "birlesik"
    alanlar = BIRLESIK_ALANLAR if birlesik else KAYNAKLAR[kaynak]["alanlar"]
    mevcut = _mevcut_kalem_degerleri(kalemler, alanlar)
    _karsilastir(ozet, mevcut, toplam)
    yeni_kalem = sorted(set(toplam) - set(kalemler))
    if yeni_kalem:
        ozet.uyarilar.append(f"{len(yeni_kalem)} kalem dönemde yok, yeni kart açılacak (türü / mizan kodu boş; SMM tablosuna girmesi için "
                             f"Stok ve Envanter'de türünü girin). Örnek: {', '.join(yeni_kalem[:5])}.")
        birimsiz = [k for k in yeni_kalem if not (adlar.get(k) or {}).get("birim")]
        if birimsiz and kaynak in ("alim", "iade"):
            ozet.uyarilar.append(f"{len(birimsiz)} yeni kalemin birimi boş. Örnek: {', '.join(birimsiz[:5])}.")
    if ozet.silinecek:
        ad = KAYNAKLAR[kaynak]["ad"].lower()
        ozet.uyarilar.append(f"{ozet.silinecek} kalemin {ad} değeri dosyada yok; yüklenirse sıfırlanır.")
    return {"ozet": ozet, "toplam": toplam, "adlar": adlar, "kalemler": kalemler, "mevcut_sayi": len(mevcut), "yeni_sayi": len(toplam),
            "yeni_kalem": len(yeni_kalem), "ek": ek, "alanlar": alanlar, "anahtarlar": ("alim", "satis") if birlesik else (kaynak,)}


def _ek_cikis(ek: dict) -> dict:
    return {"bicim": ek.get("bicim"), "bicim_ad": ek.get("bicim_ad"), "masraf_secimi_gerekli": bool(ek.get("masraf_secimi_gerekli")),
            "masraf_dahil_secilebilir": bool(ek.get("masraf_dahil_secilebilir")), "masraf_tutari": ek.get("masraf_tutari"),
            "masraf_dahil": ek.get("masraf_dahil")}


def kaynak_onizle(s: Session, donem_id: int, kaynak: str, icerik: bytes, masraf_dahil: bool | None = None) -> dict:
    """Yüklemeden önce: kaç kalem yeni / değişen / aynı / sıfırlanacak, sorunlu satırlar ve uyarılar. Hiçbir şey yazılmaz.
    Canias Alımlar raporunda `masraf_dahil` verilmezse masraf dahil sayılır."""
    k = _gecerli_kaynak(kaynak)
    d = donem_getir(s, donem_id)
    kilit_denetle(d)
    h = _hazirla(s, d, kaynak, icerik, masraf_dahil)
    if not h["yeni_sayi"]:
        h["ozet"].uyarilar.insert(0, "Dosyada okunabilen satır yok; bu dosya yüklenemez (mevcut veri değişmez).")
    elif h["mevcut_sayi"] and h["yeni_sayi"] < h["mevcut_sayi"] / 2:
        h["ozet"].uyarilar.insert(0, f"Dosyada {h['yeni_sayi']} kayıt var, mevcut veride {h['mevcut_sayi']}; yüklemek için ayrıca onay istenecek.")
    return decimal_str({**h["ozet"].sozluk(), "kaynak": kaynak, "ad": k["ad"], "donem": donem_cikis(d), "mevcut": h["mevcut_sayi"],
                        "dosyadaki": h["yeni_sayi"], "elle_silinecek": h.get("elle", 0), "yeni_kalem": h.get("yeni_kalem", 0),
                        **_ek_cikis(h["ek"])})


def _yedek_alan(kaynak: str) -> str:
    return f"smm_mizan:{'gider' if kaynak == 'gider_mizan' else 'stok'}" if kaynak in MIZANLAR else f"smm_kaynak:{kaynak}"


def _yedek_verisi(d: m.SmmDonem, kaynak: str, kalemler: dict[str, m.SmmKalem] | None, alanlar: tuple[str, ...] | None = None,
                  anahtarlar: tuple[str, ...] = (), ek: dict | None = None) -> dict:
    vks = d.veri_kaynaklari or {}
    vk = vks.get(kaynak)
    if kaynak in MIZANLAR:
        ozet = d.excel_ozet or {}
        parca = {a: ozet[a] for a in ("gider_mizan", "gider_mizan_ad", "stok_mizan") if a in ozet}
        return {"tur": "mizan", "kaynak": kaynak, "excel_ozet": parca, "mizan_elle": ozet.get("mizan_elle"), "gider_mizan": d.gider_mizan,
                "veri_kaynagi": vk, "veri_kaynagi_var": kaynak in vks}
    alanlar = alanlar or KAYNAKLAR[kaynak]["alanlar"]
    ek = ek or {}
    return {"tur": "kalem", "kaynak": kaynak, "veri_kaynagi": vk, "veri_kaynagi_var": kaynak in vks, "alanlar": list(alanlar),
            "veri_kaynaklari_ek": {a: {"var": a in vks, "deger": vks.get(a)} for a in anahtarlar if a != kaynak},
            "bicim": ek.get("bicim"), "masraf_dahil": ek.get("masraf_dahil"),
            "kalemler": {kod: {**{a: (None if getattr(x, a) is None else str(getattr(x, a))) for a in alanlar}, "ad": x.ad, "birim": x.birim}
                         for kod, x in (kalemler or {}).items()}}


def kaynak_yukle(s: Session, donem_id: int, kaynak: str, icerik: bytes, dosya_adi: str, kullanici: str = "sistem", onay: bool = False,
                 masraf_dahil: bool | None = None, sorunlu_onay: bool = False) -> dict:
    """Kaynağı yazar. Okunamayan satır varsa `sorunlu_onay` olmadan 409 `sorunlu_satir_onayi` (hiçbir şey yazılmaz).
     Okunabilen satır yoksa 422 `bos_dosya` (veri değişmez); mevcut verinin yarısından azı gelirse onaysız 409.
    Canias Alımlar raporunda `masraf_dahil` verilmezse masraf dahil sayılır (varsayılan; doğrulanmalı)."""
    k = _gecerli_kaynak(kaynak)
    d = donem_getir(s, donem_id)
    kilit_denetle(d)
    h = _hazirla(s, d, kaynak, icerik, masraf_dahil)
    ozet: eo.Ozet = h["ozet"]
    ek = h["ek"]
    ne = "hesap" if kaynak in MIZANLAR else "kalem"
    if kaynak == "satis" and h["yeni_sayi"] == 0 and ek.get("bicim") not in (None, "sablon"):
        raise DogrulamaHatasi(f"Bu Satış Raporu'nda {donem_adi(d)} için dönemde kalemi olan hammadde / yarı mamul (150 / 151) satışı yok; "
                              "yazılacak bir şey bulunmadı (satış kaynağı zorunlu değil). Önizlemedeki uyarılara bakın.", kod="bos_dosya")
    mb.denetle(ozet.mutabakat)
    satir_kaybi_denetle(h["mevcut_sayi"], h["yeni_sayi"], onay, ne)
    sorunlu_onayi_denetle(ozet.sorunlu, sorunlu_onay)
    alanlar = h.get("alanlar") or k["alanlar"]
    anahtarlar = h.get("anahtarlar") or (kaynak,)
    secim = "" if ek.get("masraf_dahil") is None else (", masraf dahil" if ek["masraf_dahil"] else ", masraf hariç")
    yy.yedek_kaydet(s, _yedek_alan(kaynak), str(d.id), _yedek_verisi(d, kaynak, h.get("kalemler"), alanlar, anahtarlar, ek),
                    ozet=f"{k['ad']}: {h['yeni_sayi']} {ne}" + (f", {len(ozet.sorunlu)} sorunlu satır" if ozet.sorunlu else "")
                    + (f" ({ek['bicim_ad']}{secim})" if ek.get("bicim_ad") else ""),
                    kaynak_dosya=dosya_adi, kullanici=kullanici)
    okunan = h["yeni_sayi"]
    elle_silinen = h.get("elle", 0)
    if kaynak in MIZANLAR:
        ozet_d = dict(d.excel_ozet or {})
        isaret = dict(ozet_d.get("mizan_elle") or {})
        isaret.pop("gider" if kaynak == "gider_mizan" else "stok", None)
        ozet_d["mizan_elle"] = isaret
        if kaynak == "gider_mizan":
            hesaplar = {x["hesap"]: str(x["bakiye"]) for x in h["mizan"]}
            ozet_d["gider_mizan"] = hesaplar
            ozet_d.pop("gider_mizan_ad", None)
            d.gider_mizan = {x: hesaplar[x] for x in ("720", "730") if x in hesaplar}
        else:
            ozet_d["stok_mizan"] = [{"hesap": x["hesap"], "ad": x["ad"], "bakiye": str(x["bakiye"])} for x in h["mizan"]]
        d.excel_ozet = ozet_d
    else:
        kalemler = h["kalemler"]
        for x in kalemler.values():
            for a in alanlar:
                setattr(x, a, SIFIR)
        for kod, degerler in h["toplam"].items():
            x = kalemler.get(kod)
            if x is None:
                x = m.SmmKalem(donem_id=d.id, kod=kod, envanterde=False, olusturan=kullanici, **{a: SIFIR for a in (
                    "dbs_miktar", "dbs_tutar", "alim_miktar", "alim_tutar", "iade_miktar", "iade_tutar", "uretim_miktar", "sayim_miktar")})
                s.add(x)
                kalemler[kod] = x
            for a, v in (h["adlar"].get(kod) or {}).items():
                if v and not getattr(x, a, None):
                    setattr(x, a, v)
            for a, v in degerler.items():
                setattr(x, a, v)
        for a in anahtarlar:
            if a != kaynak:   # birleşik dosya satışı da yazdı: satış kaynağının ayrı yüklemesi artık geri alınamaz (üzerine yazıldı)
                yedekleri_kapat(s, [_yedek_alan(a)], str(d.id))
    _kaydet_kaynak(d, kaynak, dosya_adi, okunan, kullanici, ek, anahtarlar)
    s.add(m.DegisiklikKaydi(tablo="smm_donem", kayit_id=d.id, islem="veri_yukle", eski=None, kullanici=kullanici,
                            yeni={"donem": donem_adi(d), "kaynak": k["ad"], "dosya": dosya_adi, "satir": okunan,
                                  **({"bicim": ek["bicim_ad"]} if ek.get("bicim_ad") else {}),
                                  **({"masraf_dahil": ek["masraf_dahil"]} if ek.get("masraf_dahil") is not None else {}),
                                  **({"donem_disi_atlanan": ek["donem_disi"]} if ek.get("donem_disi") else {}),
                                  **({"birlikte_yazilan": [KAYNAKLAR[a]["ad"] for a in anahtarlar if a != kaynak]} if len(anahtarlar) > 1 else {}),
                                  **({"elle_silinen": elle_silinen} if elle_silinen else {}),
                                  **({"sorunlu": len(ozet.sorunlu), "sorunlu_onay": True} if ozet.sorunlu else {}),
                                  **({"mutabakat": ozet.mutabakat.sozluk()} if ozet.mutabakat is not None else {}),
                                  **({"onayli_kayip": h["mevcut_sayi"] - h["yeni_sayi"]} if onay and h["yeni_sayi"] < h["mevcut_sayi"] else {})}))
    s.flush()
    return {**veri_durumu(s, donem_id), "yukleme": decimal_str({**ozet.sozluk(), "kaynak": kaynak, "ad": k["ad"], **_ek_cikis(ek)})}


# ---------------------------------------------------------------- son yüklemeyi geri al
def son_yukleme(s: Session, donem_id: int, kaynak: str) -> dict:
    _gecerli_kaynak(kaynak)
    donem_getir(s, donem_id)
    return {"son": yy.yedek_ozeti(yy.son_yedek(s, _yedek_alan(kaynak), str(donem_id)))}


def son_yuklemeyi_geri_al(s: Session, donem_id: int, kaynak: str, kullanici: str = "sistem") -> dict:
    """Kaynağın son yüklemesinden önceki hâlini birebir geri yazar. Kapanmış dönemde 409; geri alınacak yükleme yoksa 404.
    Eski birleşik alım-satış yüklemesi geri alınırken satış miktarı, o arada Satışlar ayrıca yüklendiyse geri yazılmaz (yeni yükleme korunur)."""
    k = _gecerli_kaynak(kaynak)
    d = donem_getir(s, donem_id)
    kilit_denetle(d)
    y = yy.son_yedek_zorunlu(s, _yedek_alan(kaynak), str(d.id))
    v = y.veri
    vk = dict(d.veri_kaynaklari or {})
    if v["tur"] == "mizan":
        ozet_d = dict(d.excel_ozet or {})
        for a in ("gider_mizan", "gider_mizan_ad", "stok_mizan"):
            ozet_d.pop(a, None)
        ozet_d.update(v["excel_ozet"])
        if v.get("mizan_elle") is None:
            ozet_d.pop("mizan_elle", None)
        else:
            ozet_d["mizan_elle"] = v["mizan_elle"]
        d.excel_ozet = ozet_d
        d.gider_mizan = v.get("gider_mizan")
    else:
        # eski yedeklerde (bu değişiklikten önce) 'alanlar' yok: alım kaynağı o zaman alım + satışı birlikte yazıyordu
        alanlar = tuple(v.get("alanlar") or (BIRLESIK_ALANLAR if kaynak == "alim" else k["alanlar"]))
        ek_vk = dict(v.get("veri_kaynaklari_ek") or {})
        satis = vk.get("satis") or {}
        if kaynak != "satis" and "satis_miktar" in alanlar and satis and not satis.get("birlesik") and not satis.get("excel"):
            alanlar = tuple(a for a in alanlar if a != "satis_miktar")   # satış sonradan ayrıca yüklendi: ona dokunma
            ek_vk.pop("satis", None)
        eski = v["kalemler"]
        kalemler = _kalemler(s, d)
        silinen = []
        for kod, x in kalemler.items():
            e = eski.get(kod)
            if e is None:   # bu yüklemeyle açılmış kart: başka kaynaktan değeri yoksa silinir
                for a in alanlar:
                    setattr(x, a, SIFIR)
                if not any(getattr(x, a) for a in ("dbs_miktar", "dbs_tutar", "alim_miktar", "alim_tutar", "iade_miktar", "iade_tutar",
                                                    "uretim_miktar", "sayim_miktar", "satis_miktar", "sahit_miktar")):
                    s.delete(x)
                    silinen.append(kod)
                continue
            for a in alanlar:
                setattr(x, a, None if e.get(a) is None else Decimal(e[a]))
            x.ad, x.birim = e.get("ad"), e.get("birim")
        for a, w in ek_vk.items():
            if w.get("var"):
                vk[a] = w.get("deger")
            else:
                vk.pop(a, None)
    if v.get("veri_kaynagi_var"):
        vk[kaynak] = v.get("veri_kaynagi")
    else:
        vk.pop(kaynak, None)
    d.veri_kaynaklari = vk
    yy.geri_alindi_isaretle(s, y)
    yedekleri_kapat(s, [_yedek_alan(kaynak)], str(d.id))
    s.add(m.DegisiklikKaydi(tablo="smm_donem", kayit_id=d.id, islem="yukleme_geri_al", eski=None, kullanici=kullanici,
                            yeni={"donem": donem_adi(d), "kaynak": k["ad"], "geri_alinan": y.ozet, "dosya": y.kaynak_dosya}))
    s.flush()
    return {"geri_alinan": yy.yedek_ozeti(y), "mesaj": f"{k['ad']} son yüklemeden önceki hâline döndü."}


def yedekleri_kapat(s: Session, alanlar: list[str], kapsam: str) -> None:
    """Yedekleri geri alınamaz işaretler. Geri al tek adımdır (yalnız son yükleme): geri almadan sonra aynı alanın eski yedekleri de
    kapanır (ikinci geri al 404); dönem baştan yazılınca aylık kaynak yedekleri eskir."""
    for y in s.scalars(select(m.YuklemeYedegi).where(m.YuklemeYedegi.alan.in_(alanlar), m.YuklemeYedegi.kapsam == kapsam,
                                                     m.YuklemeYedegi.geri_alindi.is_(False))):
        y.geri_alindi = True
    s.flush()


def donem_yedeklerini_kapat(s: Session, donem_id: int) -> None:
    """Dönem baştan yazılınca (SMM Excel'i üzerine yazma / geri alma) aylık kaynak yedekleri eskir: geri alınamaz olarak işaretlenir."""
    yedekleri_kapat(s, [_yedek_alan(k) for k in KAYNAKLAR], str(donem_id))


def veri_durumu(s: Session, donem_id: int) -> dict:
    """Dönemin veri kontrol listesi: her kaynak yüklendi mi, kaç kalemde değer var, son kim yükledi; eksik zorunlular."""
    d = donem_getir(s, donem_id)
    kalemler = list(_kalemler(s, d).values())
    vk = d.veri_kaynaklari or {}
    ozet = d.excel_ozet or {}
    kaynaklar = []
    for kod, k in KAYNAKLAR.items():
        if k["alanlar"]:
            dolu = sum(1 for x in kalemler if any(getattr(x, a) for a in k["alanlar"]))
        elif kod == "gider_mizan":
            dolu = len(ozet.get("gider_mizan") or d.gider_mizan or {})
        else:
            dolu = len(ozet.get("stok_mizan") or [])
        son = vk.get(kod)
        elle = elle_sayisi(d, kod)
        kaynaklar.append({"kaynak": kod, "ad": k["ad"], "zorunlu": kod in ZORUNLU, "yuklendi": bool(son) or dolu > 0, "dolu": dolu,
                          "son": son, "elle": elle, "elle_uyari": elle_uyarisi(elle)})
    devir = d.devir_donem_id is not None or (d.kaynak_dosya is not None)
    dbs_dolu = sum(1 for x in kalemler if x.dbs_miktar or x.dbs_tutar)
    gm = d.gider_mizan or {}
    # Stok hesabı (150/151/152) bulunamayan hareketli kalemler SMM tablosuna girmez: tür / mizan kodu boş (ör. alım raporuyla ilk kez gelen kalem)
    from .smm_ozet_servisi import grup
    grupsuz = [x for x in kalemler if grup(x.tur, x.mizan_kodu) is None
               and (x.dbs_tutar or x.alim_tutar or x.iade_tutar or x.sayim_miktar)]
    from .smm_donem_servisi import devir_ozeti
    return decimal_str({
        "devir": devir_ozeti(s, d),   # açılış stoku devralınan dönemin şu anki kapanışıyla uyumlu mu (devir kaynağı yoksa None)
        "donem": donem_cikis(d, len(kalemler)),
        "donem_basi": {"kaynak": "devir" if d.devir_donem_id else ("excel" if d.kaynak_dosya else "yok"), "dolu": dbs_dolu,
                       "tutar": sum((x.dbs_tutar for x in kalemler), SIFIR), "hazir": devir or dbs_dolu > 0},
        "kaynaklar": kaynaklar,
        "eksik": [x["ad"] for x in kaynaklar if x["zorunlu"] and not x["yuklendi"]],
        "ayarlar": {"finansman": d.finansman or SIFIR, "gider_720": _d(gm.get("720")), "gider_730": _d(gm.get("730"))},
        "turler": sorted({x.tur for x in kalemler if x.tur}),
        "grupsuz": {"kalem": len(grupsuz), "alim_tutar": sum((x.alim_tutar or SIFIR for x in grupsuz), SIFIR),
                    "dbs_tutar": sum((x.dbs_tutar or SIFIR for x in grupsuz), SIFIR), "ornek": sorted(x.kod for x in grupsuz)[:10]},
    })


def ayarlar_guncelle(s: Session, donem_id: int, finansman: Decimal | None = None, gider_720: Decimal | None = None,
                     gider_730: Decimal | None = None, kullanici: str = "sistem") -> dict:
    """Finansman (alımlara dağıtılır) ve 720 / 730 gider tutarlarını elle girer."""
    d = donem_getir(s, donem_id)
    kilit_denetle(d)
    for ad, v in (("finansman", finansman), ("gider_720", gider_720), ("gider_730", gider_730)):
        if v is not None and v < 0:
            raise DogrulamaHatasi("Tutar eksi olamaz.", {ad: str(v)})
    eski = {"finansman": str(d.finansman or SIFIR), **{f"gider_{h}": (d.gider_mizan or {}).get(h) for h in ("720", "730")}}
    if finansman is not None:
        d.finansman = finansman
    gm = dict(d.gider_mizan or {})
    ozet = dict(d.excel_ozet or {})
    gmo = dict(ozet.get("gider_mizan") or {})
    isaret = dict(ozet.get("mizan_elle") or {})
    for h, v in (("720", gider_720), ("730", gider_730)):
        if v is not None:
            if h not in gmo or _d(gmo[h]) != v:
                isaret["gider"] = sorted(set(isaret.get("gider") or []) | {h})   # elle girilen tutar mizan satırında işaretlenir
            gm[h] = str(v)
            gmo[h] = str(v)
    ozet["mizan_elle"] = isaret
    d.gider_mizan = gm
    ozet["gider_mizan"] = gmo
    d.excel_ozet = ozet
    yeni = {"finansman": str(d.finansman or SIFIR), **{f"gider_{h}": gm.get(h) for h in ("720", "730")}}
    if eski != yeni:
        s.add(m.DegisiklikKaydi(tablo="smm_donem", kayit_id=d.id, islem="ayar_guncelle", eski=eski, yeni=yeni, kullanici=kullanici))
    s.flush()
    return veri_durumu(s, donem_id)


def _tl(x) -> str:
    """1234567.891 -> '1.234.567,89' (uyarı metinleri için)."""
    return f"{_d(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def kapanis_eksikleri(s: Session, donem_id: int) -> list[str]:
    """Dönem kapatılmadan önce giderilmesi beklenenler: yüklenmemiş zorunlu kaynak, türü boş kalem, açılış–önceki kapanış uyumsuzluğu."""
    v = veri_durumu(s, donem_id)
    eksikler = [f"Eksik veri: {ad}" for ad in v["eksik"]]
    if v["grupsuz"]["kalem"]:
        eksikler.append(f"{v['grupsuz']['kalem']} kalemin türü / mizan kodu boş; SMM tablosuna girmiyor")
    dv = v.get("devir")
    if dv and not dv["uyumlu"]:
        eksikler.append(f"Açılış stoku {dv['onceki_ad']} kapanışıyla uyuşmuyor ({dv['fark_kalem']} kalem, fark {_tl(dv['fark_tutar'])} TL)")
    return eksikler


def kilit(s: Session, donem_id: int, kilitli: bool, kullanici: str = "sistem", zorla: bool = False) -> dict:
    """Dönemi kapatır ya da kilidi açar. Kapatırken eksik varsa ve `zorla` değilse 409 `kapanis_eksik`. Kilidi açarken: açılışını bu
    dönemden devralmış dönem kilitliyse 409 `sonraki_kilitli`; kilitli değilse yanıtta `uyari` (devri yenileyin). Rol denetimi API'de."""
    from .smm_donem_servisi import sonraki_donemler
    d = donem_getir(s, donem_id)
    uyari = None
    if bool(d.kilitli) != kilitli:
        kayit = {"donem": donem_adi(d)}
        if kilitli:
            eksikler = kapanis_eksikleri(s, donem_id)
            if eksikler and not zorla:
                raise CatismaHatasi(f"{donem_adi(d)} kapatılmadan önce eksikler var: {'; '.join(eksikler)}.", {"eksikler": eksikler}, kod="kapanis_eksik")
            if eksikler:
                kayit.update(zorla=True, eksikler=eksikler)
        else:
            sonrakiler = sonraki_donemler(s, d)
            kapali = next((x for x in sonrakiler if x.kilitli), None)
            if kapali is not None:
                raise CatismaHatasi(f"Önce {donem_adi(kapali)} kilidini açın; açılışı bu dönemden devralındı.", {"donem_id": kapali.id},
                                    kod="sonraki_kilitli")
            if sonrakiler:
                uyari = f"{donem_adi(sonrakiler[0])} açılışı bu dönemden devralındı; değişiklik sonrası devri yenileyin"
        d.kilitli = kilitli
        d.kilitleyen = kullanici if kilitli else None
        s.add(m.DegisiklikKaydi(tablo="smm_donem", kayit_id=d.id, islem="kilitle" if kilitli else "kilit_ac", eski=None,
                                yeni=kayit, kullanici=kullanici))
        s.flush()
    return {**donem_cikis(d), "uyari": uyari}


def fis_excel(s: Session, donem_id: int) -> tuple[bytes, str]:
    """SMM fişi taslağı ve SMM tablosu (.xlsx): Canias'a aktarım ya da kontrol için."""
    from .smm_ozet_servisi import smm_ozeti
    d = donem_getir(s, donem_id)
    o = smm_ozeti(s, donem_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "SMM Fişi"
    kalin = Font(bold=True)
    ws.append([f"Zeytursan — {donem_adi(d)} SMM fişi taslağı" + ("" if d.kilitli else " (dönem kilitli değil)")])
    ws["A1"].font = kalin
    ws.append(["Hesap Kodu", "Hesap Adı", "Açıklama", "Borç", "Alacak"])
    for c in ws[2]:
        c.font = kalin
    for f in o["fis"]:
        ws.append([f["hesap"], f["ad"], f"{donem_adi(d)} {f['aciklama']}", float(_d(f["borc"])) or None, float(_d(f["alacak"])) or None])
    ws.append(["", "", "Toplam", float(_d(o["fis_borc"])), float(_d(o["fis_alacak"]))])
    for c in ws[ws.max_row]:
        c.font = kalin
    for col, w in zip("ABCDE", (12, 40, 44, 18, 18)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=3, min_col=4, max_col=5):
        for c in row:
            c.number_format = "#,##0.00"
    t = wb.create_sheet("SMM Tablosu")
    t.append([f"{donem_adi(d)} SMM tablosu"])
    t["A1"].font = kalin
    for b in o["tablo"]:
        t.append([])
        t.append([b["hesap"], b["ad"]])
        t[t.max_row][0].font = kalin
        for x in b["satirlar"]:
            t.append(["", f"{x['isaret']} {x['ad']}", float(_d(x["tutar"]))])
        t.append(["", f"= {b['sonuc_ad']}", float(_d(b["sonuc"]))])
        t[t.max_row][1].font = kalin
    t.column_dimensions["B"].width = 44
    t.column_dimensions["C"].width = 20
    for row in t.iter_rows(min_col=3, max_col=3):
        for c in row:
            c.number_format = "#,##0.00"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue(), f"{d.yil}-{d.ay:02d} SMM fişi.xlsx"
