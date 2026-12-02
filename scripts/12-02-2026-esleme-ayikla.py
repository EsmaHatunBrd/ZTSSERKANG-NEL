"""Akıllı eşleme ayıklama aracı: bir şablonun örnek dosyasını seçilen zor düzene sokar ve eşleştiricinin her aday başlık satırı için
ne gördüğünü yazar (başlıklar, sütun profilleri, ad benzerlikleri). Bellek içi çalışır; şirket verisine dokunmaz.

Kullanım:  .venv\\Scripts\\python.exe scripts\\12-02-2026-esleme-ayikla.py 01 kisaltma
"""
import importlib.util
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("dd", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
dd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dd)

from backend.servisler import excel_ortak as eo  # noqa: E402


def alanlar_bul(no: str):
    from backend.servisler import aktarim_servisi as ak, import_servisi as imp, smm_veri_servisi as sv
    if no == "01":
        return imp.salma_alanlari(True)
    if no == "02":
        return imp.salma_alanlari(False)
    if no == "03":
        return ak.uretim_alanlari()
    kaynak = {"10": "alim", "11": "iade", "12": "uretim", "13": "sayim", "14": "sahit", "15": "gider_mizan", "16": "stok_mizan"}.get(no)
    if kaynak:
        return sv.TANIMLAR[kaynak].alanlar
    raise SystemExit("bu şablon için alan tanımı ayıklama aracında yok")


def main(no: str, duzen: str) -> None:
    t = next(x for x in dd.uret.SABLONLAR if x.no == no)
    wb = dd.uret.kitap(t, dolu=True)
    ad = wb.sheetnames[0]
    dd.ZOR_DUZEN[duzen](wb, ad)
    satirlar = [list(r) for r in wb[ad].iter_rows(values_only=True)]
    alanlar = alanlar_bul(no)
    print("alanlar:", [(a.ad, a.gorunen, eo.alan_turu(a), "Z" if a.zorunlu else "-") for a in alanlar])
    for i, h in enumerate(satirlar[:8], start=1):
        print(f"\nsatır {i}: {h}")
        dolu = [x for x in h if x is not None and str(x).strip()]
        if len(dolu) < 2 or not all(isinstance(x, str) for x in dolu):
            print("   (başlık adayı değil)")
            continue
        veri = [r for r in satirlar[i:i + eo.ORNEK_SATIR] if any(x is not None and str(x).strip() for x in r)]
        for j, b in enumerate(h):
            p = eo.sutun_profili([r[j] if j < len(r) else None for r in veri])
            if not p.get("n"):
                continue
            benzer = sorted(((round(eo.ad_benzerligi(b, a), 2), a.ad) for a in alanlar), reverse=True)[:2]
            print(f"   sütun {j} {b!r}: n={p['n']} " + " ".join(f"{k}={v:.2f}" for k, v in p.items() if k != "n" and v) + f" · benzer {benzer}")
    e, aday = eo.akilli_eslestir(satirlar, alanlar)
    print("\nSONUÇ:", None if e is None else (e.satir, e.sutun, e.tahminler), "|", aday)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
