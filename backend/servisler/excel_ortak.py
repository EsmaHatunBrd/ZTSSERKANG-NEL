"""Excel yüklemeleri için ortak yardımcılar: esnek başlık eşleme, sayı çevirme, şablon kimliği, satır kaybı denetimi.

Kural: bir yükleme hiçbir zaman sessizce veri silmez. 0 satır okunursa red; mevcut veriden belirgin biçimde az satır
gelirse kullanıcı onayı (`onay=True`) olmadan yazılmaz. Başlıklar büyük/küçük harf, Türkçe harf, boşluk ve noktalama
farkına duyarsız; bilinen eş anlamlılar tanınır.
"""
from __future__ import annotations

import contextvars
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from difflib import SequenceMatcher

from openpyxl.workbook.workbook import Workbook

from .hatalar import CatismaHatasi, DogrulamaHatasi
from .satis_okuyucu import BelirsizSayi, _sayi

# --- Başlık eşleme -------------------------------------------------------------------------------------------------

_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
                     "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "â": "a", "Â": "a", "î": "i", "û": "u"})


def baslik_anahtari(b) -> str:
    """`Malzeme Kodu`, `MALZEME KODU`, `malzeme_kodu`, ` Malzeme  Kodu.` → `malzemekodu`. Türkçe İ/ı dahil."""
    metin = str(b or "").translate(_TR).lower()
    return "".join(c for c in metin if c.isalnum())


@dataclass
class Alan:
    """Okuyucunun beklediği bir sütun. `adlar[0]` kullanıcıya gösterilen ad; diğerleri eş anlamlılar."""
    ad: str
    adlar: tuple[str, ...]
    zorunlu: bool = True
    tur: str | None = None   # "kod" | "sayi" | "tarih" | "para" | "birim" | "yil" | "metin"; None ise adından çıkarılır (akıllı eşleme)

    @property
    def gorunen(self) -> str:
        return self.adlar[0]


@dataclass
class Eslesme:
    satir: int                      # başlık satırı (1 tabanlı)
    sutun: dict[str, int]           # alan adı → sütun sırası (0 tabanlı)
    eksik_zorunlu: list[str] = field(default_factory=list)   # görünen adlar
    eksik_istege_bagli: list[str] = field(default_factory=list)
    tahminler: list[str] = field(default_factory=list)       # akıllı eşlemeyle tanınan sütunlar (kullanıcıya uyarı olarak gösterilir)


def sutunlari_eslestir(baslik_hucreleri, alanlar: list[Alan], satir: int = 1) -> Eslesme:
    anahtarlar = [baslik_anahtari(h) for h in baslik_hucreleri]
    sutun, eksik_z, eksik_i = {}, [], []
    for a in alanlar:
        adaylar = {baslik_anahtari(x) for x in a.adlar}
        bulunan = next((i for i, k in enumerate(anahtarlar) if k and k in adaylar), None)
        if bulunan is None:
            (eksik_z if a.zorunlu else eksik_i).append(a.gorunen)
        else:
            sutun[a.ad] = bulunan
    return Eslesme(satir, sutun, eksik_z, eksik_i)


def baslik_satirini_bul(satirlar, alanlar: list[Alan], ilk_n: int = 30, ne: str = "dosya", akilli: bool = False,
                        okuyucu: str | None = None) -> Eslesme:
    """İlk `ilk_n` satırda en çok zorunlu alanı eşleyen satırı başlık sayar. Zorunlu alan eksikse anlaşılır hata verir.
    `satirlar`: hücre değerleri dizilerinin yinelenebiliri (ör. `ws.iter_rows(values_only=True)`).
    `akilli`: adla tam eşleşme yoksa sırayla (1) kullanıcının bu `okuyucu` için KAYDETTİĞİ eşleme (bkz. `kayitli_eslestir`),
    (2) adın benzerliği ve içerik (bkz. `akilli_eslestir`) denenir; tanınanlar `Eslesme.tahminler` içinde ve `tahminleri_al()` ile
    bildirilir. Kararsız kalınırsa tahmin edilmez, hata verilir. `okuyucu`: çağıran okuyucunun kararlı kimliği (ör. `satis_gecmisi`)."""
    if akilli:
        satirlar = [list(r or ()) for _, r in zip(range(ilk_n + ORNEK_SATIR), satirlar)]
        try:
            e = baslik_satirini_bul(satirlar, alanlar, ilk_n, ne)
            # Zorunlular adla bulundu; kayıtlı eşleme adla bulunamayan İSTEĞE BAĞLI sütunu (ör. para birimi) yine tamamlar. Yoksa
            # tanıma "kayıtlı eşlemeyle okundu" derken okuyucu o sütunu sessizce yok sayardı.
            baslik = satirlar[e.satir - 1]
            bosta = any(baslik_anahtari(h) for j, h in enumerate(baslik) if j not in e.sutun.values())
            # kayıtlar yalnız gerekince sorgulanır: adla bulunamayan alan ve sahipsiz başlıklı sütun varsa
            k = kayitli_eslestir([baslik], alanlar, okuyucu, 1) if bosta and any(a.ad not in e.sutun for a in alanlar) else None
            if k is not None:
                e.sutun.update({ad: j for ad, j in k.sutun.items() if ad not in e.sutun})
                e.eksik_istege_bagli = [a.gorunen for a in alanlar if not a.zorunlu and a.ad not in e.sutun]
                e.tahminler = list(k.tahminler)
                _TAHMINLER.set(_TAHMINLER.get() + e.tahminler)
            return e
        except DogrulamaHatasi as hata:
            e = kayitli_eslestir(satirlar, alanlar, okuyucu, ilk_n)
            if e is not None:
                _TAHMINLER.set(_TAHMINLER.get() + e.tahminler)
                return e
            e, adaylar = akilli_eslestir(satirlar, alanlar, ilk_n)
            if e is not None:
                tahmin_bildir(e.tahminler, hata.alanlar)
                _TAHMINLER.set(_TAHMINLER.get() + e.tahminler)
                return e
            if adaylar:
                raise DogrulamaHatasi(hata.mesaj + " " + adaylar, hata.alanlar, kod=hata.kod)
            raise
    en_iyi: Eslesme | None = None
    for i, hucreler in enumerate(satirlar, start=1):
        if i > ilk_n:
            break
        e = sutunlari_eslestir(list(hucreler or ()), alanlar, i)
        if en_iyi is None or len(e.sutun) > len(en_iyi.sutun):
            en_iyi = e
        if not e.eksik_zorunlu:
            return e
    if en_iyi is None or not en_iyi.sutun:
        beklenen = ", ".join(a.gorunen for a in alanlar if a.zorunlu)
        raise DogrulamaHatasi(f"Bu {ne} beklenen biçimde değil: başlık satırı bulunamadı. Beklenen sütunlar: {beklenen}.",
                              alanlar={"eksik_sutunlar": [a.gorunen for a in alanlar if a.zorunlu]}, kod="baslik_yok")
    raise DogrulamaHatasi(f"Bu {ne} beklenen biçimde değil: şu sütunlar bulunamadı: {', '.join(en_iyi.eksik_zorunlu)} "
                          f"(başlık satırı {en_iyi.satir} sayıldı).",
                          alanlar={"eksik_sutunlar": en_iyi.eksik_zorunlu, "baslik_satiri": en_iyi.satir}, kod="eksik_sutun")


def baslik_tekrari_mi(hucreler, baslik_hucreleri, sutun: dict[str, int]) -> bool:
    """Veri satırı aslında başlık satırının tekrarı mı? (çok sayfalı dökümlerde başlık araya yeniden girer; veri sayılmaz, atlanır)
    Eşlenen her sütunda hücre, başlıktaki hücreyle aynı adı taşıyorsa True."""
    hucreler, baslik_hucreleri = list(hucreler or ()), list(baslik_hucreleri or ())
    yerler = [i for i in sutun.values() if i is not None]
    if not yerler:
        return False
    return all(i < len(hucreler) and i < len(baslik_hucreleri) and baslik_anahtari(hucreler[i])
               and baslik_anahtari(hucreler[i]) == baslik_anahtari(baslik_hucreleri[i]) for i in yerler)


# --- Kayıtlı eşleme: kullanıcının elle yaptığı ve kaydettiği sütun eşlemesi ------------------------------------------
# Bu modül veritabanı bilmez. Kayıtlar istek başında bir bağlam değişkenine konur (bkz. servisler/dosya_eslemesi.baglam_kur);
# değişken boşsa (testler, betikler) davranış kayıtlı eşleme yokmuş gibidir. Kayıtta YALNIZ başlık adları vardır, hücre değeri yoktur.

@dataclass(frozen=True)
class KayitliEsleme:
    okuyucu: str                    # okuyucu kimliği (ör. "satin_alma", "smm:sayim")
    harita: dict                    # alan adı → başlığın normalize anahtarı (baslik_anahtari)
    kaydeden: str = ""
    tarih: date | None = None


# Aynı tabloyu okuyan okuyucular birbirinin kaydını kullanabilir (zorunlu alanları karşılıyorsa): fiyat listesi = satın alma listesi.
OKUYUCU_ESLERI: dict[str, tuple[str, ...]] = {"satin_alma": ("satin_alma", "fiyat_listesi"), "fiyat_listesi": ("fiyat_listesi", "satin_alma")}
_KAYITLI: contextvars.ContextVar = contextvars.ContextVar("excel_kayitli_eslemeler", default=None)


def kayitli_eslemeleri_ayarla(kaynak) -> list:
    """`kaynak`: KayitliEsleme listesi, listeyi döndüren (tembel) çağrılabilir ya da None. Dönen kutu ile sonradan boşaltılabilir
    (`kutu[0] = None`). Çağrılabilir yalnız gerçekten gerekince (adla tam eşleşme olmayınca) BİR kez çağrılır."""
    kutu = [kaynak]
    _KAYITLI.set(kutu)
    return kutu


def kayitli_eslemeler() -> list[KayitliEsleme]:
    kutu = _KAYITLI.get()
    if not kutu or kutu[0] is None:
        return []
    if callable(kutu[0]):
        kutu[0] = list(kutu[0]() or [])
    return kutu[0]


def kayitli_eslestir(satirlar, alanlar: list[Alan], okuyucu: str | None, ilk_n: int = 30, esler: bool = True) -> Eslesme | None:
    """Kullanıcının `okuyucu` için kaydettiği eşlemelerden biri bu dosyaya uyuyorsa eşleşmeyi, uymuyorsa None döner.
    Uyma koşulu: kayıttaki TÜM başlıklar aday başlık satırında var ve adla tam eşleşen sütunlarla birlikte bütün zorunlu alanlar
    karşılanıyor. Adla tam eşleşen alan her zaman kazanır (kayıt o alanı ya da o sütunu değiştirmez). Kayıtla okunan her sütun
    `Eslesme.tahminler`e not düşer; hiçbir eşleme sessiz yapılmaz. `esler=False`: yalnız tam bu okuyucunun kayıtları."""
    if not okuyucu:
        return None
    gecerli = OKUYUCU_ESLERI.get(okuyucu, (okuyucu,)) if esler else (okuyucu,)
    kayitlar = [k for k in kayitli_eslemeler() if k.okuyucu in gecerli and k.harita]
    if not kayitlar:
        return None
    kayitlar.sort(key=lambda k: k.okuyucu != okuyucu)   # önce okuyucunun kendi kaydı (sıralama kararlı: yeni kayıt önce kalır)
    alan = {a.ad: a for a in alanlar}
    en_iyi: Eslesme | None = None
    for i, hucreler in enumerate(satirlar, start=1):
        if i > ilk_n:
            break
        hucreler = list(hucreler or ())
        yer: dict[str, int] = {}
        for j, h in enumerate(hucreler):
            k = baslik_anahtari(h)
            if k:
                yer.setdefault(k, j)
        for kayit in kayitlar:
            if not all(v in yer for v in kayit.harita.values()):
                continue
            e = sutunlari_eslestir(hucreler, alanlar, i)
            dolu = set(e.sutun.values())
            notlar = []
            for ad, anahtar in kayit.harita.items():
                a, j = alan.get(ad), yer[anahtar]
                if a is None or ad in e.sutun or j in dolu:
                    continue   # bu okuyucuda olmayan alan; adla tam eşleşen alan / sütun kazanır
                e.sutun[ad] = j
                dolu.add(j)
                kim = f"kaydeden: {kayit.kaydeden}" + (f", {kayit.tarih.strftime('%d.%m.%Y')}" if kayit.tarih else "")
                notlar.append(f"'{str(hucreler[j]).strip()}' sütunu kayıtlı eşlemeyle okundu → {a.gorunen} ({kim}).")
            if not notlar or any(a.zorunlu and a.ad not in e.sutun for a in alanlar):
                continue
            e.eksik_zorunlu = []
            e.eksik_istege_bagli = [a.gorunen for a in alanlar if not a.zorunlu and a.ad not in e.sutun]
            e.tahminler = notlar
            if en_iyi is None or len(notlar) > len(en_iyi.tahminler):   # en çok sütunu açıklayan kayıt
                en_iyi = e
    return en_iyi


# --- Akıllı eşleme: sütunu adının benzerliğinden ve içeriğinden tanıma ---------------------------------------------
# Kural: tahmin yalnız aday TEK ve açık farkla öndeyse yapılır; kararsızlıkta tahmin edilmez (hata mesajı adayları söyler).
# Tahminle tanınan her sütun kullanıcıya uyarı olarak gösterilir; hiçbir eşleme sessiz yapılmaz.

ORNEK_SATIR = 40            # içerik analizi için başlığın altından bakılan satır sayısı
AD_ESIGI = 0.78             # ad benzerliği bu değerin üstündeyse (ve tür uyuyorsa) sütun adından tanınır
AD_FARKI = 0.08             # en iyi adayın ikinciden en az bu kadar önde olması gerekir
ICERIK_ESIGI = 0.9          # yalnız içerikten tanıma: sütundaki değerlerin en az bu oranı türe uymalı
ICERIK_EN_AZ_SATIR = 3      # yalnız içerikten tanıma için gereken en az veri satırı
_TARIH_METNI = re.compile(r"^(\d{1,2}[./-]\d{1,2}[./-](\d{4}|\d{2})|\d{4}-\d{1,2}-\d{1,2})$")
_PARA = {"tl", "try", "usd", "eur", "gbp", "chf", "rub", "zar", "ytl"}
_BIRIM = {"ad", "adet", "kg", "gr", "g", "lt", "l", "ml", "mt", "m", "koli", "pk", "paket", "ton", "kutu", "cm", "m2", "m3"}
_TUR_IPUCU = (   # (tür, alan adında / görünen adında aranan parçalar) — sıra önemli: özgül olan önce
    ("para", ("parabirimi", "doviz", "pbr")), ("tarih", ("tarih",)), ("yil", ("yil",)),
    ("sayi", ("birimfiyat", "birimmaliyet")), ("birim", ("birim",)),
    ("sayi", ("fiyat", "tutar", "miktar", "adet", "bakiye", "maliyet", "kapasite", "sure", "uretim", "isci", "borc", "alacak", "enflasyon",
              "toplam", "hedef", "oran")),
    ("kod", ("kod",)),
)
_KOD_ADLARI = ("malzeme", "hesap")   # adı yalnız bu olan alan da koddur ('Malzeme' = malzeme kodu)
_TAHMINLER: contextvars.ContextVar = contextvars.ContextVar("excel_tahminler", default=[])


_TAHMIN_YASAK: contextvars.ContextVar = contextvars.ContextVar("excel_tahmin_yasak", default=False)
_AKILLI_KULLANILDI: contextvars.ContextVar = contextvars.ContextVar("excel_akilli_kullanildi", default=False)


def tahmin_yasagi_ayarla(yasak: bool) -> None:
    """Yazan isteklerde True: akıllı tahminle (ad benzerliği / içerik) tanınan sütun kullanılmaz; kullanıcı önce sütunları onaylar
    (onay kayıtlı eşleme olur). Önizleme ve tanıma isteklerinde False: tahmin yapılır ve `tahminli` diye işaretlenir.
    Bkz. docs/12-03-2026-risksiz-yukleme-tasarim.md, kural 1."""
    _TAHMIN_YASAK.set(bool(yasak))


def tahmin_bildir(tahminler: list[str], alanlar: dict | None = None) -> None:
    """Bir okuyucu sütunu başlık adından değil tahminle (ad benzerliği, içerik ya da bilinen KONUM) okuduğunda çağırır.
    Yazan istekte 422 `tahmin_onayi` (hiçbir şey yazılmaz); önizleme ve tanımada istek `tahminli` diye işaretlenir."""
    if _TAHMIN_YASAK.get():
        raise DogrulamaHatasi("Bu dosyanın bazı sütunları tahminle tanındı: " + " ".join(tahminler) + " Yüklemeden önce "
                              "Dosya Yükle ekranında 'Sütunları onayla' ile eşlemeyi onaylayın.", alanlar, kod="tahmin_onayi")
    _AKILLI_KULLANILDI.set(True)


def akilli_tahmin_var_mi() -> bool:
    """Bu istekte akıllı tahmin kullanıldı mı; okununca sıfırlanır (önizleme özetindeki `tahminli`)."""
    v = _AKILLI_KULLANILDI.get()
    _AKILLI_KULLANILDI.set(False)
    return v


_OKUNMAYAN: contextvars.ContextVar = contextvars.ContextVar("excel_okunmayan_sutunlar", default=[])
OKUNMAYAN_AD_UZUNLUGU = 60


def okunmayan_sutunlar(baslik_hucreleri, kullanilan) -> list[str]:
    """Başlığı dolu olup okuyucunun kullanmadığı sütunların adları (dosyadaki sırayla, yinelenen ad bir kez). Yalnız başlık metni
    döner; sütunun verisi okunmaz. Bilgi notudur: onay istemez (risksiz yükleme, kural 4)."""
    kul = {i for i in kullanilan if i is not None}
    out: list[str] = []
    for i, h in enumerate(baslik_hucreleri or ()):
        ad = " ".join(str(h).split())[:OKUNMAYAN_AD_UZUNLUGU] if h is not None else ""
        if ad and i not in kul and ad not in out:
            out.append(ad)
    return out


def okunmayan_bildir(baslik_hucreleri, kullanilan) -> None:
    """Fiyat Çalışması okuyucuları başlığı bulunca çağırır; önizleme özeti `okunmayanlari_al()` ile alır (son okunan dosya geçerli)."""
    _OKUNMAYAN.set(okunmayan_sutunlar(baslik_hucreleri, kullanilan))


def okunmayanlari_al() -> list[str]:
    v = list(_OKUNMAYAN.get())
    _OKUNMAYAN.set([])
    return v


def tahminleri_al() -> list[str]:
    """Bu istek sırasında akıllı eşlemeyle tanınan sütunların uyarı metinleri; okununca sıfırlanır (önizleme uyarılarına eklenir)."""
    t = list(dict.fromkeys(_TAHMINLER.get()))
    _TAHMINLER.set([])
    return t


def alan_turu(a: Alan) -> str:
    if a.tur:
        return a.tur
    anahtarlar = [baslik_anahtari(a.gorunen), baslik_anahtari(a.ad)]
    if any(k in _KOD_ADLARI or k.endswith("kodu") or k.endswith("kod") for k in anahtarlar):
        return "kod"
    for tur, parcalar in _TUR_IPUCU:
        if any(p in k for k in anahtarlar for p in parcalar):
            return tur
    return "metin"


def _kisaltma_mi(kisa: str, uzun: str) -> bool:
    """'mlzmkd' ile 'malzemekodu': aynı harfle başlar ve kısa olanın harfleri uzun olanda sırayla geçer."""
    if len(kisa) < 3 or len(kisa) >= len(uzun) or kisa[0] != uzun[0]:
        return False
    it = iter(uzun)
    return all(c in it for c in kisa)


def ad_benzerligi(baslik, a: Alan) -> float:
    """Başlık hücresinin alanın bilinen adlarına benzerliği (0-1): yazım hatası ve kısaltma dahil."""
    k = baslik_anahtari(baslik)
    if not k:
        return 0.0
    en = 0.0
    for ad in a.adlar:   # iç ad (a.ad) bilerek katılmaz: 'kod', 'ad' gibi kısa iç adlar her dosyada rastgele eşleşir
        h = baslik_anahtari(ad)
        if not h:
            continue
        if k == h:
            return 1.0
        oran = SequenceMatcher(None, k, h).ratio()
        if _kisaltma_mi(k, h) and len(k) * 2 >= len(h):
            oran = max(oran, 0.86)
        en = max(en, oran)
    return en


def _kod_gibi(v) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, float):
        return v.is_integer()
    if isinstance(v, int):
        return True
    s = str(v).strip()
    return 2 <= len(s) <= 40 and " " not in s and any(c.isdigit() for c in s) and all(c.isalnum() or c in "._-/" for c in s)


def _tarih_gibi(v) -> bool:
    """Tarih hücresi ya da GERÇEK bir tarih olan metin ('15.10.2026', '2026-10-15'). '99.10.001' gibi kodlar tarih değildir."""
    if isinstance(v, (datetime, date)):
        return True
    if not isinstance(v, str) or not _TARIH_METNI.match(v.strip()):
        return False
    parcalar = re.split(r"[./-]", v.strip())
    p = [int(x) for x in parcalar]
    if len(parcalar[0]) == 4:        # YYYY-AA-GG
        yil, ay, gun = p
    elif len(parcalar[2]) == 4:      # GG.AA.YYYY
        gun, ay, yil = p
    else:                            # GG.AA.YY
        gun, ay, yil = p[0], p[1], 2000 + p[2]
    try:
        return 1990 <= date(yil, ay, gun).year <= 2100
    except ValueError:
        return False


def _sayi_gibi(v) -> bool:
    if isinstance(v, (datetime, date)):
        return False
    d, hata = sayi_cevir(v)
    return d is not None and hata is None


def sutun_profili(degerler: list) -> dict[str, float]:
    """Sütundaki dolu değerlerin türlere uyma oranları (0-1); `n`: dolu değer sayısı, `essiz`: farklı değer oranı."""
    dolu = [v for v in degerler if v is not None and not (isinstance(v, str) and not v.strip())]
    n = len(dolu)
    if not n:
        return {"n": 0}

    def oran(f) -> float:
        return sum(1 for v in dolu if f(v)) / n

    kesirli = oran(lambda v: isinstance(v, float) and not v.is_integer())
    return {"n": n, "sayi": oran(_sayi_gibi), "tarih": oran(_tarih_gibi),
            "para": oran(lambda v: isinstance(v, str) and v.strip().lower() in _PARA),
            "birim": oran(lambda v: isinstance(v, str) and v.strip().lower() in _BIRIM),
            "yil": oran(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() and 1990 <= v <= 2100),
            "kod": oran(_kod_gibi) if kesirli == 0 else 0.0,
            "metin": oran(lambda v: isinstance(v, str) and not _kod_gibi(v)), "essiz": len({str(v).strip() for v in dolu}) / n}


def tur_uyumu(tur: str, p: dict[str, float]) -> float:
    if not p.get("n"):
        return 0.0
    if tur == "kod":   # kod sütunu: değerler kod gibidir, çoğunlukla tekrar etmez; para / birim / tarih sütunu değildir
        if max(p["para"], p["birim"], p["tarih"]) >= 0.5:
            return 0.0
        return p["kod"] * (1.0 if p["essiz"] >= 0.5 else 0.6)
    if tur == "sayi":
        return p["sayi"] if p["tarih"] < 0.5 else 0.0
    return p.get(tur, 0.0)


_OLCU_OLMAYAN_BASLIKLAR = frozenset({"yil", "ay", "donem", "hafta", "gun", "sira", "sirano", "no", "satir", "satirno", "id", "kdv", "kdvorani"})


def _olcu_degil(baslik, p: dict[str, float]) -> bool:
    """Sayı içeren ama miktar / tutar OLMADIĞI belli sütun: değerleri yıl (2026) ya da başlığı yıl, dönem, sıra no, KDV gibi bir ad.
    Böyle bir sütun yalnız içeriğinden bir miktar / tutar alanına bağlanmaz ('Yıl' sütunu stok adedi sanılmasın)."""
    return p.get("yil", 0.0) >= 0.5 or baslik_anahtari(baslik) in _OLCU_OLMAYAN_BASLIKLAR


def akilli_eslestir(satirlar: list[list], alanlar: list[Alan], ilk_n: int = 30) -> tuple[Eslesme | None, str]:
    """Adla tam eşleşmeyen dosyada sütunları tanımayı dener. Dönüş: (eşleşme ya da None, kararsızlıkta aday açıklaması)."""
    en_iyi: tuple[int, Eslesme] | None = None
    aday_metni = ""
    for i, hucreler in enumerate(satirlar[:ilk_n], start=1):
        dolu = [h for h in hucreler if h is not None and str(h).strip()]
        if len(dolu) < 2 or not all(isinstance(h, str) for h in dolu):
            continue   # başlık satırı en az iki metin hücresinden oluşur
        veri = [r for r in satirlar[i:i + ORNEK_SATIR] if any(x is not None and str(x).strip() for x in r)]
        if not veri:
            continue
        e = sutunlari_eslestir(hucreler, alanlar, i)
        profil = {j: sutun_profili([r[j] if j < len(r) else None for r in veri]) for j in range(len(hucreler))}
        bos = [j for j in range(len(hucreler)) if j not in e.sutun.values() and profil[j].get("n")]
        eksik = [a for a in alanlar if a.ad not in e.sutun]
        tahminler, adaylar = [], []
        # 1) adın benzerliği (tür uyumu şart): zorunlu alanlar önce
        for a in sorted(eksik, key=lambda a: not a.zorunlu):
            tur = alan_turu(a)
            puanlar = sorted(((ad_benzerligi(hucreler[j], a), j) for j in bos if tur == "metin" or tur_uyumu(tur, profil[j]) >= 0.6), reverse=True)
            if not puanlar or puanlar[0][0] < AD_ESIGI or (len(puanlar) > 1 and puanlar[0][0] - puanlar[1][0] < AD_FARKI):
                continue
            puan, j = puanlar[0]
            if max((ad_benzerligi(hucreler[j], b) for b in eksik if b is not a and b.ad not in e.sutun), default=0.0) >= puan:
                continue   # bu sütun başka bir eksik alana en az bu kadar benziyor: kararsız
            e.sutun[a.ad] = j
            bos.remove(j)
            tahminler.append(f"'{str(hucreler[j]).strip()}' sütunu adının benzerliğinden tanındı → {a.gorunen}. Önizlemeyi kontrol edin.")
        # 2) yalnız içerik: o türde eksik TEK zorunlu alan ve o türe uyan TEK boş sütun varsa
        eksik_z = [a for a in alanlar if a.ad not in e.sutun and a.zorunlu]
        for a in list(eksik_z):
            tur = alan_turu(a)
            if tur == "metin":
                continue
            if len(veri) < ICERIK_EN_AZ_SATIR:
                continue   # bir iki satırdan içerik çıkarımı yapılmaz
            aday = [j for j in bos if not (tur == "sayi" and _olcu_degil(hucreler[j], profil[j]))]
            uyan = [j for j in aday if tur_uyumu(tur, profil[j]) >= ICERIK_ESIGI]
            diger = [j for j in aday if j not in uyan and tur_uyumu(tur, profil[j]) >= 0.6]
            ayni_turde = sum(1 for b in eksik_z if alan_turu(b) == tur)
            if ayni_turde != 1:   # aynı türde birden çok eksik alan (ör. miktar ve tutar): hangisi hangisi bilinemez
                if uyan or diger:
                    adaylar.append(f"{a.gorunen}: " + ", ".join(f"'{str(hucreler[j]).strip()}'" for j in (uyan + diger)[:4]))
                continue
            if len(uyan) == 1 and not diger:
                j = uyan[0]
                e.sutun[a.ad] = j
                bos.remove(j)
                eksik_z.remove(a)
                tahminler.append(f"'{str(hucreler[j]).strip()}' sütunu içeriğinden tanındı → {a.gorunen}. Önizlemeyi kontrol edin.")
            elif len(uyan) + len(diger) > 1:
                adaylar.append(f"{a.gorunen}: " + ", ".join(f"'{str(hucreler[j]).strip()}'" for j in (uyan + diger)[:4]))
        e.eksik_zorunlu = [a.gorunen for a in alanlar if a.zorunlu and a.ad not in e.sutun]
        e.eksik_istege_bagli = [a.gorunen for a in alanlar if not a.zorunlu and a.ad not in e.sutun]
        e.tahminler = tahminler
        if not e.eksik_zorunlu:
            if en_iyi is None or len(tahminler) < en_iyi[0]:   # en az tahminle tamamlanan satır başlıktır
                en_iyi = (len(tahminler), e)
        elif adaylar and not aday_metni:
            aday_metni = "Hangi sütun olduğu içerikten kesinleşemedi; adaylar — " + "; ".join(adaylar) + "."
    return (en_iyi[1] if en_iyi else None), aday_metni


# --- Sayı ----------------------------------------------------------------------------------------------------------

def sayi_cevir(v, alan: str = "değer") -> tuple[Decimal | None, str | None]:
    """Hücreyi Decimal'e çevirir. Boş hücre → (None, None). Metin sayılar ('1.234,56', '%17', '17 TL') çevrilir.
    Çevrilemeyen hücre 0 SAYILMAZ: (None, hata metni) döner; çağıran satırı 'sorunlu' listeler."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, None
    if isinstance(v, str):
        temiz = v.strip().replace(" ", "").replace("%", "")
        for ek in ("TL", "TRY", "USD", "EUR", "₺", "$", "€"):
            temiz = temiz.replace(ek, "")
        v = temiz.strip()
    try:
        d = _sayi(v)
    except BelirsizSayi:
        return None, f"{alan}: '{v}' belirsiz sayı (binlik ayırıcıyı kaldırın ya da ondalık için virgül kullanın)"
    if d is None:
        return None, f"{alan}: '{v}' sayıya çevrilemedi"
    return d, None


# --- Şablon kimliği ------------------------------------------------------------------------------------------------

KIMLIK_SAYFASI = "_sablon"   # gizli sayfa: A1 kimlik, A2 sürüm

# Kimlik → kullanıcıya gösterilen ad. Yeni şablon eklenirse buraya bir satır eklenir.
SABLONLAR: dict[str, str] = {
    "satin_alma_fiyat_listesi": "satın alma fiyat listesi",
    "malzeme_fiyat_listesi": "malzeme fiyat listesi",
    "uretim_adetleri": "üretim adetleri",
    "gider_dagitim": "gider dağıtım",
    "urun_recetesi": "ürün reçetesi",
    "stokta_kalan": "stokta kalan",
    "satis_gecmisi": "satış geçmişi",
    "liste_fiyatlari": "liste fiyatları",
    "canias_urun_agaci": "Canias ürün ağacı",
    "smm_alim_satis": "SMM alım-satış",
    "smm_iadeler": "SMM iadeler",
    "smm_uretim": "SMM üretim",
    "smm_sayim": "SMM sayım",
    "smm_sahit_numune": "SMM şahit numune",
    "smm_gider_mizani": "SMM gider mizanı",
    "smm_stok_mizani": "SMM stok mizanı",
}


def sablon_kimligi_yaz(wb: Workbook, kimlik: str, surum: int = 1) -> None:
    """Şablon üretirken çağrılır: gizli `_sablon` sayfası en sona eklenir (okuyucuların ilk sayfası değişmez)."""
    assert kimlik in SABLONLAR, kimlik
    ws = wb[KIMLIK_SAYFASI] if KIMLIK_SAYFASI in wb.sheetnames else wb.create_sheet(KIMLIK_SAYFASI)
    ws["A1"], ws["A2"] = kimlik, surum
    ws.sheet_state = "hidden"


def sablon_kimligi_oku(wb: Workbook) -> tuple[str, int] | None:
    if KIMLIK_SAYFASI not in wb.sheetnames:
        return None
    ws = wb[KIMLIK_SAYFASI]
    kimlik, surum = ws["A1"].value, ws["A2"].value
    if not isinstance(kimlik, str) or not kimlik:
        return None
    try:
        return kimlik, int(surum or 1)
    except (TypeError, ValueError):
        return kimlik, 1


def sablon_denetle(wb: Workbook, beklenen: str | tuple[str, ...]) -> None:
    """Dosyada başka bir ekranın şablon kimliği varsa anlaşılır hatayla reddeder. Kimliksiz dosya serbest
    (kullanıcının kendi Excel'i ya da Canias çıktısı olabilir; o durumda başlık denetimi devreye girer)."""
    beklenenler = (beklenen,) if isinstance(beklenen, str) else beklenen
    k = sablon_kimligi_oku(wb)
    if k is None or k[0] in beklenenler:
        return
    gelen = SABLONLAR.get(k[0], k[0])
    burasi = SABLONLAR.get(beklenenler[0], beklenenler[0])
    raise DogrulamaHatasi(f"Bu dosya {gelen} şablonu; burası {burasi} yüklemesi. Doğru dosyayı seçtiğinizden emin olun.",
                          alanlar={"gelen_sablon": k[0], "beklenen_sablon": beklenenler[0]}, kod="yanlis_sablon")


# --- Sessiz silmeye karşı ------------------------------------------------------------------------------------------

SATIR_KAYBI_ESIGI = Decimal("0.5")   # yeni satır sayısı mevcudun yarısından azsa onay istenir


def satir_kaybi_denetle(mevcut: int, yeni: int, onay: bool, ne: str = "satır") -> None:
    """0 satır → her zaman red. Mevcut veri varken yeni dosya belirgin biçimde azsa ve `onay` yoksa 409
    (`kod="satir_kaybi_onayi"`); arayüz "N kalem silinecek, emin misiniz?" sorar ve `onay=true` ile yeniden gönderir."""
    if yeni <= 0:
        raise DogrulamaHatasi(f"Dosyada okunabilen {ne} yok; mevcut veri değiştirilmedi. Doğru sayfayı ve dosyayı seçtiğinizden emin olun.",
                              kod="bos_dosya")
    if onay or mevcut <= 0:
        return
    if Decimal(yeni) < Decimal(mevcut) * SATIR_KAYBI_ESIGI:
        raise CatismaHatasi(f"Yeni dosyada {yeni} {ne} var, mevcut veride {mevcut}. Yüklerseniz {mevcut - yeni} {ne} silinecek. Emin misiniz?",
                            alanlar={"mevcut": mevcut, "yeni": yeni, "silinecek": mevcut - yeni}, kod="satir_kaybi_onayi")


def sorunlu_onayi_denetle(sorunlu: list, onay: bool) -> None:
    """Okunamayan (atlanacak) satırı olan dosya açık onay olmadan yazılmaz: 409 `sorunlu_satir_onayi`. Arayüz satırları gösterip
    "Bu N satır olmadan yükle" diye sorar ve `sorunlu_onay=true` ile yeniden gönderir (risksiz yükleme, kural 2)."""
    if sorunlu and not onay:
        n = len(sorunlu)
        raise CatismaHatasi(f"Dosyada {n} satır okunamadı. Yüklerseniz bu satırlar yazılmaz ve veri eksik girer. "
                            "Dosyayı düzeltin ya da bu satırlar olmadan yüklemeyi açıkça onaylayın.",
                            alanlar={"sorunlu": n}, kod="sorunlu_satir_onayi")
