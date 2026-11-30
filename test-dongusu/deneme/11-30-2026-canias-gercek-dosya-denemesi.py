"""Serkan Bey'in Canias raporlarıyla (gerçek düzen ve değerler, posta metninden kurulmuş) yükleme denemesi — 8048 test sunucusu.

Dosyalar: docs/ozel/11-30-2026-serkan-bey-canias-ornekleri/*-metinden.xlsx (git dışı; gerçek şirket verisi).
Test veritabanı uydurma olduğu için ürün / malzeme kodları eşleşmez: bu deneme biçim tanıma, okuma (sayı, tarih, kod), uyarılar ve
yüklemenin durmamasını doğrular; kod eşleşmesi canlı veride görülür. Her yükleme sonrası son yükleme geri alınır.
Çıktıya yalnız sayılar ve uyarılar yazılır (müşteri / tedarikçi adı yazılmaz).
"""
import sys
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")
KOK = Path(__file__).resolve().parents[2]
D = KOK / "docs" / "ozel" / "11-30-2026-serkan-bey-canias-ornekleri"
A = "/api/v1"
c = httpx.Client(base_url="http://127.0.0.1:8048", timeout=600)
c.post(f"{A}/kimlik/giris", json={"kullanici_adi": "direktor", "sifre": "Deneme2026!"}).raise_for_status()
SONUC: list[str] = []


def dosya(ad):
    return next(D.glob(f"*{ad}*-metinden.xlsx")).read_bytes()


ALIM_OZET, ALIM_DETAY = dosya("mlar-özet"), dosya("mlar-detay")
STOK_OZET, STOK_DETAY, SATIS = dosya("stok-raporu-özet"), dosya("stok-raporu-detay"), dosya("satış-raporu")


def yaz(ad, ok, not_=""):
    SONUC.append(f"{'TUTTU ' if ok else 'TUTMADI'} · {ad}{' · ' + not_ if not_ else ''}")


def uyarilari_yaz(j, n=12):
    for u in (j.get("uyarilar") or (j.get("ozet") or {}).get("uyarilar") or [])[:n]:
        SONUC.append(f"        uyarı: {u[:200]}")


donem = next(d for d in c.get(f"{A}/smm/donemler").json()["kayitlar"] if d["ay"] == 10)
DON = donem["id"]


def smm(kaynak, icerik, ad):
    o = c.post(f"{A}/smm/donemler/{DON}/veri/{kaynak}/onizle", files={"dosya": (ad, icerik)})
    if o.status_code != 200:
        yaz(f"SMM {kaynak} · {ad} önizleme", False, o.text[:250]); return
    j = o.json()
    yaz(f"SMM {kaynak} · {ad} önizleme", True,
        f"{j.get('bicim_ad')} · okunan {j.get('okunan')} · dosyadaki kalem {j.get('dosyadaki')} · yeni {j.get('yeni')} · sorunlu {len(j.get('sorunlu') or [])}")
    for s in (j.get("sorunlu") or [])[:3]:
        SONUC.append(f"        sorunlu: {str(s)[:160]}")
    uyarilari_yaz(j)
    r = c.post(f"{A}/smm/donemler/{DON}/veri/{kaynak}", files={"dosya": (ad, icerik)}, data={"onay": "true"})
    if kaynak == "satis" and r.status_code == 422 and "zorunlu değil" in r.json().get("mesaj", ""):
        yaz(f"SMM {kaynak} · {ad} yükleme: test veritabanında eşleşen 150/151 kalemi yok → anlaşılır mesaj (beklenen)", True, r.json()["mesaj"][:160])
        return
    yaz(f"SMM {kaynak} · {ad} yükleme", r.status_code == 200, r.text[:200] if r.status_code != 200 else "")
    if r.status_code == 200:
        ozet = c.get(f"{A}/smm/donemler/{DON}/ozet").json()
        SONUC.append(f"        SMM özeti hesaplandı: SMM {ozet.get('smm')} TL")
        g = c.post(f"{A}/smm/donemler/{DON}/veri/{kaynak}/son-yuklemeyi-geri-al", json={"neden": "gerçek dosya denemesi geri"})
        yaz(f"SMM {kaynak} · geri al", g.status_code == 200, g.text[:120] if g.status_code != 200 else "")


smm("alim", ALIM_OZET, "Alımlar Özet.xlsx")
smm("alim", ALIM_DETAY, "Alımlar Detay.xlsx")
smm("satis", SATIS, "Satış Raporu.xlsx")
smm("sayim", STOK_OZET, "Stok Raporu Özet.xlsx")
smm("sayim", STOK_DETAY, "Stok Raporu Detay.xlsx")

# ---------------------------------------------------------------- Fiyat Çalışması
o = c.post(f"{A}/satis-gecmisi/onizle", files={"dosya": ("Satış Raporu.xlsx", SATIS)})
j = o.json()
yaz("Satış Geçmişi önizleme", o.status_code == 200 and not j.get("hatalar"),
    f"okunan {j.get('okunan')} · eklenecek {j.get('eklenecek')} · hatalı {len(j.get('hatalar') or [])} · ürünle eşleşmeyen {j.get('urunle_eslesmeyen')}"
    if o.status_code == 200 else o.text[:250])
for h in (j.get("hatalar") or [])[:3]:
    SONUC.append(f"        hata: {str(h)[:160]}")
uyarilari_yaz(j)

o = c.post(f"{A}/import/fiyat-listesi", files={"dosya": ("Alımlar Detay.xlsx", ALIM_DETAY)}, data={"senaryo": "2", "gecerlilik_basi": "2026-11-30"})
j = o.json()
yaz("Malzeme Fiyatları › Fiyat listesi önizleme (Alımlar Detay)", o.status_code == 200,
    f"değişen {len(j.get('degisen') or [])} · sorunlu {len((j.get('ozet') or {}).get('sorunlu_satirlar') or [])}" if o.status_code == 200 else o.text[:250])
uyarilari_yaz(j)

o = c.post(f"{A}/aktarim/stok-devri/onizle", files={"dosya": ("Stok Raporu Detay.xlsx", STOK_DETAY)}, data={"senaryo": "2"})
j = o.json()
yaz("Stokta kalan önizleme (Stok Raporu Detay)", o.status_code == 200 and not j.get("hatalar"),
    f"hatalı {len(j.get('hatalar') or [])}" if o.status_code == 200 else o.text[:250])
uyarilari_yaz(j)

print("\n".join(SONUC))
print(f"\nTOPLAM: {sum(1 for s in SONUC if s.startswith('TUTTU'))} / {sum(1 for s in SONUC if s.startswith(('TUTTU', 'TUTMADI')))} tuttu")
