"""Canias BOMT05 ürün ağacı raporu (sayfa 'FINALLIST'): seviyeli ağaç dökümünü düz reçete satırlarına çevirir.

Dosya blok blok ilerler. Blok başlığı: ilk sütun ile 'Malzeme' sütunu aynı kodu taşır (üst kalem). Altındaki satırlar o kalemin
tüketim satırlarıdır; ilk sütunda seviye numarası vardır ('0', '1*', '2'; '*' = alt ağacı yok, varsayım). Alt seviyedeki yarı mamul ve
salamuralar dosyanın devamında kendi bloklarıyla açılır.

Miktarlar en üst mamulün bir birimi başına ve FİRE DAHİL verilir: ana ürün başına miktar = alt satır miktarı / blok başlığı miktarı.
Raporda fire sütunu yoktur: fire 0 yazılır ve önizlemede uyarı gösterilir. Bu iki kural 02.12.2026'da aynı beş ürünün TBLRESULT
dökümüyle karşılaştırılarak doğrulandı (firesiz satırlar birebir; fireli satırlarda FINALLIST = döküm miktarı × (1 + fire)).

Bu modül yalnız okur; veritabanına dokunmaz. Çıktı, smm_recete_servisi.dosya_oku'nun satır biçimidir ('asama' hariç; servis ekler)."""
from __future__ import annotations

import re
from decimal import Decimal

from . import mutabakat as mb
from .excel_ortak import baslik_anahtari, sayi_cevir
from .smm_excel_okuyucu import Ozet, kod_metni

BICIM = "finallist"
BASLIK_ARAMA = 30
HASSASIYET = Decimal("0.0000000001")
FIRE_UYARISI = ("Bu rapor (BOMT05 / FINALLIST) fire oranını ayrı vermiyor: miktarlar fire dahildir, fire oranı 0 yazıldı. "
                "Toplam tüketim Canias dökümüyle (TBLRESULT) aynıdır; fire oranını ayrı görmek için dökümü yükleyin.")
MIKTAR_UYARISI = ("Miktarlar üst kalemin bir birimi başına çevrildi (alt satır miktarı ÷ üst kalem miktarı). "
                  "Rapor yuvarlanmış değer verdiği için dökümle arasında çok küçük farklar olabilir.")

_SUTUNLAR = {"seviye": "Ü.Ağacı Sev", "tip": "Ürün Ağacı Tipi", "kod": "Malzeme", "ad": "Açıklama",
             "alternatif": "Alternatif Numarası", "miktar": "Miktar", "birim": "Miktar Br."}
_ZORUNLU = ("seviye", "kod", "miktar")   # tip (satır no - kalem tipi) yoksa satır no 0 yazılır
_SEVIYE = re.compile(r"^\d+\*?$")
_TIP = re.compile(r"^(\d+)\s*-\s*(\d+)$")


def _basligi_bul(ws) -> tuple[int, dict[str, int]] | None:
    """(başlık satırı (1 tabanlı), alan -> sütun sırası) ya da None."""
    for no, hucreler in enumerate(ws.iter_rows(max_row=BASLIK_ARAMA, values_only=True), start=1):
        anahtarlar = [baslik_anahtari(h) for h in hucreler or ()]
        sutun = {}
        for alan, ad in _SUTUNLAR.items():
            k = baslik_anahtari(ad)
            i = next((j for j, a in enumerate(anahtarlar) if a == k), None)
            if i is not None:
                sutun[alan] = i
        if all(a in sutun for a in _ZORUNLU):
            return no, sutun
    return None


def _sayfa(wb):
    for ws in wb.worksheets:
        b = _basligi_bul(ws)
        if b is not None:
            return ws, b[0], b[1]
    return None


def taniyor_mu(wb) -> bool:
    return _sayfa(wb) is not None


def _metin(v) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


def _seviye_metni(v) -> str | None:
    """'0', '1*', ' 0 * ', 0, 1.0 -> '0', '1*', '0*', '0', '1'. Kod hücresi (blok başlığı) olduğu gibi döner."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer():
        return str(int(v))
    s = _metin(v)
    if s is None:
        return None
    sikisik = "".join(s.split())
    return sikisik if _SEVIYE.match(sikisik) else kod_metni(v)


def _baslik_tekrari(r: tuple, sutun: dict[str, int]) -> bool:
    return all(i < len(r) and baslik_anahtari(r[i]) == baslik_anahtari(_SUTUNLAR[a]) for a, i in sutun.items() if a in _ZORUNLU)


def _alternatif(v) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer():
        return f"{int(v):02d}"   # Excel '00'ı sayı 0 yaptıysa: 0 -> '00', 1 -> '01'
    return kod_metni(v) or "00"


def oku(wb) -> tuple[list[dict], Ozet]:
    bulunan = _sayfa(wb)
    if bulunan is None:
        raise ValueError("FINALLIST başlığı bulunamadı; önce taniyor_mu ile denetleyin.")
    ws, baslik_satiri, sutun = bulunan

    def h(r: tuple, alan: str):
        i = sutun.get(alan)
        return r[i] if i is not None and i < len(r) else None

    ozet = Ozet(uyarilar=[FIRE_UYARISI, MIKTAR_UYARISI])
    # mutabakat (kural 4): yalnız satır sayısı. Miktarlar üst kalemin miktarına bölünerek yazıldığı için sütun toplamı yazılanla
    # karşılaştırılamaz. Boş satır sayılmaz; her dolu satır tam bir kutuya düşer (ürün satırı ve araya giren başlık: veri dışı).
    mut = ozet.mutabakat = mb.Mutabakat("satir")
    ana_neden = "okunamadi"      # ana None iken alt satırların neden atlandığı
    out: list[dict] = []
    gorulen: set[tuple[str, str]] = set()
    ana: dict | None = None      # geçerli blok; None ise alt satırlar atlanır
    sahipsiz_bildirildi = blok_goruldu = False
    for no, r in enumerate(ws.iter_rows(min_row=baslik_satiri + 1, values_only=True), start=baslik_satiri + 1):
        r = tuple(r or ())
        if not any(x not in (None, "") for x in r):
            continue
        mut.ham()
        ilk, kod = _seviye_metni(h(r, "seviye")), kod_metni(h(r, "kod"))
        if not kod:
            mut.atla("kodu_bos")
            continue   # toplam / açıklama satırı
        if _baslik_tekrari(r, sutun):
            mut.atla("aciklama")
            continue   # çok sayfalı dökümde araya giren başlık satırı
        if ilk == kod:   # blok başlığı
            blok_goruldu = True
            alt = _alternatif(h(r, "alternatif"))
            miktar, hata = sayi_cevir(h(r, "miktar"), "Miktar")
            if (kod, alt) in gorulen:
                ana, ana_neden = None, "yinelenen"   # aynı kalemin ikinci açılımı: ilki alındı
                mut.atla("yinelenen")
                continue
            gorulen.add((kod, alt))
            if hata or miktar is None or miktar <= 0:
                ozet.sorun(no, kod, "Miktar", h(r, "miktar"), (hata or "Üst kalem miktarı boş ya da sıfır") + "; bu kalemin reçetesi yazılmadı")
                ozet.atlanan += 1
                ana, ana_neden = None, "okunamadi"
                mut.atla("okunamadi")
                continue
            mut.atla("aciklama")   # ürün (üst kalem) satırı: kendisi reçete satırı değildir
            ana = {"kod": kod, "ad": _metin(h(r, "ad")), "alternatif": alt, "miktar": miktar}
            continue
        if not blok_goruldu:   # dosya üst kalem satırı olmadan başlıyor: hangi ürüne ait olduğu bilinemez
            if not sahipsiz_bildirildi:
                ozet.sorun(no, kod, "Ü.Ağacı Sev", h(r, "seviye"), "Bu satırdan önce üst kalem (ürün) satırı yok; ilk ürün satırına kadar olan satırlar yazılmadı")
                sahipsiz_bildirildi = True
            ozet.atlanan += 1
            mut.atla("okunamadi")
            continue
        if ana is None:
            mut.atla(ana_neden)
            continue   # tekrar eden ya da başlığı sorunlu blok: başlıkta bildirildi / ilki alındı
        ozet.okunan += 1
        if not ilk or not _SEVIYE.match(ilk):
            ozet.sorun(no, f"{ana['kod']} / {kod}", "Ü.Ağacı Sev", h(r, "seviye"), "Seviye tanınmadı (beklenen: 0, 1*, 2 gibi); satır yazılmadı")
            ozet.atlanan += 1
            mut.atla("okunamadi")
            continue
        miktar, hata = sayi_cevir(h(r, "miktar"), "Miktar")
        if miktar is None and hata is None:
            hata = "Miktar boş"
        if hata is None and miktar < 0:
            hata = "Miktar eksi olamaz"
        if hata:
            ozet.sorun(no, f"{ana['kod']} / {kod}", "Miktar", h(r, "miktar"), hata + "; satır yazılmadı")
            ozet.atlanan += 1
            mut.atla("okunamadi")
            continue
        mut.yaz()
        tip = _TIP.match(_metin(h(r, "tip")) or "")
        birim_miktar = miktar if ana["miktar"] == 1 else (miktar / ana["miktar"]).quantize(HASSASIYET).normalize()
        out.append({"ana_kod": ana["kod"], "ana_ad": ana["ad"], "alternatif": ana["alternatif"],
                    "satir_no": int(tip.group(1)) if tip else 0, "kalem_tipi": int(tip.group(2)) if tip else None,
                    "malzeme_kod": kod, "malzeme_ad": _metin(h(r, "ad")), "miktar": birim_miktar,
                    "birim": _metin(h(r, "birim")), "fire_orani": Decimal(0)})
    mut.kalem = len({x["ana_kod"] for x in out})
    return out, ozet
