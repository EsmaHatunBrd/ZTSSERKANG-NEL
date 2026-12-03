"""SMM aylık veri girişi: Serkan Bey'in Canias'tan aldığı raporları OLDUĞU GİBİ tanıma ve okuma.

Tanınan raporlar (sayfa adı bilgi amaçlı; tanıma başlık imzasıyladır, başlık ilk 30 satırda aranır):
- Alımlar Özet   (TBLSMRRESULT)   -> alım kaynağı. Malzeme başına bir satır; iki aynı adlı 'Satın Alma Fiyatı (TL)' sütunu: P. Br.'den
  ÖNCEKİ P. Br. cinsinden fiyat, SONRAKİ TL karşılığı. Tutar = Miktar × TL fiyat (kuruşa yuvarlanır, ROUND_HALF_UP).
- Alımlar Detay  (TBLDTLRESULT)   -> alım kaynağı. Fatura kalemi başına satır; tutar = Toplam Net(TL) (+ masraflar, kullanıcı seçerse).
  Tedarikçi No / Adı OKUNMAZ (KVKK, veri en azı).
- Satış Raporu   (IASSALHEADLIST) -> satış kaynağı. Okuma satis_okuyucu'nun Canias bloğuyla yapılır (aynı sütun eşlemesi).
- Stok Raporu Özet  (Pivot)          -> sayım kaynağı. 1. satır tek hücre 'Toplam Stok' (başlık değil), 2. satır başlık.
- Stok Raporu Detay (IASINVITEMLIST) -> sayım kaynağı. Depo / parti başına satır; malzeme başına Toplam Stok toplanır.

Bu modül yalnız okur ve satırları ham hâliyle verir; toplama, kalem eşleme ve uyarılar smm_veri_servisi'ndedir."""
from __future__ import annotations

from dataclasses import dataclass, field

from .excel_ortak import KIMLIK_SAYFASI, baslik_anahtari
from .hatalar import DogrulamaHatasi

BASLIK_ARAMA = 30   # başlık ilk bu kadar satırda aranır (diğer okuyucularla aynı)

# bicim -> (kaynak, kullanıcıya gösterilen ad, beklenen sayfa adı)
BICIMLER = {
    "alim_detay": ("alim", "Canias Alımlar Detay", "TBLDTLRESULT"),
    "alim_ozet": ("alim", "Canias Alımlar Özet", "TBLSMRRESULT"),
    "satis": ("satis", "Canias Satış Raporu", "IASSALHEADLIST"),
    "stok_detay": ("sayim", "Canias Stok Raporu Detay", "IASINVITEMLIST"),
    "stok_ozet": ("sayim", "Canias Stok Raporu Özet", "Pivot"),
}
KAYNAK_ADI = {"alim": "Alımlar", "satis": "Satışlar", "sayim": "Sayım (dönem sonu stok)"}


def _k(*adlar: str) -> set[str]:
    return {baslik_anahtari(a) for a in adlar}


# Tanıma imzaları: başlık satırında bunların hepsi varsa o biçim (sıra önemli: daha özgül olan önce).
_IMZALAR = (
    ("alim_detay", _k("Malzeme", "Miktar", "Toplam Net(TL)", "Satınalma Fatura No")),
    ("alim_ozet", _k("Malzeme", "Miktar", "P. Br.", "Satın Alma Fiyatı (TL)", "Toplam Masraf (TL)")),
    ("stok_detay", _k("Malzeme", "Toplam Stok", "Depo")),
    ("stok_ozet", _k("Malzeme", "Toplam Stok", "Stok Birimi")),
)

# bicim -> {iç ad: (Canias başlığı, zorunlu)}. Yalnız bunlar okunur; diğer sütunlar (tedarikçi, sipariş, ödeme koşulu ...) okunmaz.
SUTUNLAR: dict[str, dict[str, tuple[str, bool]]] = {
    "alim_detay": {"kod": ("Malzeme", True), "ad": ("Malzeme Açıklaması", False), "miktar": ("Miktar", True),
                   "birim": ("Miktar Br.", False), "tutar": ("Toplam Net(TL)", True), "masraf": ("Toplam Masraf(TL)", False),
                   "diger": ("Diğer Masraflar(TL)", False), "tip": ("Gelen Fatura Tipi", False), "tarih": ("Belge Tarihi", False)},
    "alim_ozet": {"kod": ("Malzeme", True), "ad": ("Malzeme Açıklaması", False), "miktar": ("Miktar", True),
                  "birim": ("Miktar Br.", False), "pbr": ("P. Br.", True),
                  "masraf": ("Toplam Masraf (TL)", False)},   # TL fiyat sütunu konuma göre ayrıca bulunur; masraf birim başına TL kabul edilir
    "stok_detay": {"kod": ("Malzeme", True), "ad": ("Malzeme Açıklaması", False), "miktar": ("Toplam Stok", True),
                   "birim": ("Stok Birimi", False), "depo": ("Depo", False)},
    "stok_ozet": {"kod": ("Malzeme", True), "ad": ("Malzeme Açıklaması", False), "miktar": ("Toplam Stok", True),
                  "birim": ("Stok Birimi", False)},
}
FIYAT_TL = "Satın Alma Fiyatı (TL)"


@dataclass
class Rapor:
    bicim: str
    sayfa: str
    baslik_satiri: int                      # 1 tabanlı
    baslik: list
    sutun: dict[str, int] = field(default_factory=dict)   # iç ad -> 0 tabanlı (satış raporunda boş: satis_okuyucu eşler)
    satirlar: list[tuple[int, tuple]] = field(default_factory=list)   # (Excel satır no, hücreler), başlığın altındaki boş olmayanlar

    @property
    def kaynak(self) -> str:
        return BICIMLER[self.bicim][0]

    @property
    def ad(self) -> str:
        return BICIMLER[self.bicim][1]

    def hucre(self, r: tuple, ad: str):
        i = self.sutun.get(ad)
        return r[i] if i is not None and i < len(r) else None


def _bicim(hucreler) -> str | None:
    from .satis_okuyucu import canias_mi
    anahtarlar = {baslik_anahtari(h) for h in hucreler or ()} - {""}
    if canias_mi(hucreler):
        return "satis"
    return next((b for b, imza in _IMZALAR if imza <= anahtarlar), None)


def tani(wb) -> Rapor | None:
    """Dosyadaki ilk tanınan Canias raporu (beklenen sayfa adlı sayfa önce denenir); tanınmazsa None. Satırları okumaz."""
    beklenen = {baslik_anahtari(s) for _, _, s in BICIMLER.values()}
    sayfalar = [ws.title for ws in wb.worksheets if ws.title != KIMLIK_SAYFASI]   # grafik sayfaları hariç (satırları okunamaz)
    sayfalar.sort(key=lambda a: 0 if baslik_anahtari(a) in beklenen else 1)
    for ad in sayfalar:
        for n, r in enumerate(wb[ad].iter_rows(max_row=BASLIK_ARAMA, values_only=True), start=1):
            b = _bicim(r)
            if b:
                return Rapor(b, ad, n, list(r))
    return None


def _sutunlar(rapor: Rapor) -> dict[str, int]:
    """Başlık adına göre sütunlar (aynı ad birden çok kez geçerse ilki); Özet'te TL fiyat P. Br.'den SONRAKİ 'Satın Alma Fiyatı (TL)'."""
    anahtarlar = [baslik_anahtari(h) for h in rapor.baslik]
    sutun, eksik = {}, []
    for ic, (baslik, zorunlu) in SUTUNLAR[rapor.bicim].items():
        k = baslik_anahtari(baslik)
        i = next((j for j, a in enumerate(anahtarlar) if a == k), None)
        if i is None:
            if zorunlu:
                eksik.append(baslik)
        else:
            sutun[ic] = i
    if rapor.bicim == "alim_ozet" and "pbr" in sutun:
        k = baslik_anahtari(FIYAT_TL)
        fiyatlar = [j for j, a in enumerate(anahtarlar) if a == k]
        sonra = [j for j in fiyatlar if j > sutun["pbr"]]
        if sonra:
            sutun["fiyat_tl"] = sonra[0]
        elif len(fiyatlar) >= 2:
            sutun["fiyat_tl"] = fiyatlar[1]
        else:
            eksik.append(f"{FIYAT_TL} (ikinci, TL karşılığı)")
    if eksik:
        raise DogrulamaHatasi(f"{rapor.ad} düzeninde şu sütunlar bulunamadı: {', '.join(eksik)}.",
                              {"eksik_sutunlar": eksik, "bicim": rapor.bicim}, kod="eksik_sutun")
    return sutun


def oku(wb, rapor: Rapor) -> Rapor:
    """Satırları ve (satış dışı biçimlerde) sütun eşlemesini doldurur."""
    if rapor.bicim != "satis":
        rapor.sutun = _sutunlar(rapor)
    ws = wb[rapor.sayfa]
    baslik = [baslik_anahtari(h) for h in rapor.baslik]

    def baslik_tekrari(r) -> bool:   # çok sayfalı dökümde araya giren başlık satırı: veri değildir
        return [baslik_anahtari(x) for x in r[:len(baslik)]] == baslik

    rapor.satirlar = [(rapor.baslik_satiri + 1 + i, tuple(r))
                      for i, r in enumerate(ws.iter_rows(min_row=rapor.baslik_satiri + 1, values_only=True))
                      if any(x not in (None, "") for x in r) and not baslik_tekrari(r)]
    return rapor


def toplam_satiri_mi(kod) -> bool:
    """'Genel Toplam' / 'Toplam' yazan özet satırı (Pivot'ta olabilir)."""
    k = baslik_anahtari(kod)
    return k in ("toplam", "geneltoplam", "toplamstok") or k.startswith("geneltoplam")


def yanlis_kaynak(rapor: Rapor, beklenen: str, beklenen_ad: str) -> DogrulamaHatasi:
    return DogrulamaHatasi(f"Bu dosya {rapor.ad} gibi görünüyor ({KAYNAK_ADI.get(rapor.kaynak, rapor.kaynak)} kaynağına yüklenir); "
                           f"burası {beklenen_ad} yüklemesi. Doğru dosyayı seçtiğinizden emin olun.",
                           {"gelen_kaynak": rapor.kaynak, "beklenen_kaynak": beklenen, "bicim": rapor.bicim}, kod="yanlis_kaynak")
