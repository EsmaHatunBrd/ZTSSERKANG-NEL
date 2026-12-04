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
    from tests.backend.test_smm_canias_raporlari import DETAY, EKIM, alim_detay
    HEDEF.mkdir(parents=True, exist_ok=True)
    hizmet = ("A1", EKIM, "H.NAK", 1, "AD", 100, 100, None, None)
    dosyalar = {
        # Canias Alımlar Detay: 5 satır · 963,25 TL (masraf dahil) → 2 kalem · 803,25 TL; 1 satır dönem dışı (60), 1 satır hizmet kodu (100)
        "alimlar-detay-mutabakat": alim_detay(DETAY + [hizmet]),
    }
    for ad, icerik in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
    print("hazir:", HEDEF)


if __name__ == "__main__":
    main()
