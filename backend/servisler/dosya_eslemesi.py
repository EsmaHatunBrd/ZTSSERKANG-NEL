"""Kullanıcının elle yaptığı sütun eşlemesi: öneri (hiçbir şey yazmaz), kaydetme, listeleme, silme ve isteğe bağlama.

Akış: başlığı tanınmayan dosyada arayüz `oner` ile sütunları (başlık + birkaç örnek değer) ve okuyucunun beklediği alanları alır;
kullanıcı "şu sütun fiyattır" der; `kaydet` eşlemeyi saklar. Aynı başlıklarla gelen dosya bundan sonra ortak eşleştiricide
(`excel_ortak.baslik_satirini_bul` → `kayitli_eslestir`) sormadan okunur ve önizleme uyarısında "kayıtlı eşlemeyle okundu" notu düşer.

KVKK: veritabanına ve değişiklik günlüğüne YALNIZ okuyucu kimliği ve başlık adları yazılır. Örnek hücre değerleri yalnız `oner`
yanıtında (kullanıcının kendi dosyası, ekranda gösterilmek üzere) döner; hiçbir yere kaydedilmez, günlüğe yazılmaz.

Kapsam: başlık adlarıyla okunan düz tablolar. Yapısal / imzayla tanınan dosyalar (BOMT05 ürün ağacı, Canias alım / satış / stok
raporları), sabit hücre düzenli şablonlar (gider dağıtım, ürün reçetesi) ve tüm kitaplar eşleme listesinde yer almaz."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from ..depo import modeller as m
from . import dosya_tanima as dt
from . import excel_ortak as eo
from . import smm_excel_okuyucu as sx
from .excel_ortak import Alan, baslik_anahtari
from .hatalar import BulunamadiHatasi, DogrulamaHatasi

ORNEK_SAYISI = 3            # sütun başına gösterilen örnek değer
ORNEK_UZUNLUGU = 40         # örnek değerin en çok karakteri
BASLIK_UZUNLUGU = 200       # kaydedilen başlık metninin en çok karakteri
CSV_OKUYUCULARI = ("satis_gecmisi", "liste_fiyatlari")   # bu ekranlar CSV de kabul eder
TABLO = "dosya_eslemesi"


@dataclass(frozen=True)
class Okuyucu:
    kimlik: str
    ad: str
    ekran: str
    ekran_adi: str
    alanlar: tuple[Alan, ...]
    sayfalar: tuple[str, ...]       # aranan sayfa adları; yoksa ilk veri sayfası


def okuyucular() -> dict[str, Okuyucu]:
    """Eşleme yapılabilecek okuyucular (kimlik → tanım). Kaynak: toplu yükleme tanımasının düz tablo adayları + malzeme fiyat listesi."""
    from . import import_servisi as imp
    from .smm_veri_servisi import KAYNAKLAR
    out: dict[str, Okuyucu] = {}
    for tur, ad, ekran, kaynak, alanlar, sayfalar, kimlik in dt._duz_tablo_adaylari():
        ekran_adi = dt.EKRANLAR[ekran][0]
        if kimlik == "smm:mizan":
            ad, ekran_adi = "SMM · Mizan (gider / stok)", f"{ekran_adi} › Gider mizanı / Stok mizanı"
        elif kaynak:
            ekran_adi = f"{ekran_adi} › {KAYNAKLAR[kaynak]['ad']}"
        out[kimlik] = Okuyucu(kimlik, ad, ekran, ekran_adi, tuple(alanlar), tuple(sayfalar))
    sa = out["satin_alma"]
    out["fiyat_listesi"] = Okuyucu("fiyat_listesi", "Malzeme fiyat listesi", "malzeme_fiyatlari", dt.EKRANLAR["malzeme_fiyatlari"][0],
                                   tuple(imp.salma_alanlari(False)), sa.sayfalar)
    return out


def okuyucu_getir(kimlik: str) -> Okuyucu:
    o = okuyucular().get(kimlik or "")
    if o is None:
        raise DogrulamaHatasi("Bu dosya türü için sütun eşlemesi yapılamıyor.", {"okuyucu": str(kimlik)[:60], "gecerli": list(okuyucular())},
                              kod="bilinmeyen_okuyucu")
    return o


def _alan_cikis(a: Alan) -> dict:
    return {"ad": a.ad, "gorunen": a.gorunen, "zorunlu": a.zorunlu, "tur": eo.alan_turu(a)}


def okuyucu_listesi() -> list[dict]:
    return [{"kimlik": o.kimlik, "ad": o.ad, "ekran": o.ekran, "ekran_adi": o.ekran_adi, "alanlar": [_alan_cikis(a) for a in o.alanlar]}
            for o in okuyucular().values()]


# ---------------------------------------------------------------- isteğe bağlama (ortak eşleştirici buradan okur)
def _yerel_tarih(z: datetime | None) -> date | None:
    """Veritabanındaki zaman UTC'dir (SQLite saat dilimi tutmaz); nota sunucunun yerel günü yazılır."""
    return None if z is None else z.replace(tzinfo=timezone.utc).astimezone().date()


def kayitlari_yukle(s: Session) -> list[eo.KayitliEsleme]:
    """Tüm kayıtlı eşlemeler, en yeni önce. Tablo küçüktür (onlarca satır). Tablo henüz yoksa (çok eski veritabanı) boş liste."""
    try:
        with s.no_autoflush:
            kayitlar = s.scalars(select(m.DosyaEslemesi).order_by(m.DosyaEslemesi.id.desc())).all()
    except OperationalError:
        return []
    return [eo.KayitliEsleme(k.okuyucu, dict(k.harita or {}), k.olusturan, _yerel_tarih(k.guncelleme_zamani or k.olusturma_zamani))
            for k in kayitlar]


def baglam_kur(s: Session) -> list:
    """İstek başında çağrılır: kayıtlar TEMBEL yüklenir (yalnız bir dosyanın başlıkları adla tam eşleşmediğinde, istek başına bir sorgu)."""
    return eo.kayitli_eslemeleri_ayarla(lambda: kayitlari_yukle(s))


# ---------------------------------------------------------------- öneri
def _tablo_oku(icerik: bytes, dosya_adi: str, o: Okuyucu) -> tuple[str | None, list[list]]:
    """(sayfa adı, ilk satırlar). Yalnız başlık araması ve örnekler için gereken kadar satır okunur."""
    n = dt.BASLIK_ARAMA + eo.ORNEK_SATIR
    if not icerik:
        raise DogrulamaHatasi("Dosya boş (0 bayt). Doğru dosyayı seçtiğinizden emin olun; dosya Excel'de açıksa kaydedip kapatın.",
                              kod="bos_dosya")
    ad = (dosya_adi or "").lower()
    if ad.endswith(".csv") or not (ad.endswith((".xlsx", ".xlsm")) or icerik.startswith(b"PK")):
        if o.kimlik not in CSV_OKUYUCULARI or not ad.endswith(".csv"):
            raise DogrulamaHatasi("Yalnız .xlsx dosyalarında sütun eşlenebilir (.xls ya da .csv ise Excel'de .xlsx olarak kaydedip yeniden deneyin).",
                                  kod="gecersiz_dosya")
        if len(icerik) > dt.MAKS_BAYT:
            raise DogrulamaHatasi(f"Dosya {dt.MAKS_BAYT // (1024 * 1024)} MB'den büyük.")
        try:
            metin = icerik.decode("utf-8-sig")
        except UnicodeDecodeError:
            metin = icerik.decode("cp1254", errors="replace")
        ilk = (metin.splitlines() or [""])[0]
        ayirac = ";" if ilk.count(";") >= ilk.count(",") and ";" in ilk else ","
        return None, [list(r) for _, r in zip(range(n), csv.reader(io.StringIO(metin), delimiter=ayirac))]
    wb = sx.calisma_kitabi(icerik, dt.MAKS_BAYT)
    try:
        sayfa = sx.adli_sayfa(wb, o.sayfalar) if o.sayfalar else None
        if sayfa is None:
            veri = sx.veri_sayfalari(wb)
            if not veri:
                raise DogrulamaHatasi("Dosyada okunabilir sayfa yok.", kod="tablo_yok")
            sayfa = veri[0]
        return sayfa, [list(r) for r in wb[sayfa].iter_rows(max_row=n, values_only=True)]
    finally:
        wb.close()


def _dolu(v) -> bool:
    return v is not None and bool(str(v).strip())


def en_cok_metinli_satir(satirlar: list[list], ilk_n: int = dt.BASLIK_ARAMA) -> int | None:
    """Başlık adayı: ilk `ilk_n` satırda en çok metin hücresi olan satır (1 tabanlı; eşitlikte üstteki). En az iki metin hücresi gerekir."""
    en, yer = 1, None
    for i, r in enumerate(satirlar[:ilk_n], start=1):
        n = sum(1 for h in r if isinstance(h, str) and h.strip())
        if n > en:
            en, yer = n, i
    return yer


def tablo_var_mi(satirlar: list[list]) -> bool:
    """Sayfada eşlenebilir bir tablo var mı: başlık adayı satır ve altında en az bir dolu satır."""
    h = en_cok_metinli_satir(satirlar)
    return h is not None and any(any(_dolu(x) for x in r) for r in satirlar[h:])


def _baslik_satiri(satirlar: list[list], o: Okuyucu) -> int:
    alanlar = list(o.alanlar)
    try:
        return eo.baslik_satirini_bul(satirlar, alanlar).satir
    except DogrulamaHatasi:
        pass
    e = eo.kayitli_eslestir(satirlar, alanlar, o.kimlik)
    if e is None:
        e, _ = eo.akilli_eslestir(satirlar, alanlar)
    if e is not None:
        return e.satir
    h = en_cok_metinli_satir(satirlar)
    if h is None:
        raise DogrulamaHatasi("Bu sayfada başlık satırı olabilecek bir satır bulunamadı (ilk 30 satırda en az iki metin hücresi olan satır yok).",
                              kod="tablo_yok")
    return h


def _ornek(v) -> str:
    if isinstance(v, (datetime, date)):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()[:ORNEK_UZUNLUGU]


def _tur_tahmini(p: dict) -> str | None:
    if not p.get("n"):
        return None
    for tur in ("tarih", "para", "birim"):
        if p[tur] >= 0.6:
            return tur
    if p["kod"] >= 0.6 and p["kod"] > p["sayi"]:
        return "kod"
    if p["sayi"] >= 0.6:
        return "sayi"
    return "kod" if p["kod"] >= 0.6 else "metin"


def _bilinen_konumlar(okuyucu: str, oneri: dict[str, tuple[int, str]]) -> dict[str, int]:
    """Okuyucunun 'bilinen yer' düzeni (alan → sütun sırası): SMM Excel sayfa düzeni ya da üretim adetlerinin klasik düzeni. Yalnız
    düzenin dayanağı (kod sütunu, üretimde ayrıca hedef) adıyla o yerde bulunmuşsa geçerlidir; değilse boş."""
    yer = {ad: j for ad, (j, _) in oneri.items()}
    if okuyucu == "uretim_adetleri":
        from .aktarim_servisi import _URETIM_KLASIK
        return dict(_URETIM_KLASIK) if yer.get("urun_kodu") == 0 and yer.get("hedef_uretim") == 6 else {}
    if okuyucu.startswith("smm:"):
        from .smm_veri_servisi import TANIMLAR
        t = next((t for t in TANIMLAR.values() if t.okuyucu == okuyucu and t.yedek_konum), None)
        if t is not None and (kod := t.sutun(t.kod)).konum is not None and yer.get(kod.ad) == kod.konum:
            return {s.ad: s.konum for s in t.sutunlar if s.konum is not None}
    return {}


def oner(icerik: bytes, dosya_adi: str, okuyucu: str, baslik_satiri: int | None = None) -> dict:
    """Dosyanın sütunları (başlık, örnek değerler, tür tahmini) ve okuyucunun alanları için önerilen sütunlar. Hiçbir şey yazmaz."""
    o = okuyucu_getir(okuyucu)
    alanlar = list(o.alanlar)
    sayfa, satirlar = _tablo_oku(icerik, dosya_adi, o)
    if baslik_satiri is None:
        h = _baslik_satiri(satirlar, o)
    elif not 1 <= baslik_satiri <= len(satirlar):
        raise DogrulamaHatasi(f"Başlık satırı 1 ile {max(len(satirlar), 1)} arasında olmalı.", {"baslik_satiri": baslik_satiri}, kod="baslik_satiri")
    else:
        h = baslik_satiri
    hucreler = satirlar[h - 1]
    veri = [r for r in satirlar[h:h + eo.ORNEK_SATIR] if any(_dolu(x) for x in r)]
    profil = {j: eo.sutun_profili([r[j] if j < len(r) else None for r in veri]) for j in range(len(hucreler))}
    sutunlar = []
    for j, b in enumerate(hucreler):
        if not baslik_anahtari(b):
            continue   # başlıksız sütun eşlenemez (eşleme başlık adıyla hatırlanır)
        ornekler = [_ornek(r[j]) for r in veri if j < len(r) and _dolu(r[j])][:ORNEK_SAYISI]
        sutunlar.append({"sira": j, "baslik": str(b).strip()[:BASLIK_UZUNLUGU], "anahtar": baslik_anahtari(b), "ornekler": ornekler,
                         "tur_tahmini": _tur_tahmini(profil[j])})
    # öneriler: adla tam eşleşme > kayıtlı eşleme > akıllı eşleme (ad benzerliği / içerik)
    oneri: dict[str, tuple[int, str]] = {ad: (j, "tam") for ad, j in eo.sutunlari_eslestir(hucreler, alanlar, h).sutun.items()}
    kayitli = eo.kayitli_eslestir([hucreler], alanlar, o.kimlik, 1)
    if kayitli is not None:
        for ad, j in kayitli.sutun.items():
            oneri.setdefault(ad, (j, "kayitli"))
    else:
        akilli, _ = eo.akilli_eslestir(satirlar[h - 1:], alanlar, 1)
        if akilli is not None:
            icerikten = " ".join(t for t in akilli.tahminler if "içeriğinden" in t)
            for a in alanlar:
                if a.ad in akilli.sutun and a.ad not in oneri:
                    oneri[a.ad] = (akilli.sutun[a.ad], "icerik" if f"→ {a.gorunen}." in icerikten else "benzer_ad")
        else:   # tamamlanamadı: yine de adı açıkça benzeyen sütunlar önerilir (kullanıcı onaylar; kendiliğinden uygulanmaz)
            bos = [s["sira"] for s in sutunlar if s["sira"] not in {j for j, _ in oneri.values()}]
            for a in sorted((a for a in alanlar if a.ad not in oneri), key=lambda a: not a.zorunlu):
                tur = eo.alan_turu(a)
                puanlar = sorted(((eo.ad_benzerligi(hucreler[j], a), j) for j in bos if tur == "metin" or eo.tur_uyumu(tur, profil[j]) >= 0.6),
                                 reverse=True)
                if puanlar and puanlar[0][0] >= eo.AD_ESIGI and (len(puanlar) == 1 or puanlar[0][0] - puanlar[1][0] >= eo.AD_FARKI):
                    oneri[a.ad] = (puanlar[0][1], "benzer_ad")
                    bos.remove(puanlar[0][1])
    # son olarak okuyucunun bilinen yer düzeni: önizlemenin konumdan okuduğu sütunlar pencerede seçili gelsin (kullanıcı kontrol edip onaylar)
    basliklilar = {s["sira"] for s in sutunlar}
    for ad, j in _bilinen_konumlar(o.kimlik, oneri).items():
        if ad not in oneri and j in basliklilar and j not in {x for x, _ in oneri.values()}:
            oneri[ad] = (j, "konum")
    return {"okuyucu": o.kimlik, "okuyucu_adi": o.ad, "sayfa": sayfa, "baslik_satiri": h, "sutunlar": sutunlar,
            "alanlar": [{**_alan_cikis(a), "onerilen_sira": oneri.get(a.ad, (None, None))[0], "oneri_nedeni": oneri.get(a.ad, (None, None))[1]}
                        for a in alanlar]}


# ---------------------------------------------------------------- kaydet / listele / sil
def _cikis(k: m.DosyaEslemesi, tanimlar: dict[str, Okuyucu] | None = None) -> dict:
    o = (tanimlar if tanimlar is not None else okuyucular()).get(k.okuyucu)
    gorunen = {a.ad: a.gorunen for a in o.alanlar} if o else {}
    return {"kimlik": k.id, "okuyucu": k.okuyucu, "okuyucu_adi": o.ad if o else k.okuyucu, "ekran_adi": o.ekran_adi if o else None,
            "basliklar": dict(k.basliklar or {}), "gorunen": {ad: gorunen.get(ad, ad) for ad in (k.basliklar or {})},
            "olusturan": k.olusturan, "tarih": k.guncelleme_zamani or k.olusturma_zamani}


def _gunluk(k: m.DosyaEslemesi) -> dict:
    """Değişiklik günlüğüne giden içerik: yalnız okuyucu ve başlık adları."""
    return {"okuyucu": k.okuyucu, "basliklar": dict(k.basliklar or {})}


def kaydet(s: Session, okuyucu: str, harita: dict[str, str], basliklar: list[str] | None = None, kullanici: str = "sistem") -> dict:
    """`harita`: alan adı → dosyadaki özgün başlık metni. `basliklar`: dosyanın başlık satırındaki tüm başlıklar (verilirse, zorunlu
    alanlardan haritada olmayanların adla tam eşleştiği buradan doğrulanır). Aynı okuyucu + başlık imzası varsa güncellenir.
    Adıyla zaten tanınan sütunlar kayda yazılmaz (ortak eşleştirici onları kendisi bulur)."""
    o = okuyucu_getir(okuyucu)
    alan = {a.ad: a for a in o.alanlar}
    if not harita:
        raise DogrulamaHatasi("En az bir sütun eşleyin.", kod="bos_esleme")
    gecersiz = [str(ad)[:60] for ad in harita if ad not in alan]
    if gecersiz:
        raise DogrulamaHatasi(f"{o.ad} için geçersiz alan: {', '.join(gecersiz)}.", {"gecersiz_alanlar": gecersiz, "gecerli": list(alan)},
                              kod="gecersiz_alan")
    metin = {ad: str(b or "").strip()[:BASLIK_UZUNLUGU] for ad, b in harita.items()}
    anahtar = {ad: baslik_anahtari(b) for ad, b in metin.items()}
    bos = [alan[ad].gorunen for ad, k in anahtar.items() if not k]
    if bos:
        raise DogrulamaHatasi(f"Şu alanlar için sütun başlığı boş: {', '.join(bos)}.", {"alanlar": bos}, kod="bos_baslik")
    gorulen: dict[str, str] = {}
    for ad, k in anahtar.items():
        if k in gorulen:
            raise DogrulamaHatasi(f"'{metin[ad]}' sütunu iki alana birden verilmiş: {alan[gorulen[k]].gorunen} ve {alan[ad].gorunen}. "
                                  "Bir sütun yalnız bir alana eşlenebilir.", {"baslik": metin[ad], "alanlar": [gorulen[k], ad]}, kod="ayni_baslik")
        gorulen[k] = ad
    kendi = {a.ad: {baslik_anahtari(x) for x in a.adlar} for a in o.alanlar}
    for ad, k in anahtar.items():   # başka bir alanın bilinen adını taşıyan sütun o alana aittir: adla tam eşleşme her zaman kazanır
        sahibi = next((b for b in o.alanlar if b.ad != ad and k in kendi[b.ad]), None)
        if sahibi is not None and k not in kendi[ad]:
            raise DogrulamaHatasi(f"'{metin[ad]}' sütunu adıyla zaten {sahibi.gorunen} olarak tanınıyor; {alan[ad].gorunen} alanına eşlenemez.",
                                  {"baslik": metin[ad], "alan": ad, "taninan_alan": sahibi.ad}, kod="tam_eslesme_cakismasi")
    dosyadaki = None if basliklar is None else {baslik_anahtari(b) for b in basliklar if baslik_anahtari(b)}
    if dosyadaki is not None:
        yok = [metin[ad] for ad, k in anahtar.items() if k not in dosyadaki]
        if yok:
            raise DogrulamaHatasi(f"Şu başlıklar dosyanın başlık satırında yok: {', '.join(yok)}.", {"basliklar": yok}, kod="baslik_yok")
    eksik = [a.gorunen for a in o.alanlar if a.zorunlu and a.ad not in anahtar and not (dosyadaki and kendi[a.ad] & dosyadaki)]
    if eksik:
        raise DogrulamaHatasi(f"Zorunlu alanlar eşlenmemiş: {', '.join(eksik)}.", {"eksik_alanlar": eksik}, kod="zorunlu_eksik")
    kalan = {ad: k for ad, k in anahtar.items() if k not in kendi[ad]}   # adıyla zaten tanınanlar kayda girmez
    if not kalan:
        raise DogrulamaHatasi("Bu sütunlar adlarıyla zaten tanınıyor; kaydedilecek eşleme yok.", kod="esleme_gerekmez")
    imza = "|".join(sorted(kalan.values()))
    gosterim = {ad: metin[ad] for ad in kalan}
    k = s.scalar(select(m.DosyaEslemesi).where(m.DosyaEslemesi.okuyucu == o.kimlik, m.DosyaEslemesi.baslik_imzasi == imza))
    if k is None:
        k = m.DosyaEslemesi(okuyucu=o.kimlik, baslik_imzasi=imza, harita=kalan, basliklar=gosterim, olusturan=kullanici)
        s.add(k)
        s.flush()
        s.add(m.DegisiklikKaydi(tablo=TABLO, kayit_id=k.id, islem="ekle", eski=None, yeni=_gunluk(k), kullanici=kullanici))
    else:
        eski = _gunluk(k)
        k.harita, k.basliklar, k.olusturan = kalan, gosterim, kullanici
        k.guncelleme_zamani = datetime.now(timezone.utc).replace(tzinfo=None)
        s.flush()
        s.add(m.DegisiklikKaydi(tablo=TABLO, kayit_id=k.id, islem="guncelle", eski=eski, yeni=_gunluk(k), kullanici=kullanici))
    s.flush()
    return _cikis(k)


def listele(s: Session) -> list[dict]:
    tanimlar = okuyucular()
    return [_cikis(k, tanimlar) for k in s.scalars(select(m.DosyaEslemesi).order_by(m.DosyaEslemesi.okuyucu, m.DosyaEslemesi.id.desc()))]


def sil(s: Session, kimlik: int, kullanici: str = "sistem") -> None:
    """Kayıt silinir; içeriği (okuyucu ve başlık adları) değişiklik günlüğünde kalır, gerekirse yeniden kaydedilebilir."""
    k = s.get(m.DosyaEslemesi, kimlik)
    if k is None:
        raise BulunamadiHatasi("Sütun eşlemesi bulunamadı (silinmiş olabilir).", {"kimlik": kimlik})
    s.add(m.DegisiklikKaydi(tablo=TABLO, kayit_id=k.id, islem="sil", eski=_gunluk(k), yeni=None, kullanici=kullanici))
    s.delete(k)
    s.flush()
