"""Uygulama sürümü ve uygulama içinden güncelleme (yalnız Genel Direktör; giriş kapalı kurulumda güncelleme uçları kapalıdır)."""
from fastapi import APIRouter
from pydantic import BaseModel

from ..depo import modeller as m
from ..servisler import guncelleme_servisi as gs
from ..servisler import kimlik_servisi as ks
from ..servisler.hatalar import YetkiHatasi
from .bagimliliklar import GirisKullanicisiDep, OturumDep
from .semalar import HATA_404_409_422

router = APIRouter(tags=["sistem"])


class SurumCikis(BaseModel):
    surum: str | None = None    # çalışan sürüm (commit kısa adı); klasör git deposu değilse null
    tarih: str | None = None    # GG.AA.YYYY


class GuncellemeYeniligi(BaseModel):
    tarih: str
    baslik: str


class GuncellemeDurumu(BaseModel):
    kurulu: str | None = None
    kurulu_tarih: str | None = None
    son: str | None = None              # GitHub'daki son sürüm
    guncel: bool | None = None          # engel varsa null
    yenilikler: list[GuncellemeYeniligi] = []
    yenilik_sayisi: int = 0
    engel: str | None = None            # doluysa güncelleme başlatılamaz (nedeni)


class GuncellemeBaslatildi(BaseModel):
    baslatildi: bool
    kurulu: str | None = None
    son: str | None = None
    gunluk: str | None = None           # sunucudaki günlük dosyası (veri\gunluk altında)


def _yonetici(k) -> None:
    """Kod çalıştıran uç: giriş kapalıyken (k yok) de kapalıdır; yalnız oturum açmış Genel Direktör kullanabilir."""
    if k is None:
        raise YetkiHatasi("Güncelleme yalnız giriş zorunlu kurulumda, Genel Direktör hesabıyla yapılabilir.")
    if k.rol != ks.YONETICI_ROL:
        raise YetkiHatasi("Güncelleme yalnız Genel Direktör'e açık.")


@router.get("/sistem/surum", response_model=SurumCikis)
def surum():
    """Çalışan uygulamanın sürümü. Güncelleme sürerken arayüz bununla yeni sürümün açıldığını anlar."""
    return gs.surum()


@router.get("/sistem/guncelleme", response_model=GuncellemeDurumu, responses=HATA_404_409_422)
def guncelleme_durumu(k: GirisKullanicisiDep):
    """GitHub'daki son sürümle karşılaştırır (sunucu internete çıkar). Hiçbir şey değiştirmez."""
    _yonetici(k)
    return gs.durum()


@router.post("/sistem/guncelleme", response_model=GuncellemeBaslatildi, status_code=202, responses=HATA_404_409_422)
def guncelleme_baslat(s: OturumDep, k: GirisKullanicisiDep):
    """Güncellemeyi sunucuda ayrı bir pencerede başlatır ve hemen döner: veritabanı yedeklenir, kod güncellenir, arayüz yeniden derlenir,
    uygulama birkaç dakika kapanıp yeni sürümle açılır. Yeni sürüm yoksa ya da bir engel varsa 409 (`zaten_guncel`, `guncelleme_engeli`,
    `guncelleme_suruyor`)."""
    _yonetici(k)
    sonuc = gs.baslat()
    s.add(m.DegisiklikKaydi(tablo="sistem", kayit_id=0, islem="guncelle", eski={"surum": sonuc["kurulu"]},
                            yeni={"surum": sonuc["son"], "gunluk": sonuc["gunluk"]}, kullanici=k.kullanici_adi))
    s.commit()   # betik birazdan sunucuyu durduracak: kayıt yanıt dönmeden yazılmış olsun
    return sonuc
