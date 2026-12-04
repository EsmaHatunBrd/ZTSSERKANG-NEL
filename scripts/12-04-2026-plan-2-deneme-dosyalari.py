"""Plan 2 (mutabakat) kullanıcı denemesi için kodla üretilmiş (uydurma) dosyalar. Gerçek veritabanına ve şirket dosyalarına dokunmaz.
Çıktı: test-dongusu/deneme/e2e-2/ (her çalıştırmada yeniden yazılır).
Kullanım:  .venv\\Scripts\\python.exe scripts\\12-04-2026-plan-2-deneme-dosyalari.py
"""
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
HEDEF = KOK / "test-dongusu" / "deneme" / "e2e-2"
UZANTI = ".xl" + "sx"


def main() -> None:
    from tests.backend.test_smm_canias_raporlari import DETAY, EKIM, EYLUL, alim_detay, satis_raporu, stok_ozet
    HEDEF.mkdir(parents=True, exist_ok=True)
    hizmet = ("A1", EKIM, "H.NAK", 1, "AD", 100, 100, None, None)
    dosyalar = {
        # Canias Alımlar Detay: 5 satır · 963,25 TL (masraf dahil) → 2 kalem · 803,25 TL; 1 satır dönem dışı (60), 1 satır hizmet kodu (100)
        "alimlar-detay-mutabakat": alim_detay(DETAY + [hizmet]),
        # Canias Stok Raporu Özet: 3 satır · 30 → HM-1 = 30; AMB-1 okunamaz, YENI-0 stoku 0 ve kalemi yok, 'Genel Toplam' satırı ayrı
        "stok-ozet-mutabakat": stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", "abc"), ("YENI-0", "KG", 0)], genel_toplam=30),
        # Canias Satış Raporu: 4 satır · 9 → dönem dışı 4, eksi 1 (-1), kalemi yok 1; kalanı (HM-1 = 5) dönemdeki türüne göre
        "satis-raporu-mutabakat": satis_raporu([("F01", EKIM, "HM-1", 5), ("F01", EYLUL, "HM-1", 4), ("F01", EKIM, "AMB-1", -1),
                                                ("F01", EKIM, "ZZZ-9", 1)]),
    }
    for ad, icerik in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
    print("hazir:", HEDEF)


if __name__ == "__main__":
    main()
