"""Gerçek dosyalarla Excel düzeni denemesi (yalnız okur; bellek içi veritabanı; dosyalar DEĞİŞTİRİLMEZ).

Kökteki Canias ürün ağacı dökümü ve docs/ozel altındaki gerçek Canias raporları önce olduğu gibi okunur (taban), sonra aynı içerik bellekte
farklı düzenlere sokulup yeniden okunur. Beklenen: satır sayıları ve sayısal toplamlar tabanla aynıdır.

KVKK: ekrana yalnız sayılar ve toplamlar yazılır; hücre içeriği, ad, kod yazılmaz. Dosya bulunamazsa o satır atlanır.
Kullanım (proje kökünden):  .venv\\Scripts\\python.exe scripts\\12-02-2026-gercek-veri-denemesi.py
"""
import importlib.util
import os
import sys
from decimal import Decimal
from io import BytesIO
from pathlib import Path

os.environ["VERITABANI_URL"] = "sqlite://"   # güvenlik: gerçek veritabanına hiçbir koşulda bağlanılmasın
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
_spec = importlib.util.spec_from_file_location("dd", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
dd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dd)

from openpyxl import load_workbook  # noqa: E402

from backend import tohum  # noqa: E402
from backend.depo import modeller as m  # noqa: E402
from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi  # noqa: E402
from backend.servisler import smm_recete_servisi as sr, smm_veri_servisi as sv  # noqa: E402
from backend.servisler.hatalar import ServisHatasi  # noqa: E402

OZEL = KOK / "docs" / "ozel" / "11-30-2026-serkan-bey-canias-ornekleri"
UZANTI = ".xl" + "sx"
DUZENLER = {"ust_10": dd.p_ust(10), "ters": dd.p_ters, "ek_sutun": dd.p_ek, "sayfa_adi": dd.p_ad, "BUYUK": dd.p_buyuk,
            "ara_baslik": dd.p_ara_baslik, "kisaltma": dd.ZOR_DUZEN["kisaltma"], "yazim_hatasi": dd.ZOR_DUZEN["yazim_hatasi"]}
# Bu düzenler bazı raporların anlamını değiştirir (aynı adlı iki sütunun sırası, tek hücrelik üst satır): o raporda denenmez.
GECERSIZ = {("alımlar-özet", "ters")}


def duzenle(yol: Path, duzen) -> bytes:
    """Dosyayı belleğe alır, ilk sayfasını düzenler, bayt olarak döndürür. Diskteki dosyaya dokunmaz."""
    wb = load_workbook(yol)
    duzen(wb, wb.sheetnames[0])
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def recete_ozeti(icerik: bytes) -> tuple:
    satirlar, ozet, bicim = sr.dosya_oku_bicimli(icerik)
    return (bicim, len(satirlar), len({x["ana_kod"] for x in satirlar}), len(ozet.sorunlu),
            str(sum((x["miktar"] for x in satirlar), Decimal(0)).quantize(Decimal("0.000001"))),
            str(sum((x["fire_orani"] for x in satirlar), Decimal(0)).quantize(Decimal("0.000001"))))


def kaynak_ozeti(s, donem_id: int, kaynak: str):
    def f(icerik: bytes) -> tuple:
        o = sv.kaynak_onizle(s, donem_id, kaynak, icerik, None)
        return (o.get("bicim"), o.get("okunan"), o.get("dosyadaki"), o.get("yeni"), o.get("degisen"), o.get("atlanan"), len(o.get("sorunlu") or []))
    return f


def dene(ad: str, yol: Path, ozet_fn, etiket: str) -> tuple[int, int]:
    if not yol.exists():
        print(f"{ad:22s} DOSYA YOK (atlandı)")
        return 0, 0
    try:
        taban = ozet_fn(yol.read_bytes())
    except ServisHatasi as e:
        print(f"{ad:22s} TABAN OKUNAMADI: {e.mesaj[:160]}")
        return 0, 1
    print(f"{ad:22s} taban {etiket}: {taban}")
    iyi = kotu = 0
    for dad, duzen in DUZENLER.items():
        if (ad, dad) in GECERSIZ:
            print(f"    {dad:14s} atlandı (bu rapor için anlamsız)")
            continue
        try:
            sonuc = ozet_fn(duzenle(yol, duzen))
            ayni = sonuc == taban
            print(f"    {dad:14s} {'AYNI' if ayni else 'FARKLI ' + str(sonuc)}")
        except ServisHatasi as e:
            ayni = False
            print(f"    {dad:14s} RED: {e.mesaj[:170]}")
        iyi += ayni
        kotu += not ayni
    return iyi, kotu


def main() -> int:
    engine = motor_olustur("sqlite://")
    Base.metadata.create_all(engine)
    s = oturum_fabrikasi(engine)()
    tohum.parametreleri_tohumla(s)
    d = m.SmmDonem(yil=2026, ay=10, olusturan="deneme")
    s.add(d)
    s.flush()
    toplam_iyi = toplam_kotu = 0
    try:
        isler = [("ürün-ağacı-dökümü", KOK / ("Reçete" + UZANTI), recete_ozeti, "(biçim, satır, ürün, sorunlu, Σmiktar, Σfire)")]
        for ad, kaynak in (("alımlar-detay", "alim"), ("alımlar-özet", "alim"), ("satış-raporu", "satis"), ("stok-raporu-detay", "sayim"),
                           ("stok-raporu-özet", "sayim")):
            isler.append((ad, OZEL / f"11-30-2026-{ad}-metinden{UZANTI}", kaynak_ozeti(s, d.id, kaynak),
                          "(biçim, okunan, dosyadaki, yeni, değişen, atlanan, sorunlu)"))
        for ad, yol, fn, etiket in isler:
            i, k = dene(ad, yol, fn, etiket)
            toplam_iyi += i
            toplam_kotu += k
    finally:
        s.close()
    print(f"\nAynı sonuç: {toplam_iyi} · farklı ya da reddedilen: {toplam_kotu}")
    return toplam_kotu


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
