"""Uygulama içinden güncelleme: kurulu sürüm, GitHub'daki son sürüm (main) ve güncelleme betiğini başlatma.

Asıl iş `kurulum/12-21-2026-github-guncelle.ps1` içindedir (kod çekme, yedek, derleme, yeniden başlatma); burada yalnız durum okunur
ve betik bu süreçten BAĞIMSIZ bir pencerede başlatılır: betik sunucuyu durdurup yeniden başlatacağı için sunucunun alt süreci olamaz
(durdur.ps1 süreç ağacını kapatır). Veritabanına dokunulmaz; yalnız Windows'ta çalışır.
"""
from __future__ import annotations

import os
import subprocess
from datetime import datetime, timedelta

from ..ayarlar import PROJE_KOKU
from .hatalar import CatismaHatasi

DAL = "main"
BETIK = "kurulum\\12-21-2026-github-guncelle.ps1"
YENIDEN_DENEME_SN = 120          # başlatılan güncelleme bu süre içinde yeniden başlatılamaz (çift tıklama koruması)
GOSTERILEN_YENILIK = 20
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_son_baslatma: datetime | None = None


def _git(*arg: str, zaman_asimi: int = 30) -> tuple[int, list[str]]:
    """git'i proje kökünde çalıştırır; (çıkış kodu, çıktı satırları). git yoksa / zaman aşımında kod -1."""
    try:
        r = subprocess.run(["git", *arg], cwd=PROJE_KOKU, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=zaman_asimi, creationflags=_PENCERESIZ)
    except (OSError, subprocess.TimeoutExpired):
        return -1, []
    return r.returncode, [x for x in (r.stdout or "").splitlines() if x.strip()]


def _surum_oku() -> dict:
    kod, c = _git("log", "-1", "--format=%h|%cd", "--date=format:%d.%m.%Y")
    if kod != 0 or not c or "|" not in c[0]:
        return {"surum": None, "tarih": None}
    surum, tarih = c[0].split("|", 1)
    return {"surum": surum, "tarih": tarih}


# Süreç başlarken bir kez okunur: güncelleme kodu diskte değiştirir ama ÇALIŞAN sürüm yeniden başlatılana kadar aynıdır.
_CALISAN = _surum_oku()


def surum() -> dict:
    """Çalışan uygulamanın sürümü (commit kısa adı ve tarihi). Klasör git deposu değilse ikisi de None."""
    return dict(_CALISAN)


def durum() -> dict:
    """GitHub'daki son sürümle karşılaştırma (ağa çıkar). `engel` doluysa güncelleme başlatılamaz; nedeni kullanıcıya gösterilir."""
    sonuc = {"kurulu": _CALISAN["surum"], "kurulu_tarih": _CALISAN["tarih"], "son": None, "guncel": None, "yenilikler": [],
             "yenilik_sayisi": 0, "engel": None}

    def engel(mesaj: str) -> dict:
        sonuc["engel"] = mesaj
        return sonuc

    if os.name != "nt":
        return engel("Uygulama içinden güncelleme yalnız Windows sunucuda çalışır.")
    if not (PROJE_KOKU / BETIK).exists():
        return engel("Güncelleme betiği bu kurulumda yok; bir kez 12-02-2026-guncelle.bat ile güncelleyin.")
    if _git("rev-parse", "--is-inside-work-tree")[0] != 0:
        return engel("Bu kurulum GitHub'dan kopyalanmamış (git deposu değil ya da git kurulu değil); kendini güncelleyemez.")
    kod, degisen = _git("status", "--porcelain", "--untracked-files=no")
    if kod != 0:
        return engel("Klasörün durumu okunamadı.")
    if degisen:
        return engel(f"Sunucudaki klasörde elle değiştirilmiş {len(degisen)} dosya var (GitHub'a gönderilmemiş değişiklik); güncelleme bunları ezmemek için durdu.")
    if _git("fetch", "--quiet", "origin", DAL, zaman_asimi=60)[0] != 0:
        return engel("GitHub'a ulaşılamadı; sunucunun internet bağlantısını kontrol edin.")
    hedef = f"origin/{DAL}"
    kod, son = _git("rev-parse", "--short", hedef)
    if kod != 0 or not son:
        return engel("GitHub'daki son sürüm okunamadı.")
    sonuc["son"] = son[0]
    tam_kurulu, tam_son = _git("rev-parse", "HEAD")[1], _git("rev-parse", hedef)[1]
    if tam_kurulu == tam_son:
        sonuc["guncel"] = True
        return sonuc
    if _git("merge-base", "--is-ancestor", "HEAD", hedef)[0] != 0:
        return engel("Sunucudaki klasörde GitHub'da olmayan değişiklikler var (geliştirme klasörü olabilir); otomatik güncellenemez.")
    _, satirlar = _git("log", "--format=%cd|%s", "--date=format:%d.%m.%Y", f"HEAD..{hedef}")
    sonuc["guncel"] = False
    sonuc["yenilik_sayisi"] = len(satirlar)
    sonuc["yenilikler"] = [{"tarih": x.split("|", 1)[0], "baslik": x.split("|", 1)[1]} for x in satirlar[:GOSTERILEN_YENILIK] if "|" in x]
    return sonuc


def baslat() -> dict:
    """Güncelleme betiğini bağımsız bir pencerede başlatır ve hemen döner. Betik sunucuyu durdurur, derler ve yeniden başlatır.
    Yeni sürüm yoksa ya da bir engel varsa 409 (hiçbir şey başlatılmaz)."""
    global _son_baslatma
    simdi = datetime.now()
    if _son_baslatma is not None and simdi - _son_baslatma < timedelta(seconds=YENIDEN_DENEME_SN):
        raise CatismaHatasi("Güncelleme az önce başlatıldı; birkaç dakika bekleyin.", kod="guncelleme_suruyor")
    d = durum()
    if d["engel"]:
        raise CatismaHatasi(d["engel"], kod="guncelleme_engeli")
    if d["guncel"]:
        raise CatismaHatasi("Uygulama zaten güncel; yeni sürüm yok.", kod="zaten_guncel")
    gunluk_dizini = PROJE_KOKU / "veri" / "gunluk"
    gunluk_dizini.mkdir(parents=True, exist_ok=True)
    gunluk = f"veri\\gunluk\\{simdi.strftime('%m-%d-%Y-%H%M%S')}-guncelleme.txt"
    _surec_baslat(["cmd", "/c", "start", "Fiyat Calismasi - guncelleme", "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                   "-File", BETIK, "-GunlukDosyasi", gunluk])
    _son_baslatma = simdi
    return {"baslatildi": True, "kurulu": d["kurulu"], "son": d["son"], "gunluk": gunluk}


def _surec_baslat(komut: list[str]) -> None:
    """`cmd /c start` ara süreci hemen kapanır: betik sunucunun süreç ağacının dışında kalır ve sunucu durdurulunca ölmez."""
    subprocess.Popen(komut, cwd=PROJE_KOKU, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=_PENCERESIZ)
