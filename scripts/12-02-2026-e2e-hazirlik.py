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
        from backend.servisler import import_servisi as imp
        sz = imp.sezon_getir_veya_olustur(s, "2026-2027")
        s.add(m.Senaryo(sezon_id=sz.id, tur="fiyat_calismasi", ad="E2E denemesi", olusturan="e2e"))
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
    # Fiyat Çalışması dosyaları: şablonların örnek verili kitapları ve kodla üretilmiş bir ürün ağacı (03 -> 02 -> 16 -> hammadde)
    import importlib.util
    from io import BytesIO
    spec = importlib.util.spec_from_file_location("dd", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
    dd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dd)
    for no, ad in (("01", "6-satin-alma-fiyat-listesi"), ("03", "7-uretim-adetleri")):
        b = BytesIO()
        dd.uret.kitap(next(x for x in dd.uret.SABLONLAR if x.no == no), dolu=True).save(b)
        dosyalar[ad] = b.getvalue()
    from tests.backend.test_recete_agaci_aktarim import T_AGAC
    from tests.backend.test_urun_agaci_bicim_cesitleri import _t
    dosyalar["8-urun-agaci-dokumu-fiyat"] = _t(satirlar=T_AGAC)
    # Başlıkları bilinen hiçbir ada benzemeyen, iki sayı sütunlu fiyat listesi: uygulama tahmin etmez, kullanıcı sütunları eşler
    from tests.backend.test_urun_agaci_bicim_cesitleri import kitap
    dosyalar["9-belirsiz-fiyat-listesi"] = kitap([("Liste", [
        ["Stk", "Tanım", "Dvz", "Liste", "Net"],
        ["99.10.001", "Test Taze Hıyar", "TL", 20, 18.5], ["99.11.001", "Test Tuz", "TL", 5, 4.2],
        ["99.11.003", "Test Sitrik Asit", "USD", 2.5, 2.1], ["99.20.001", "Test Kavanoz 370 ml", "TL", 7, 6.4]])])
    for ad, icerik in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
    print("hazir:", HEDEF)
    print("veritabani:", f"sqlite:///{db.as_posix()}")


if __name__ == "__main__":
    main()
