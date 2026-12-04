"""Toplu yükleme: birlikte bırakılan Excel dosyalarının ne olduğunu ve hangi ekrana gideceğini söyler (hiçbir şey yazmaz).
Yükleme, dönen tarife göre ilgili ekranın mevcut önizleme / yükleme uçlarıyla yapılır."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, Field

from ..servisler import dosya_eslemesi as de
from ..servisler import dosya_tanima as dt
from ..servisler.hatalar import DogrulamaHatasi
from .bagimliliklar import OturumDep, kullanici_ver
from .semalar import HATA_404_422

router = APIRouter(tags=["toplu-yukleme"])
EN_COK_DOSYA = 30


class TanimaSecenegi(BaseModel):
    ad: str
    ekran: str
    ekran_adi: str


class YuklemeTarifi(BaseModel):
    tip: Literal["smm_recete", "smm_kaynak", "satin_alma", "fiyat_listesi", "uretim_adetleri", "gider_dagitim", "stokta_kalan", "satis_gecmisi", "liste_fiyatlari"]
    kaynak: str | None = None   # smm_kaynak: alim, satis, iade, uretim, sayim, sahit, gider_mizan, stok_mizan


class TanimaSonucu(BaseModel):
    dosya: str
    taninan: bool
    tur: str | None = None            # urun_agaci, smm_kaynak, smm_kitabi, fiyat_kitabi, satin_alma, fiyat_listesi, uretim_adetleri, ...
    ad: str | None = None             # kullanıcıya gösterilen: "Canias Alımlar Detay"
    bicim: str | None = None          # finallist, alim_detay, sablon, kitap, tablo ...
    alan: Literal["smm", "fiyat"] | None = None
    ekran: str | None = None          # hedef ekranın anahtarı (arayüz rotaya çevirir)
    ekran_adi: str | None = None      # "Maliyet Muhasebesi › Veri Girişi › Alımlar"
    kaynak: str | None = None
    yukleme: YuklemeTarifi | None = None   # doluysa dosya bu sayfadan yüklenebilir; boşsa `ekran`a yönlendirilir
    gereken: list[str] = []           # yüklemek için seçilmesi / girilmesi gerekenler: "donem", "calisma", "gecerlilik_basi", "neden"
    notlar: list[str] = []
    secenekler: list[TanimaSecenegi] = []   # dosyanın gidebileceği diğer yerler
    neden: str | None = None          # tanınmadıysa neden
    sayfalar: list[str] = []          # tanınmadıysa görülen sayfalar
    basliklar: list[str] = []         # tanınmadıysa görülen başlık satırı
    eslenebilir: bool = False         # tanınmadı ama okunabilir bir tablo var: kullanıcı sütunları elle eşleyebilir
    tahminli: bool = False            # sütunlar akıllı tahminle tanındı: kullanıcı 'Sütunları onayla' demeden yüklenmez
    okuyucu: str | None = None        # düz tabloda okuyucu kimliği (eşleme penceresi bununla açılır)


class TanimaYaniti(BaseModel):
    dosyalar: list[TanimaSonucu]


# ---------------------------------------------------------------- sütun eşleme (kullanıcının elle yaptığı ve kaydettiği)
TurAdi = Literal["kod", "sayi", "tarih", "para", "birim", "yil", "metin"]


class OkuyucuAlani(BaseModel):
    ad: str                           # iç ad (haritanın anahtarı): "fiyat"
    gorunen: str                      # kullanıcıya gösterilen: "Bütçe Birim Fiyatları"
    zorunlu: bool
    tur: TurAdi


class OkuyucuTanimi(BaseModel):
    kimlik: str                       # "satin_alma", "smm:sayim", ...
    ad: str                           # "Satın alma fiyat listesi"
    ekran: str                        # hedef ekranın anahtarı (TanimaSonucu.ekran ile aynı sözlük)
    ekran_adi: str                    # "Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi"
    alanlar: list[OkuyucuAlani]


class OkuyucuListesi(BaseModel):
    okuyucular: list[OkuyucuTanimi]


class OneriSutunu(BaseModel):
    sira: int                         # 0 tabanlı sütun sırası
    baslik: str                       # dosyadaki özgün başlık metni (haritaya bu gönderilir)
    anahtar: str                      # başlığın normalize anahtarı
    ornekler: list[str] = []          # en çok 3 dolu değer, her biri en çok 40 karakter; yalnız ekranda gösterilir, kaydedilmez
    tur_tahmini: TurAdi | None = None


class OneriAlani(OkuyucuAlani):
    onerilen_sira: int | None = None  # OneriSutunu.sira
    oneri_nedeni: Literal["tam", "kayitli", "benzer_ad", "icerik", "konum"] | None = None


class EslemeOnerisi(BaseModel):
    okuyucu: str
    okuyucu_adi: str
    sayfa: str | None = None          # CSV'de boş
    baslik_satiri: int                # 1 tabanlı; tahmin (istekte `baslik_satiri` verilirse o)
    sutunlar: list[OneriSutunu]
    alanlar: list[OneriAlani]


class EslemeGiris(BaseModel):
    okuyucu: str = Field(max_length=40)
    harita: dict[str, str]            # alan adı → dosyadaki özgün başlık metni
    basliklar: list[str] | None = None   # dosyanın başlık satırındaki tüm başlıklar (adla tanınan zorunlu alanları doğrulamak için)


class EslemeCikis(BaseModel):
    kimlik: int
    okuyucu: str
    okuyucu_adi: str
    ekran_adi: str | None = None
    basliklar: dict[str, str]         # alan adı → özgün başlık metni
    gorunen: dict[str, str]           # alan adı → alanın görünen adı
    olusturan: str                    # son kaydeden
    tarih: datetime                   # son kayıt zamanı (UTC)


class EslemeListesi(BaseModel):
    kayitlar: list[EslemeCikis]


@router.post("/toplu-yukleme/tani", response_model=TanimaYaniti)
def tani(dosyalar: list[UploadFile] = File(...)):
    """Her dosya için: ne olarak tanındı, hangi ekrana gider, bu sayfadan yüklenebilir mi. Tanınmayan dosya hata değildir:
    `taninan=false`, `neden`, görülen sayfalar ve başlıklarla döner. Hiçbir şey kaydedilmez."""
    if len(dosyalar) > EN_COK_DOSYA:
        raise DogrulamaHatasi(f"Bir seferde en çok {EN_COK_DOSYA} dosya bırakılabilir.", {"dosya_sayisi": len(dosyalar)})
    return {"dosyalar": [dt.tani(d.file.read(dt.MAKS_BAYT + 1), d.filename or "") for d in dosyalar]}


@router.get("/toplu-yukleme/okuyucular", response_model=OkuyucuListesi)
def okuyucular():
    """Sütun eşlemesi yapılabilecek dosya türleri ve bekledikleri alanlar (başlık adlarıyla okunan düz tablolar)."""
    return {"okuyucular": de.okuyucu_listesi()}


@router.post("/toplu-yukleme/esleme/oner", response_model=EslemeOnerisi, responses=HATA_404_422)
def esleme_oner(dosya: UploadFile = File(...), okuyucu: str = Form(...), baslik_satiri: int | None = Form(None, ge=1)):
    """Başlığı tanınmayan dosya için: sütunlar (başlık, birkaç örnek değer, tür tahmini) ve her alan için önerilen sütun.
    Hiçbir şey yazmaz; örnek değerler yalnız bu yanıtta döner. `baslik_satiri` verilmezse başlık satırı tahmin edilir."""
    return de.oner(dosya.file.read(dt.MAKS_BAYT + 1), dosya.filename or "", okuyucu, baslik_satiri)


@router.get("/toplu-yukleme/eslemeler", response_model=EslemeListesi)
def eslemeler(s: OturumDep):
    return {"kayitlar": de.listele(s)}


@router.post("/toplu-yukleme/eslemeler", response_model=EslemeCikis, status_code=201, responses=HATA_404_422)
def esleme_kaydet(s: OturumDep, g: EslemeGiris, k: str = Depends(kullanici_ver)):
    """Kullanıcının yaptığı sütun eşlemesini kaydeder; aynı başlıklarla gelen dosya bundan sonra sormadan okunur (önizlemede not
    düşer). Yalnız başlık adları saklanır. Aynı okuyucu ve aynı başlıklar için kayıt varsa güncellenir."""
    return de.kaydet(s, g.okuyucu, g.harita, g.basliklar, k)


@router.delete("/toplu-yukleme/eslemeler/{kimlik}", status_code=204, responses=HATA_404_422)
def esleme_sil(s: OturumDep, kimlik: int, k: str = Depends(kullanici_ver)):
    de.sil(s, kimlik, k)
    return Response(status_code=204)
