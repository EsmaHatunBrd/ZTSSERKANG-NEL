"""Canias ürün ağacından toplu reçete aktarımı (Veri Aktar › Ürün ağacından reçeteler): dosyadaki her satış mamulünün (`03.`) ağacı
yaprak malzemeye kadar açılır (patlatma), seçili çalışmanın aktif reçetesiyle karşılaştırılır (önizle) ve kullanıcının seçtiği ürünler
için yeni reçete versiyonu açılır (uygula). Dosya iki biçimde okunur (bkz. smm_recete_servisi.dosya_oku_bicimli).

Kurallar:
- Fiyat motoru her reçete satırını bağımsız fiyatlar (fiyat_motoru/malzeme.py: tutar = katsayı × fiyat × brüt); `dugum_tipi` ve `seviye`
  yalnız gösterimdir. Bu yüzden alt satırların miktarı MUTLAKTIR (mamulün 1 birimi başına): üstlerin fire dahil miktarları çarpılır.
- Ara mamul satırı (`dugum_tipi="ara_mamul"`) ürün sayfası aktarımındaki gibi fiyatsız yazılır: malzeme kartı olmadığı için 0 TL'dir,
  maliyeti alt satırlardan gelir. Ara mamul kodunun malzeme kartı VARSA (fiyatı girilirse maliyet iki kez sayılırdı) o satıra elle
  birim fiyat 0 yazılır ve önizlemede uyarılır.
- Fire: Canias'ta fireli miktar = miktar × (1 + f); motorda brüt = miktar ÷ (1 − f'). Çevrim f' = f ÷ (1 + f). Fire her satıra
  `fire_override` olarak yazılır (0 dahil): çalışmanın fire kuralları Canias miktarının üstüne ayrıca fire eklemesin.
- Var olan ürün kartına ve üretim bilgilerine dokunulmaz. Kartı olmayan ürün için kart kod + adla açılır; üretim bilgisi YAZILMAZ.
- Geri alma, ürün sayfası reçete aktarımıyla aynı yedek alanını ("recete") kullanır: son reçete yüklemesi hangisiyse o geri alınır.
"""
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..depo import modeller as m
from . import hesap_servisi, recete_servisi
from . import smm_recete_servisi as sr
from .hatalar import DogrulamaHatasi, liste_metni
from .yukleme_guvenligi import ozet as standart_ozet, sorunlu as sorunlu_satir, yedek_guncelle, yedekle

MAMUL_ONEKI = "03."        # aktarılan ürünler: satış mamulü (etiketli / kolili)
YARI_MAMUL_ONEKI = "02."   # dolum hattından çıkan yarı mamul (Üretim Adetleri eşleşmesi için bilgi olarak döner)
DERINLIK_SINIRI = 20        # ağaçta en çok 20 seviye; gerçek dökümde 8 seviyeden derin ağaçlar var (02.12.2026 denemesi)
VARSAYILAN_ALTERNATIF = sr.VARSAYILAN_ALTERNATIF
RECETE_KAYNAGI = "canias"
ORNEK_SATIR = 40           # yanıttaki `ornek` satır sınırı
ORNEK_KOD = 20             # uyarılarda / yanıtta örnek kod sınırı
AYRINTI_SATIR = 500
KOD_UZUNLUGU = 32
SIFIR, BIR = Decimal(0), Decimal(1)
BUTCE_UYARISI = "Canias reçetesi bütçe (Fiyat Çalışması) reçetesiyle aynı olmayabilir — doğrulanmalı."
KARSILASTIRILAN = ("malzeme_kodu", "miktar", "fire_override", "dugum_tipi", "seviye", "brut_miktar_elle", "birim_fiyat_elle", "zs_elle",
                   "para_birimi_elle")


class _AgacHatasi(Exception):
    """Ürünün ağacı kurulamadı (döngü, derinlik, geçersiz miktar / fire): ürün sorunlu listesine düşer, yazılmaz."""


def fire_cevir(f: Decimal) -> Decimal:
    """Canias fire oranı (miktar × (1 + f)) -> motor fire oranı (miktar ÷ (1 − f')): f' = f ÷ (1 + f)."""
    return SIFIR if not f else f / (BIR + f)


def _receteler(satirlar: list[dict]) -> tuple[dict[str, dict], int]:
    """Dosya satırları -> kod başına tek reçete (alternatif '00'; yoksa ilk alternatif). Dönüş: (reçeteler, çok alternatifli ürün sayısı)."""
    grup: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for x in satirlar:
        grup[x["ana_kod"]][x["alternatif"]].append(x)
    out, cok = {}, 0
    for kod, altlar in grup.items():
        alt = VARSAYILAN_ALTERNATIF if VARSAYILAN_ALTERNATIF in altlar else sorted(altlar)[0]
        cok += len(altlar) > 1
        out[kod] = {"ad": altlar[alt][0]["ana_ad"], "alternatif": alt, "satirlar": altlar[alt]}
    return out, cok


KENDINE_BAGLI = "__kendine_bagli__"   # bellek sözlüğünde: kendisini bileşen olarak içeren ara ürün kodları (uyarı için)


def _ac(kod: str, receteler: dict[str, dict], bellek: dict, yol: tuple[str, ...] = ()) -> list[tuple]:
    """`kod`un 1 birimi için açılmış ağaç: [(seviye, malzeme kodu, ad, birim, net miktar, Canias fire oranı, ara mamul mü)].
    Bileşenin dosyada kendi reçetesi varsa ara mamuldür: satırı yazılır, altına bileşenleri (seviye + 1) fire dahil miktarla çarpılarak
    açılır."""
    if kod in bellek:
        if isinstance(bellek[kod], _AgacHatasi):
            raise bellek[kod]
        return bellek[kod]
    if len(yol) >= DERINLIK_SINIRI:
        raise _AgacHatasi(f"Ürün ağacı {DERINLIK_SINIRI} seviyeden derin ({' → '.join(yol[:4])} …); yazılmadı")
    yol = yol + (kod,)
    out: list[tuple] = []
    try:
        for x in receteler[kod]["satirlar"]:
            mal, miktar, fire = x["malzeme_kod"], x["miktar"], x["fire_orani"] or SIFIR
            if miktar is None or miktar < 0:
                raise _AgacHatasi(f"{kod} / {mal}: miktar boş ya da eksi; ürün yazılmadı")
            if fire < 0:
                raise _AgacHatasi(f"{kod} / {mal}: fire oranı eksi; ürün yazılmadı")
            if len(mal) > KOD_UZUNLUGU:
                raise _AgacHatasi(f"{kod}: malzeme kodu {KOD_UZUNLUGU} karakterden uzun ({mal[:40]}); ürün yazılmadı")
            if mal == kod:
                # Ara ürün kendisini bileşen olarak içeriyor (Canias'ta aynı kodun stoku işlenip yine aynı kod elde ediliyor).
                # Açılacak alt ağaç yok: kendi stoku düz malzeme satırı olarak yazılır ve önizlemede uyarılır (doğrulanmalı).
                bellek.setdefault(KENDINE_BAGLI, set()).add(kod)
                out.append((0, mal, x["malzeme_ad"] or "", x["birim"], miktar, fire, False))
                continue
            if mal in yol:
                hata = _AgacHatasi(f"Ürün ağacında döngü var ({' → '.join(yol[yol.index(mal):] + (mal,))}); ürün yazılmadı")
                hata.dongu = True
                raise hata
            ara = mal in receteler
            out.append((0, mal, x["malzeme_ad"] or "", x["birim"], miktar, fire, ara))
            if ara:
                carpan = miktar * (BIR + fire)
                out += [(sv + 1, k, ad, birim, carpan * mk, f, a) for sv, k, ad, birim, mk, f, a in _ac(mal, receteler, bellek, yol)]
    except _AgacHatasi as e:
        if getattr(e, "dongu", False):   # döngü yoldan bağımsızdır; derinlik hatası çağrıldığı yere bağlı olduğundan saklanmaz
            bellek[kod] = e
        raise
    bellek[kod] = out
    return out


# ARA_MAMUL_FIYATI: ağacı açılmış ara mamul satırına HER ZAMAN elle fiyat 0 yazılır. Maliyeti altındaki satırlardan gelir; fiyat motoru
# her satırı bağımsız fiyatladığı için, bu kodun bugün ya da ileride bir malzeme kartı ve fiyatı olursa aynı malzeme iki kez
# maliyetlenirdi. Kural motora konamaz: mevcut Fiyat Çalışması kitabında altında satırları olan fiyatlı satırlar var ve Excel onları
# sayıyor (02.12.2026'da denendi, Excel paritesi bozuldu, geri alındı). Çok seviyeli ürün ağacı maliyetlemesinin yerleşik kuralı da
# budur: açılmış ara ürün ayrı kalem olarak maliyetlenmez.
def _recete_satirlari(agac: list[tuple]) -> list[dict]:
    """Açılmış ağaç -> recete_servisi.yeni_versiyon satır sözlükleri."""
    if agac and max(x[0] for x in agac) >= DERINLIK_SINIRI:
        raise _AgacHatasi(f"Ürün ağacı {DERINLIK_SINIRI} seviyeden derin; yazılmadı")
    return [{"malzeme_kodu": kod, "ad": (ad or "")[:200], "miktar": miktar, "birim": (birim or None) and birim[:8],
             "fire_override": fire_cevir(fire), "dugum_tipi": "ara_mamul" if ara else "yaprak", "seviye": sv,
             "brut_miktar_elle": None, "birim_fiyat_elle": SIFIR if ara else None,   # bkz. ARA_MAMUL_FIYATI
             "zs_elle": None, "para_birimi_elle": None}
            for sv, kod, ad, birim, miktar, fire, ara in agac]


def _imza(satirlar) -> list[tuple]:
    al = (lambda x, a: x[a]) if satirlar and isinstance(satirlar[0], dict) else getattr
    return [tuple(al(x, a) for a in KARSILASTIRILAN) for x in satirlar]


def _satir_cikisi(x: dict) -> dict:
    return {"seviye": x["seviye"], "malzeme_kodu": x["malzeme_kodu"], "ad": x["ad"], "miktar": x["miktar"], "birim": x["birim"],
            "fire_override": x["fire_override"], "dugum_tipi": x["dugum_tipi"]}


def agac_onizle(s: Session, senaryo_id: int, icerik: bytes, ayrinti: str | None = None) -> dict:
    """Hiçbir şey yazmaz. `ayrinti`: verilen ürün kodunun açılmış reçete satırları da döner. `_okunan`: {kod: (ad, satırlar)} (iç)."""
    hesap_servisi.senaryo_getir(s, senaryo_id)
    dosya_satirlari, okuma, bicim = sr.dosya_oku_bicimli(icerik)
    receteler, cok_alternatifli = _receteler(dosya_satirlari)
    mamuller = sorted(k for k in receteler if k.startswith(MAMUL_ONEKI))
    if not mamuller:
        raise DogrulamaHatasi(f"Dosyada '{MAMUL_ONEKI}' ile başlayan satış mamulü yok ({len(receteler)} ürün ağacı okundu). Fiyat Çalışması'na "
                              f"yalnız '{MAMUL_ONEKI}' kodlu ürünlerin reçetesi aktarılır; Canias ürün ağacı dökümünü mamulleri içerecek biçimde alın.",
                              {"urun_agaci": len(receteler)}, kod="mamul_yok")
    kartlar = {u.kod: u for u in s.scalars(select(m.Urun))}
    kartli_malzeme = set(s.scalars(select(m.Malzeme.kod)))
    aktif = {r.urun_id: r for r in s.scalars(select(m.Recete).options(selectinload(m.Recete.satirlar))
                                             .where(m.Recete.senaryo_id == senaryo_id, m.Recete.aktif == True))}  # noqa: E712
    bellek: dict = {}
    urunler, hatali, okunan, sorunlu = [], [], {}, list(okuma.sorunlu)
    kartsiz_tum: set[str] = set()
    fiyati_sifirlanan: set[str] = set()
    # Okuyucunun atladığı (miktarı / seviyesi okunamayan) satırlar: sorunlu kaydın kodu 'ürün ağacı kodu / malzeme kodu' biçimindedir.
    # Satırı atlanan ağaç eksiktir; o ağacı içeren her mamulün reçetesi de eksik çıkar (bileşenin maliyeti reçetede olmaz).
    # Blok başlığının (üst kalem) miktarı okunamayan ağaç hiç yazılmaz: kayıt yalnız ağacın koduyla ve "Miktar" alanıyla düşer; o ağaç
    # da eksiktir (içeren mamulde yaprak gibi görünür). Sayaç kesilmez (bkz. Ozet.sorun_sayaci); liste 5000 kayıtta kesilir.
    atlanan_satir: dict[str, int] = defaultdict(int)
    for (k, alan), n in okuma.sorun_sayaci.items():
        if k and (" / " in k or alan == "Miktar"):
            atlanan_satir[k.split(" / ")[0]] += n
    for kod in mamuller:
        ad = (receteler[kod]["ad"] or kod)[:200]
        try:
            if len(kod) > KOD_UZUNLUGU:
                raise _AgacHatasi(f"Ürün kodu {KOD_UZUNLUGU} karakterden uzun; yazılmadı")
            satirlar = _recete_satirlari(_ac(kod, receteler, bellek))
        except _AgacHatasi as e:
            hatali.append({"kod": kod, "ad": ad, "mesaj": str(e)})
            sorunlu.append(sorunlu_satir(None, kod, "ürün ağacı", None, str(e)))
            continue
        kartsiz = {x["malzeme_kodu"] for x in satirlar if x["dugum_tipi"] == "yaprak"} - kartli_malzeme
        kartsiz_tum |= kartsiz
        fiyati_sifirlanan |= {x["malzeme_kodu"] for x in satirlar if x["birim_fiyat_elle"] is not None and x["malzeme_kodu"] in kartli_malzeme}
        yari = list(dict.fromkeys(x["malzeme_kodu"] for x in satirlar if x["seviye"] == 0 and x["malzeme_kodu"].startswith(YARI_MAMUL_ONEKI)))
        # ürünün kendi ağacı + içindeki her kod (bütün satırları atlanan bir ara ürün, reçetesi kalmadığı için yaprak görünür)
        eksik = sum(atlanan_satir.get(a, 0) for a in {kod} | {x["malzeme_kodu"] for x in satirlar})
        u = kartlar.get(kod)
        mevcut = aktif.get(u.id) if u is not None else None
        if u is None:
            durum = "yeni_urun"
        elif mevcut is None:
            durum = "recetesiz"
        else:
            durum = "ayni" if _imza(list(mevcut.satirlar)) == _imza(satirlar) else "farkli"
        urunler.append({"kod": kod, "ad": ad, "durum": durum, "satir_sayisi": len(satirlar), "eksik_satir": eksik,
                        "secili": durum in ("yeni_urun", "recetesiz") and not eksik,   # eksik reçete kendiliğinden seçilmez
                       
                        "kartsiz_malzeme": len(kartsiz), "yari_mamuller": yari, "yari_mamul_kodu": yari[0] if len(yari) == 1 else None,
                        "alternatif": receteler[kod]["alternatif"], "mevcut_satir_sayisi": len(mevcut.satirlar) if mevcut is not None else None})
        okunan[kod] = (ad, satirlar)

    sayac = lambda d: sum(1 for x in urunler if x["durum"] == d)
    yari_mamulsuz = sum(1 for x in urunler if not x["yari_mamuller"])
    cok_yari_mamullu = sum(1 for x in urunler if len(x["yari_mamuller"]) > 1)
    sayilar = {"urun": len(urunler), "yeni_urun": sayac("yeni_urun"), "recetesiz": sayac("recetesiz"), "ayni": sayac("ayni"),
               "farkli": sayac("farkli"), "sorunlu": len(hatali), "yari_mamulsuz": yari_mamulsuz, "cok_yari_mamullu": cok_yari_mamullu,
               "kartsiz_malzeme": len(kartsiz_tum), "dosyadaki_urun_agaci": len(receteler),
               "eksik_receteli": sum(1 for x in urunler if x["eksik_satir"])}
    uyarilar = [BUTCE_UYARISI,
                f"Dosyada {len(receteler)} ürün ağacı var; yalnız {len(mamuller)} satış mamulü ('{MAMUL_ONEKI}') aktarılır, diğerleri ara ürün "
                "olarak ağacın içinde açılır."]
    if sayilar["eksik_receteli"]:
        ornek = [x["kod"] for x in urunler if x["eksik_satir"]]
        uyarilar.append(f"{len(ornek)} ürünün reçetesi EKSİK ({liste_metni(ornek[:ORNEK_KOD])}{' …' if len(ornek) > ORNEK_KOD else ''}): ağacındaki "
                        "bazı satırlar okunamadığı için atlandı (aşağıdaki sorunlu satırlar). Bu ürünler kendiliğinden seçilmedi; "
                        "yüklenirse atlanan bileşenin maliyeti reçetede olmaz. Dosyayı düzeltip yeniden yükleyin.")
    kendine = sorted(bellek.get(KENDINE_BAGLI, ()))
    if kendine:
        uyarilar.append(f"{len(kendine)} ara ürün kendisini bileşen olarak içeriyor ({liste_metni(kendine[:ORNEK_KOD])}): Canias'ta aynı kodun "
                        "stoku işlenip yine aynı kod elde ediliyor. Bu bileşen alt ağaç açılmadan düz malzeme satırı olarak yazıldı; "
                        "fiyatı için malzeme kartı gerekir — doğrulanmalı.")
    if kartsiz_tum:
        ornek = sorted(kartsiz_tum)
        uyarilar.append(f"{len(ornek)} malzemenin kartı yok ({liste_metni(ornek[:ORNEK_KOD])}{' …' if len(ornek) > ORNEK_KOD else ''}): fiyatları "
                        "olmadığı için bu satırlar 0 TL alınır, maliyet eksik hesaplanır. Satın alma fiyat listesi ile açılmalı.")
    if yari_mamulsuz:
        uyarilar.append(f"{yari_mamulsuz} ürünün reçetesinde '{YARI_MAMUL_ONEKI}' yarı mamul yok; Üretim Adetleri ile eşleştirilemez — doğrulanmalı.")
    if cok_yari_mamullu:
        uyarilar.append(f"{cok_yari_mamullu} ürünün reçetesinde birden çok '{YARI_MAMUL_ONEKI}' yarı mamul var; Üretim Adetleri eşleşmesi "
                        "belirsiz — doğrulanmalı.")
    if fiyati_sifirlanan:
        ornek = sorted(fiyati_sifirlanan)
        uyarilar.append(f"{len(ornek)} ara mamulün malzeme kartı var ({liste_metni(ornek[:ORNEK_KOD])}{' …' if len(ornek) > ORNEK_KOD else ''}): "
                        "bu kartların fiyatı reçetede SAYILMAZ; ara mamulün maliyeti alt satırlardan gelir (iki kez sayılmasın diye ara mamul "
                        "satırlarına elle birim fiyat 0 yazılır) — doğrulanmalı.")
    if cok_alternatifli:
        uyarilar.append(f"{cok_alternatifli} üründe birden çok reçete alternatifi var; '{VARSAYILAN_ALTERNATIF}' (yoksa ilk alternatif) "
                        "kullanıldı — doğrulanmalı.")
    if sayilar["farkli"]:
        uyarilar.append(f"{sayilar['farkli']} ürünün bu çalışmadaki reçetesi dosyadakinden farklı; kendiliğinden seçilmedi (seçilirse yeni "
                        "reçete versiyonu açılır, eskisi geçmişte kalır).")
    if sayilar["yeni_urun"]:
        uyarilar.append(f"{sayilar['yeni_urun']} ürünün kartı yok: kod ve adla açılır, üretim bilgisi boş kalır (maliyet için Üretim "
                        "bilgileri girilmeli).")
    oz = standart_ozet(okunan=len(mamuller), yeni=sayilar["yeni_urun"] + sayilar["recetesiz"], degisen=sayilar["farkli"], ayni=sayilar["ayni"],
                       atlanan=len(hatali) + okuma.atlanan, sorunlu_satirlar=sorunlu, uyarilar=uyarilar + list(okuma.uyarilar))
    ornek_kod = next(iter(okunan), None)
    ornek = None if ornek_kod is None else {"kod": ornek_kod, "ad": okunan[ornek_kod][0],
                                            "satirlar": [_satir_cikisi(x) for x in okunan[ornek_kod][1][:ORNEK_SATIR]]}
    ayr = None
    ayrinti = (ayrinti or "").strip()
    if ayrinti:
        if ayrinti not in okunan:
            raise DogrulamaHatasi(f"{ayrinti} dosyada okunabilen bir satış mamulü değil.", {"ayrinti": ayrinti})
        ayr = {"kod": ayrinti, "ad": okunan[ayrinti][0], "satirlar": [_satir_cikisi(x) for x in okunan[ayrinti][1][:AYRINTI_SATIR]]}
    return {"bicim": bicim, "urunler": urunler, "hatali": hatali, "sayilar": sayilar, "kartsiz_malzemeler": sorted(kartsiz_tum)[:ORNEK_KOD],
            "ornek": ornek, "ayrinti": ayr, "ozet": oz, "_okunan": okunan}


def agac_uygula(s: Session, senaryo_id: int, icerik: bytes, urunler: list[str], neden: str, kullanici: str = "sistem",
                kaynak_dosya: str | None = None) -> dict:
    """Seçilen ürünler için yeni reçete versiyonu açar (tek işlem; seçim geçersizse hiçbiri yazılmaz). Reçetesi dosyadakiyle aynı olan
    ürüne yeni versiyon açılmaz (`atlanan`). Kartı olmayan ürünün kartı açılır; üretim bilgisi yazılmaz."""
    neden = (neden or "").strip()
    if not neden:
        raise DogrulamaHatasi("Neden girin.")
    secilen = list(dict.fromkeys(x.strip() for x in urunler if x and x.strip()))
    if not secilen:
        raise DogrulamaHatasi("En az bir ürün seçin.")
    on = agac_onizle(s, senaryo_id, icerik)
    okunan = on["_okunan"]
    olmayan = [x for x in secilen if x not in okunan]
    if olmayan:
        raise DogrulamaHatasi(f"Seçilen ürünler dosyada okunabilen satış mamulü değil: {liste_metni(olmayan[:ORNEK_KOD])}.", {"urunler": olmayan})
    eksik = [x["kod"] for x in on["urunler"] if x["eksik_satir"] and x["kod"] in secilen]
    if eksik:   # eksik reçete her hesapta yanlış maliyet üretir: onayla da yüklenmez (risksiz yükleme, kural 3)
        raise DogrulamaHatasi(f"Şu ürünlerin reçetesi eksik (ağacındaki bazı satırlar okunamadı): {liste_metni(eksik[:ORNEK_KOD])}. "
                              "Eksik reçete yüklenmez; Canias dökümünü düzeltip yeniden yükleyin.", {"urunler": eksik}, kod="eksik_recete")
    durum = {x["kod"]: x["durum"] for x in on["urunler"]}
    yazilacak = [k for k in secilen if durum[k] != "ayni"]
    atlanan = [k for k in secilen if durum[k] == "ayni"]
    if not yazilacak:
        return {"uygulanan": [], "yeni_urun": 0, "atlanan": atlanan}
    y = yedekle(s, "recete", senaryo_id, {"senaryo_id": senaryo_id, "urunler": []}, f"Canias ürün ağacından {len(yazilacak)} ürün reçetesi",
                kaynak_dosya, kullanici)
    yedek_urunler, uygulanan, yeni_urun, satir_toplami = [], [], 0, 0
    for kod in yazilacak:
        ad, satirlar = okunan[kod]
        u = s.scalar(select(m.Urun).where(m.Urun.kod == kod))
        urun_yeni = u is None
        onceki = recete_servisi.aktif_recete_veya_none(s, u.id, senaryo_id) if u is not None else None
        if u is None:   # kart yalnız kod + adla açılır: üretim bilgisi (ambalaj, hat, süzme, üretim hedefi) boş kalır
            u = hesap_servisi.urun_kaydet(s, kod, ad, SIFIR, "", "", SIFIR, kullanici=kullanici, neden=neden)
            yeni_urun += 1
        r = recete_servisi.yeni_versiyon(s, u.id, senaryo_id, satirlar, RECETE_KAYNAGI, kullanici)
        uygulanan.append({"kod": kod, "versiyon": r.versiyon, "yeni_urun": urun_yeni})
        satir_toplami += len(satirlar)
        yedek_urunler.append({"urun_id": u.id, "yeni_recete_id": r.id, "onceki_aktif_id": onceki.id if onceki is not None else None,
                              "yeni_urun": urun_yeni})
    yedek_guncelle(y, urunler=yedek_urunler)
    s.add(m.DegisiklikKaydi(tablo="senaryo", kayit_id=senaryo_id, islem="agactan_aktar", eski=None, kullanici=kullanici,
                            yeni={"_neden": neden, "dosya": kaynak_dosya, "urun": len(uygulanan), "yeni_urun": yeni_urun, "satir": satir_toplami,
                                  "bicim": on["bicim"], "kodlar": [x["kod"] for x in uygulanan[:ORNEK_KOD]]}))
    s.flush()
    return {"uygulanan": uygulanan, "yeni_urun": yeni_urun, "atlanan": atlanan}
