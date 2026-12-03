"""Arayüzü elle denemek için UYDURMA verili Excel dosyaları üretir (şirket verisi içermez; kodlar 99.* / TEST / HM-1 gibi sahte kodlardır).

Çıktı: ornek/12-03-2026-deneme-excelleri/  (her çalıştırmada yeniden yazılır)
Kullanım (proje kökünden):  .venv\\Scripts\\python.exe scripts\\12-03-2026-deneme-excelleri-uret.py

DİKKAT: bu dosyalar gerçek veritabanına YÜKLENİRSE sahte kayıt oluşturur; aylık kaynaklar (alımlar, sayım ...) seçili dönemin o
kaynağının yerine geçer. Gerçek veritabanında yalnız ÖNİZLEME için kullanın ya da boş deneme sunucusunda deneyin
(scripts/12-02-2026-e2e-hazirlik.py).
"""
import importlib.util
import sys
from io import BytesIO
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
HEDEF = KOK / "ornek" / "12-03-2026-deneme-excelleri"
UZANTI = ".xl" + "sx"


def main() -> None:
    spec = importlib.util.spec_from_file_location("dd", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
    dd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dd)
    from tests.backend.test_recete_agaci_aktarim import T_AGAC
    from tests.backend.test_smm_canias_raporlari import EKIM, alim_detay, satis_raporu, stok_ozet
    from tests.backend.test_urun_agaci_bicim_cesitleri import _f, _t, kitap

    def sablon(no: str, duzen=None) -> bytes:
        wb = dd.uret.kitap(next(x for x in dd.uret.SABLONLAR if x.no == no), dolu=True)
        if duzen:
            duzen(wb, wb.sheetnames[0])
        b = BytesIO()
        wb.save(b)
        return b.getvalue()

    def kisaltilmis(wb, ad):
        dd.p_sade_ad(wb, ad)
        dd.ZOR_DUZEN["kisaltma"](wb, wb.sheetnames[0])

    dosyalar = {
        # Maliyet Muhasebesi: Canias raporları olduğu gibi
        "01-canias-urun-agaci-raporu-BOMT05": _f(),
        "02-canias-alimlar-detay": alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, 5.5, 10), ("A1", EKIM, "AMB-1", 3, "AD", 1.5, 4.5, None, None),
                                               ("A1", EKIM, "ETK-1", 200, "AD", 0.35, 70, None, None)]),
        "03-canias-stok-raporu-ozet": stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", 12.5), ("ETK-1", "AD", 140)]),
        "04-canias-satis-raporu": satis_raporu([("TA", EKIM, "HM-1", 5), ("TA", EKIM, "AMB-1", 2)]),
        # Maliyet Muhasebesi: şablonla doldurulmuş aylık kaynaklar
        "05-smm-alim-iadeleri": sablon("11"),
        "06-smm-uretim-miktarlari": sablon("12"),
        "07-smm-gider-mizani": sablon("15"),
        # Fiyat Çalışması
        "08-satin-alma-fiyat-listesi": sablon("01"),
        "09-uretim-adetleri": sablon("03"),
        "10-urun-agaci-dokumu-toplu-recete": _t(satirlar=T_AGAC),
        # Esneklik gösterimi
        "11-fiyat-listesi-kisaltilmis-basliklar": sablon("01", kisaltilmis),   # akıllı eşleme: 'Mlzm.', 'Btç. Brm. Fytlr.' kendiliğinden tanınır
        "12-fiyat-listesi-bilinmeyen-basliklar": kitap([("Liste", [               # tanınmaz: 'Sütunları eşle' ile eşlenir
            ["Stk", "Tanım", "Dvz", "Liste", "Net"],
            ["99.10.001", "Test Taze Hıyar", "TL", 20, 18.5], ["99.11.001", "Test Tuz", "TL", 5, 4.2],
            ["99.11.003", "Test Sitrik Asit", "USD", 2.5, 2.1], ["99.20.001", "Test Kavanoz 370 ml", "TL", 7, 6.4]])]),
        "13-alakasiz-tablo": kitap([("Sayfa1", [["Toplantı", "Salon", "Saat"], ["Bütçe", "A", "10:00"], ["Satış", "B", "14:00"]])]),
    }
    HEDEF.mkdir(parents=True, exist_ok=True)
    for eski in HEDEF.glob("*" + UZANTI):
        eski.unlink()
    for ad, icerik in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
    print(f"{len(dosyalar)} dosya yazıldı: {HEDEF}")


if __name__ == "__main__":
    main()
