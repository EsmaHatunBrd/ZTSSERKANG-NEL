"""Dosya Yükle sayfasının uçtan uca denemesi için hazırlık: BOŞ bir geçici veritabanı ve kodla üretilmiş örnek dosyalar.

Gerçek veritabanına ve şirket dosyalarına dokunmaz. Çıktılar test-dongusu/deneme/e2e/ altına yazılır (her çalıştırmada yeniden üretilir).
Kullanım:  .venv\\Scripts\\python.exe scripts\\12-02-2026-e2e-hazirlik.py
Sonra:     VERITABANI_URL=sqlite:///<o klasör>/gecici.db ve GIRIS_ZORUNLU=0 ile uygulamayı başka bir portta başlatın.
"""
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
HEDEF = KOK / "test-dongusu" / "deneme" / "e2e"
UZANTI = ".xl" + "sx"


def main() -> None:
    HEDEF.mkdir(parents=True, exist_ok=True)
    db = HEDEF / "gecici.db"
    if db.exists():
        db.unlink()
    from backend import tohum
    from backend.depo import modeller as m
    from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi
    engine = motor_olustur(f"sqlite:///{db.as_posix()}")
    Base.metadata.create_all(engine)
    with oturum_fabrikasi(engine)() as s:
        tohum.parametreleri_tohumla(s)
        s.add(m.SmmDonem(yil=2026, ay=10, olusturan="e2e"))
        s.commit()
    engine.dispose()

    from tests.backend.test_smm_canias_raporlari import EKIM, alim_detay, stok_ozet
    from tests.backend.test_urun_agaci_bicim_cesitleri import _f, kitap
    dosyalar = {
        "1-urun-agaci-raporu": _f(),
        "2-alimlar-detay": alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, 5.5, 10), ("A1", EKIM, "AMB-1", 3, "AD", 1.5, 4.5, None, None)]),
        "3-stok-ozet": stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", 12.5)]),
        "4-taninmayan": kitap([("Sayfa1", [["Ad", "Soyad", "Şehir"], ["a", "b", "c"], ["d", "e", "f"]])]),
        "5-smm-kitabi-iskeleti": kitap([(a, [["x"]]) for a in ("DBS", "HM-YM ALIŞ SATIŞ", "DSS", "TABLO")]),
    }
    for ad, icerik in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
    print("hazir:", HEDEF)
    print("veritabani:", f"sqlite:///{db.as_posix()}")


if __name__ == "__main__":
    main()
