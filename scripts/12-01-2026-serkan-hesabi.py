"""serkan.gunel (Genel Direktör) hesabını açar; varsa şifresini sıfırlar ve kilidini kaldırır. Şifre: Serkan2026
(ilk girişte şifre değiştirme ZORUNLU DEĞİL; şifre uygulamada sağ üstteki hesap düğmesinden istenince değiştirilir). Veritabanı yoksa tabloları oluşturur. Kullanıcı / oturum dışındaki kayıtlara dokunmaz.

Kullanım: .venv/Scripts/python scripts/12-01-2026-serkan-hesabi.py [--db veri/fiyat.db]
"""
import argparse
import os
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from sqlalchemy import select  # noqa: E402
from backend.depo import modeller as m  # noqa: E402
from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi  # noqa: E402
from backend.servisler import kimlik_servisi as ks  # noqa: E402

KULLANICI, AD, SIFRE = "serkan.gunel", "Serkan Günel", "Serkan2026"


def _ayar_db() -> str | None:
    """kurulum/ayarlar.env içindeki VERITABANI_URL (boşsa None: uygulamanın varsayılanı veri/fiyat.db)."""
    f = KOK / "kurulum" / "ayarlar.env"
    if not f.exists():
        return None
    for satir in f.read_text(encoding="utf-8-sig").splitlines():
        if satir.strip().startswith("VERITABANI_URL="):
            deger = satir.split("=", 1)[1].strip()
            return deger or None
    return None


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--db", default="")
    g = a.parse_args()
    url = f"sqlite:///{Path(g.db).resolve().as_posix()}" if g.db else (os.environ.get("VERITABANI_URL") or _ayar_db()
                                                                      or f"sqlite:///{(KOK / 'veri' / 'fiyat.db').as_posix()}")
    if url.startswith("sqlite:///"):
        Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    engine = motor_olustur(url)
    Base.metadata.create_all(engine)
    with oturum_fabrikasi(engine)() as s:
        k = s.scalar(select(m.Kullanici).where(m.Kullanici.kullanici_adi == KULLANICI))
        if k is None:
            ks.kullanici_olustur(s, KULLANICI, AD, ks.YONETICI_ROL, SIFRE, olusturan="kurulum", sifre_degismeli=False)
            islem = "açıldı"
        else:
            ks.sifre_sifirla(s, k.id, SIFRE, yapan="kurulum")
            k.aktif, k.rol = True, ks.YONETICI_ROL
            k.sifre_degismeli = False   # ilk girişte zorunlu şifre değişimi istenmez
            islem = "şifresi sıfırlandı"
        s.commit()
    print(f"Hesap {islem}.\n  veritabanı   : {url}\n  kullanıcı adı: {KULLANICI}\n  şifre        : {SIFRE}\n"
          "Bu şifreyle doğrudan girilir; şifre uygulamada hesap düğmesinden (sağ üst) değiştirilebilir.")


if __name__ == "__main__":
    main()
