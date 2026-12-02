"""Toplu yükleme: birlikte bırakılan Excel dosyalarının ne olduğunu ve hangi ekrana gideceğini söyler (hiçbir şey yazmaz).
Yükleme, dönen tarife göre ilgili ekranın mevcut önizleme / yükleme uçlarıyla yapılır."""
from typing import Literal

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel

from ..servisler import dosya_tanima as dt
from ..servisler.hatalar import DogrulamaHatasi

router = APIRouter(tags=["toplu-yukleme"])
EN_COK_DOSYA = 30


class TanimaSecenegi(BaseModel):
    ad: str
    ekran: str
    ekran_adi: str


class YuklemeTarifi(BaseModel):
    tip: Literal["smm_recete", "smm_kaynak", "satin_alma", "fiyat_listesi", "uretim_adetleri", "stokta_kalan", "satis_gecmisi", "liste_fiyatlari"]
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


class TanimaYaniti(BaseModel):
    dosyalar: list[TanimaSonucu]


@router.post("/toplu-yukleme/tani", response_model=TanimaYaniti)
def tani(dosyalar: list[UploadFile] = File(...)):
    """Her dosya için: ne olarak tanındı, hangi ekrana gider, bu sayfadan yüklenebilir mi. Tanınmayan dosya hata değildir:
    `taninan=false`, `neden`, görülen sayfalar ve başlıklarla döner. Hiçbir şey kaydedilmez."""
    if len(dosyalar) > EN_COK_DOSYA:
        raise DogrulamaHatasi(f"Bir seferde en çok {EN_COK_DOSYA} dosya bırakılabilir.", {"dosya_sayisi": len(dosyalar)})
    return {"dosyalar": [dt.tani(d.file.read(dt.MAKS_BAYT + 1), d.filename or "") for d in dosyalar]}
