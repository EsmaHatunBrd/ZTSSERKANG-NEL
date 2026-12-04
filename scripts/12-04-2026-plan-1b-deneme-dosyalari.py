"""Plan 1b kullanıcı turu için kodla üretilmiş (uydurma) deneme dosyaları. Gerçek veritabanına ve şirket dosyalarına dokunmaz.
Çıktı: test-dongusu/deneme/e2e-1b/ (her çalıştırmada yeniden yazılır).
Kullanım:  .venv\\Scripts\\python.exe scripts\\12-04-2026-plan-1b-deneme-dosyalari.py
"""
import sys
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
HEDEF = KOK / "test-dongusu" / "deneme" / "e2e-1b"
UZANTI = ".xl" + "sx"
ADLI = ["Ürün Kodu", "Ürün Adı", "Net Süredeki Vardiyalık Kapasite", "Net Süre", "Toplam Süredeki Kapasite", "Toplam Süre",
        "Hedef Vardiyalık Üretim", "Ortalama İşçi Sayısı"]


def kitap(sayfa: str, baslik: list, satirlar: list[list], ust: int = 0) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for _ in range(ust):
        ws.append([])
    ws.append(baslik)
    for r in satirlar:
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def donem_kitabi_metinli() -> bytes:
    """Testlerdeki küçük SMM dönem kitabı; DBS sayfasında bir tutar hücresi metin."""
    from tests.backend.test_smm_asama import _excel
    wb = load_workbook(BytesIO(_excel()))
    wb["DBS"].cell(row=3, column=4).value = "yok"
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def main() -> None:
    HEDEF.mkdir(parents=True, exist_ok=True)
    dosyalar = {
        # klasik düzen: C-F başlıkları tanınmaz, konumdan okunur → "Onay gerekiyor"
        "uretim-klasik-duzen": kitap("Üretim Adetleri", ["ÜRÜN KODU", "ÜRÜN ADI", "NK", "NS", "TK", "TS", "HEDEF VARDİYALIK ÜRETİM", "İŞÇİ"],
                                     [["K-1", "Klasik ürün 1", 100, 7, 120, 8, 90, 10], ["K-2", "Klasik ürün 2", 200, 7, 220, 8, 190, 12]]),
        # başlıklar adla tanınır, bir satırın hedefi okunamaz → "1 satır okunamadı"
        "uretim-bozuk-satir": kitap("Üretim Adetleri", ADLI, [["B-1", "Bozuk ürün 1", 100, 7, 120, 8, 90, 10],
                                                              ["B-2", "Bozuk ürün 2", 200, 7, 220, 8, "abc", 12]]),
        # aynı durum, başka ürünlerle: Veri Aktar ekranındaki onay penceresi için (ilk dosya o sırada zaten yüklenmiş olur)
        "uretim-bozuk-satir-2": kitap("Üretim Adetleri", ADLI, [["V-1", "Veri aktar ürün 1", 100, 7, 120, 8, 90, 10],
                                                                ["V-2", "Veri aktar ürün 2", 200, 7, 220, 8, "abc", 12]]),
        # SMM Excel sayfa düzeni: 'Miktar' başlığı sayım için adla tanınmaz; Dosya Yükle dosyayı tanımaz, kullanıcı "Sütunları eşle" der
        "sayim-smm-duzeni": kitap("DSS", ["StokKartıKodu", "Ad", "Miktar"], [["HM-1", "Biber", 30], ["AMB-1", "Kavanoz", 12]], ust=1),
        "09-2026 SMM metinli": donem_kitabi_metinli(),
    }
    for ad, icerik in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
    print("hazir:", HEDEF)


if __name__ == "__main__":
    main()
