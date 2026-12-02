"""Dosya Yükle sayfasının çağrı sırasını GERÇEK sunucuya karşı çalıştırır: tanı -> her dosya için önizle -> sırayla yükle -> sonucu oku.

Önce scripts/12-02-2026-e2e-hazirlik.py çalıştırılır ve uygulama geçici veritabanıyla başka bir portta başlatılır (GIRIS_ZORUNLU=0).
Kullanım:  .venv\\Scripts\\python.exe scripts\\12-02-2026-e2e-dosya-yukle.py http://127.0.0.1:8051
Gerçek veritabanıyla çalışan sunucuya (8000) karşı ÇALIŞTIRMAYIN: bu betik yükleme yapar.
"""
import sys
from pathlib import Path

import httpx

KOK = Path(__file__).resolve().parent.parent
HEDEF = KOK / "test-dongusu" / "deneme" / "e2e"
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def main(taban: str) -> int:
    if ":8000" in taban:
        raise SystemExit("Bu betik gerçek sunucuya karşı çalıştırılmaz.")
    c = httpx.Client(base_url=taban, timeout=60, headers={"X-Kullanici": "e2e"})
    hata = 0

    def denetle(kosul: bool, ne: str) -> None:
        nonlocal hata
        print(("  tamam  " if kosul else "  HATA   ") + ne)
        hata += not kosul

    sayfa = c.get("/smm/dosya-yukle")
    denetle(sayfa.status_code == 200 and "<div id=\"root\"" in sayfa.text, f"sayfa rotası uygulamayı döndürüyor ({sayfa.status_code})")
    donemler = c.get("/api/v1/smm/donemler").json()["kayitlar"]
    denetle(len(donemler) == 1, f"dönem listesi: {[(d['yil'], d['ay']) for d in donemler]}")
    did = donemler[0]["id"]

    yollar = sorted(p for p in HEDEF.iterdir() if p.suffix == ".xl" + "sx")
    icerik = {p.name: p.read_bytes() for p in yollar}
    r = c.post("/api/v1/toplu-yukleme/tani", files=[("dosyalar", (ad, b, MIME)) for ad, b in icerik.items()])
    denetle(r.status_code == 200, f"tanıma ucu ({r.status_code})")
    sonuclar = r.json()["dosyalar"]
    denetle([s["dosya"] for s in sonuclar] == list(icerik), "yanıt istekle aynı sırada")
    for s in sonuclar:
        print(f"     {s['dosya'][:28]:28s} taninan={s['taninan']!s:5s} {s['ad'] or s['neden'][:50]} -> {s['ekran_adi']} yukleme={s['yukleme']}")
    beklenen = [("urun_agaci", "smm_recete"), ("smm_kaynak", "smm_kaynak"), ("smm_kaynak", "smm_kaynak"), (None, None), ("smm_kitabi", None)]
    denetle([(s["tur"], (s["yukleme"] or {}).get("tip")) for s in sonuclar] == beklenen, "beş dosyanın türü ve yükleme tarifi beklendiği gibi")

    for s in sonuclar:
        y = s["yukleme"]
        if not y:
            continue
        dosya = {"dosya": (s["dosya"], icerik[s["dosya"]], MIME)}
        if y["tip"] == "smm_recete":
            on = c.post("/api/v1/smm/receteler/onizle", files=dosya)
            denetle(on.status_code == 200 and on.json()["kapsam"] == "kismi" and on.json()["urun_sayisi"] == 3, f"reçete önizleme: {on.status_code}, kısmi, 3 ürün")
            yk = c.post("/api/v1/smm/receteler/yukle", files=dosya, data={"onay": "false"})
            denetle(yk.status_code == 200, f"reçete yükleme ({yk.status_code})")
        else:
            on = c.post(f"/api/v1/smm/donemler/{did}/veri/{y['kaynak']}/onizle", files=dosya)
            denetle(on.status_code == 200 and on.json()["sorunlu"] == [], f"{y['kaynak']} önizleme: {on.status_code}, okunan {on.json().get('okunan')}")
            yk = c.post(f"/api/v1/smm/donemler/{did}/veri/{y['kaynak']}", files=dosya, data={"onay": "false"})
            denetle(yk.status_code == 200, f"{y['kaynak']} yükleme ({yk.status_code}) {yk.text[:120] if yk.status_code != 200 else ''}")

    receteler = c.get("/api/v1/smm/receteler").json()["kayitlar"]
    denetle({x["ana_kod"] for x in receteler} == {"03-1", "02-1", "16-1"}, f"reçeteler veritabanında: {sorted(x['ana_kod'] for x in receteler)}")
    stok = {x["kod"]: x for x in c.get(f"/api/v1/smm/donemler/{did}/stok", params={"yalniz_hareketli": False}).json()["kayitlar"]}
    denetle(float(stok["HM-1"]["alim_miktar"]) == 50 and float(stok["HM-1"]["sayim_miktar"]) == 30, "alım (50) ve sayım (30) aynı dönemin stok tablosunda")
    kaynaklar = {x["kaynak"]: x["yuklendi"] for x in c.get(f"/api/v1/smm/donemler/{did}/veri").json()["kaynaklar"]}
    denetle(kaynaklar["alim"] and kaynaklar["sayim"] and not kaynaklar["iade"], "kontrol listesi: alım ve sayım yüklendi, iade yüklenmedi")
    print(f"\nHata sayısı: {hata}")
    return hata


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8051") else 0)
