"""Uygulamanın 'kendi kitabınızın düzeninde' indirdiği Fiyat Çalışması ve SMM Excel'lerini yüklenen kaynak kitapla karşılaştırır.
Yalnız UYDURMA test kitaplarıyla (test-dongusu/excel) çalışır; 8048 test sunucusu açık olmalı.
Karşılaştırılan: sayfa adları ve sırası, her sayfadaki formül hücreleri (aynı yerde aynı formül), birleştirilmiş hücreler, sütun genişlikleri.
"""
import io
from pathlib import Path

import httpx
import openpyxl

KOK = Path(__file__).resolve().parents[2]
EX = KOK / "test-dongusu" / "excel"
c = httpx.Client(base_url="http://127.0.0.1:8048", timeout=300)
c.post("/api/v1/kimlik/giris", json={"kullanici_adi": "direktor", "sifre": "Deneme2026!"}).raise_for_status()


def kitap(icerik_ya_da_yol, formul=True):
    kaynak = io.BytesIO(icerik_ya_da_yol) if isinstance(icerik_ya_da_yol, bytes) else icerik_ya_da_yol
    return openpyxl.load_workbook(kaynak, data_only=not formul)


def karsilastir(ad, kaynak_yol, indirilen: bytes):
    a, b = kitap(kaynak_yol), kitap(indirilen)
    print(f"\n### {ad}")
    print(f"sayfa sayısı: kaynak {len(a.sheetnames)} · indirilen {len(b.sheetnames)}")
    print("sayfa adları ve sırası aynı:", a.sheetnames == b.sheetnames)
    if a.sheetnames != b.sheetnames:
        print("  yalnız kaynakta:", [x for x in a.sheetnames if x not in b.sheetnames][:10])
        print("  yalnız indirilende:", [x for x in b.sheetnames if x not in a.sheetnames][:10])
    formul_fark = birlesik_fark = genislik_fark = 0
    ornek = []
    for s in a.sheetnames:
        if s not in b.sheetnames:
            continue
        wa, wb_ = a[s], b[s]
        for row in wa.iter_rows():
            for h in row:
                if isinstance(h.value, str) and h.value.startswith("="):
                    hb = wb_[h.coordinate].value
                    if hb != h.value:
                        formul_fark += 1
                        if len(ornek) < 5:
                            ornek.append(f"{s}!{h.coordinate}: {h.value[:40]} → {str(hb)[:40]}")
        if sorted(map(str, wa.merged_cells.ranges)) != sorted(map(str, wb_.merged_cells.ranges)):
            birlesik_fark += 1
        for k, d in wa.column_dimensions.items():
            if d.width and abs((wb_.column_dimensions[k].width or 0) - d.width) > 0.01:
                genislik_fark += 1
    print(f"formülü değişen hücre: {formul_fark} · birleşik hücresi farklı sayfa: {birlesik_fark} · genişliği farklı sütun: {genislik_fark}")
    for o in ornek:
        print("  ", o)


# Fiyat Çalışması: bütçe kitabıyla yüklenen çalışma (#1)
d = c.get("/api/v1/disa-aktar/musavir/fiyat-kitabi/durum", params={"senaryo_id": 1})
print("fiyat kitabı durumu:", d.status_code, d.text[:200])
r = c.get("/api/v1/disa-aktar/musavir/fiyat-kitabi.xlsx", params={"senaryo_id": 1})
print("indirme:", r.status_code, r.headers.get("content-disposition"))
if r.status_code == 200:
    karsilastir("FİYAT ÇALIŞMASI", EX / "11-16-2026-sezon-fiyat-calismasi-butce.xlsx", r.content)

# SMM: Ekim dönemi (tam SMM kitabıyla yüklendi)
donemler = c.get("/api/v1/smm/donemler").json()
liste = donemler.get("kayitlar", donemler) if isinstance(donemler, dict) else donemler
ekim = next((x for x in liste if x.get("ay") == 10), None)
if ekim:
    d = c.get(f"/api/v1/smm/donemler/{ekim['id']}/musavir-excel/durum")
    print("\nSMM durumu:", d.status_code, d.text[:250])
    r = c.get(f"/api/v1/smm/donemler/{ekim['id']}/musavir-excel.xlsx")
    print("indirme:", r.status_code, r.headers.get("content-disposition"))
    if r.status_code == 200:
        karsilastir("SMM", EX / "11-16-2026-sezon-smm-ekim-2026.xlsx", r.content)
