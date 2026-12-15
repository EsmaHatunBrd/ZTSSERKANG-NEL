"""Yükleme mutabakatı (risksiz yükleme, kural 4): dosyadaki toplam = yazılacak + atlananlar (neden neden).

Okuyucu üç şey bildirir:
  ham(deger)          : başlığın altındaki HER satır için bir kez; değer sütundan olduğu gibi (okuyucunun kararından bağımsız) alınır
  yaz(deger)          : yazılacak satır; değer okuyucunun gerçekten yazdığı tutar / miktar
  atla(neden, deger)  : yazılmayan satır; neden sabit koddur (NEDENLER)
Denetim: ham satır sayısı ve toplamı = yazılan + atlanan. Okuyucu bir satırı hiçbir kutuya koymadan geçerse (sessiz eleme) ya da
yazdığı değer sütundakinden farklıysa `tutuyor` False olur; yazan istek 422 `mutabakat_farki` ile reddedilir (bkz. denetle).
Değerler Decimal'dir; float kullanılmaz.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .hatalar import DogrulamaHatasi

SIFIR = Decimal("0")
# neden kodu -> kullanıcıya gösterilen ad (sıra: ekrandaki sıra)
NEDENLER = {
    "donem_disi": "dönem dışı",
    "hizmet_kodu": "hizmet kodu",
    "kapsam_disi": "kapsam dışı",
    "mamul": "mamul / ticari mal (satışı 620'den bulunur)",
    "karti_yok": "dönemde kalemi yok",
    "kart_yok": "sistemde kartı yok",
    "fiyati_yok": "sistemde fiyatı yok (bu ekrandan açılmaz)",
    "urun_atlandi": "ürün atlandı (nedeni uyarılarda)",
    "elle_korunan": "elle girilmiş fiyat korundu",
    "zaten_kayitli": "zaten kayıtlı",
    "degismedi": "değişiklik yok (mevcutla aynı)",
    "kart_farki": "yalnız kart bilgisi farklı ('kartları güncelle' seçilirse yazılır)",
    "hatali": "hatalı (düzeltilmeli)",
    "fiyati_bos": "fiyatı boş",
    "sifir_kartsiz": "stoku 0 ve dönemde kalemi yok",
    "turu_bos": "türü / mizan kodu boş",
    "eksi_miktar": "miktarı eksi (iade olabilir)",
    "secilmedi": "seçilmedi (son alış değil)",
    "sifir_fiyat": "fiyatı sıfır",
    "sifir_miktar": "miktarı sıfır",
    "yinelenen": "yinelenen",
    "miktari_bos": "miktarı boş",
    "kodu_bos": "kodu boş (toplam / ara satır olabilir)",
    "okunamadi": "okunamadı",
    "toplam_satiri": "toplam satırı",
    "aciklama": "veri içermeyen satır",
}
# "dosyada" rakamına katılmayan kutular (veri satırı değil); denetime yine girer
_VERI_DISI = ("toplam_satiri", "aciklama")
BIRIMLER = ("TL", "miktar", "satir")   # satir: yalnız satır sayısı karşılaştırılır (toplanacak sütun yok)


@dataclass
class Mutabakat:
    birim: str
    ham_satir: int = 0
    ham_toplam: Decimal = SIFIR
    yaz_satir: int = 0
    yaz_toplam: Decimal = SIFIR
    kalem: int | None = None                      # yazılacak kalem / kayıt sayısı (satırlar kod bazında toplanıyorsa)
    atlanan: dict[str, list] = field(default_factory=dict)   # neden -> [satır, toplam]

    def __post_init__(self) -> None:
        if self.birim not in BIRIMLER:
            raise ValueError(f"bilinmeyen mutabakat birimi: {self.birim}")

    def ham(self, deger: Decimal | None = None) -> None:
        self.ham_satir += 1
        self.ham_toplam += deger or SIFIR

    def yaz(self, deger: Decimal | None = None, satir: int = 1) -> None:
        """`satir`: değer birden çok satırın toplamıysa (kod bazında toplanan okuyucular) o satırların sayısı."""
        self.yaz_satir += satir
        self.yaz_toplam += deger or SIFIR

    def atla(self, neden: str, deger: Decimal | None = None, satir: int = 1) -> None:
        if neden not in NEDENLER:
            raise ValueError(f"bilinmeyen atlama nedeni: {neden}")
        if satir <= 0:
            return
        x = self.atlanan.setdefault(neden, [0, SIFIR])
        x[0] += satir
        x[1] += deger or SIFIR

    @property
    def fark_satir(self) -> int:
        return self.ham_satir - self.yaz_satir - sum(x[0] for x in self.atlanan.values())

    @property
    def fark_toplam(self) -> Decimal:
        if self.birim == "satir":
            return SIFIR
        return self.ham_toplam - self.yaz_toplam - sum((x[1] for x in self.atlanan.values()), SIFIR)

    @property
    def tutuyor(self) -> bool:
        return self.fark_satir == 0 and self.fark_toplam == 0

    def sozluk(self) -> dict:
        t = (lambda v: None) if self.birim == "satir" else (lambda v: str(v))
        disi_satir = sum(self.atlanan[n][0] for n in _VERI_DISI if n in self.atlanan)
        disi_toplam = sum((self.atlanan[n][1] for n in _VERI_DISI if n in self.atlanan), SIFIR)
        return {"birim": self.birim,
                "dosyada": {"satir": self.ham_satir - disi_satir, "toplam": t(self.ham_toplam - disi_toplam)},
                "yazilacak": {"satir": self.yaz_satir, "kalem": self.kalem, "toplam": t(self.yaz_toplam)},
                "atlanan": [{"neden": n, "etiket": NEDENLER[n], "satir": self.atlanan[n][0], "toplam": t(self.atlanan[n][1])}
                            for n in NEDENLER if n in self.atlanan and n != "aciklama"],
                "fark": {"satir": self.fark_satir, "toplam": t(self.fark_toplam)},
                # "dosyada" rakamına katılmayan ve listede görünmeyen satırlar (başlık tekrarı, birim satırı, ürün başlığı): ekranda sayıyla
                "veri_disi_satir": self.atlanan["aciklama"][0] if "aciklama" in self.atlanan else 0,
                "tutuyor": self.tutuyor}


def denetle(mut: Mutabakat | None) -> None:
    """Yazan istekte: açıklanamayan fark varsa 422 `mutabakat_farki` (hiçbir şey yazılmaz). Onayla geçilemez."""
    if mut is None or mut.tutuyor:
        return
    s = mut.sozluk()
    parca = [f"{mut.fark_satir} satır"] if mut.fark_satir else []
    if mut.birim != "satir" and mut.fark_toplam:
        parca.append(f"{mut.fark_toplam} {'TL' if mut.birim == 'TL' else 'miktar'}")
    raise DogrulamaHatasi("Dosyadaki toplam ile yazılacak ve atlanan satırların toplamı tutmuyor (açıklanamayan fark: "
                          + ", ".join(parca) + "). Dosya yüklenmedi; bu fark okuma hatasına işaret eder, lütfen bildirin.",
                          {"mutabakat": s}, kod="mutabakat_farki")
