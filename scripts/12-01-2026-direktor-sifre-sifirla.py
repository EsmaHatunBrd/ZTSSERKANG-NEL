"""Genel Direktör şifresini sıfırlar (ilk kurulumdaki geçici şifre kaybolduysa). Yeni bir geçici şifre üretip yalnız ekrana yazar;
ilk girişte kullanıcı kendi şifresini belirler, hesap kilidi de kalkar. Hiç Genel Direktör yoksa yenisini açar.
Kullanıcı ve oturum dışındaki tablolara dokunmaz.

Kullanım: .venv/Scripts/python scripts/12-01-2026-direktor-sifre-sifirla.py [--db veri/fiyat.db] [--kullanici direktor]
"""
import argparse
import secrets
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from sqlalchemy import select  # noqa: E402
from backend.depo import modeller as m  # noqa: E402
from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi  # noqa: E402
from backend.servisler import kimlik_servisi as ks  # noqa: E402


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--db", default=str(KOK / "veri" / "fiyat.db"))
    a.add_argument("--kullanici", default="", help="verilmezse ilk Genel Direktör hesabı")
    g = a.parse_args()
    db = Path(g.db).resolve()
    if not db.exists():
        raise SystemExit(f"Veritabanı yok: {db}\nÖnce uygulamayı bir kez açın (11-18-2026-2-uygulamayi-ac.bat), sonra bunu yeniden çalıştırın.")
    engine = motor_olustur(f"sqlite:///{db.as_posix()}")
    Base.metadata.create_all(engine, tables=[m.Kullanici.__table__, m.GirisOturumu.__table__])
    sifre = secrets.token_urlsafe(9)
    with oturum_fabrikasi(engine)() as s:
        q = select(m.Kullanici).where(m.Kullanici.rol == ks.YONETICI_ROL)
        if g.kullanici:
            q = select(m.Kullanici).where(m.Kullanici.kullanici_adi == g.kullanici)
        k = s.scalars(q.order_by(m.Kullanici.aktif.desc(), m.Kullanici.id)).first()
        if k is None:
            k = ks.kullanici_olustur(s, g.kullanici or "direktor", "Genel Direktör", ks.YONETICI_ROL, sifre, olusturan="kurulum")
            islem = "açıldı"
        else:
            ks.sifre_sifirla(s, k.id, sifre, yapan="kurulum")
            if not k.aktif:
                k.aktif = True
            islem = "şifresi sıfırlandı"
        ad = k.kullanici_adi
        s.commit()
    print(f"Genel Direktör hesabı {islem}.\n  kullanıcı adı: {ad}\n  geçici şifre : {sifre}\n"
          "İlk girişte kendi şifrenizi belirlemeniz istenecek. Bu şifre başka yerde saklanmaz.")


if __name__ == "__main__":
    main()
