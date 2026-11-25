"""SMM ekranlarında ekle / değiştir / sil denemesi (8048 test sunucusu, uydurma Ekim 2026 dönemi).

Her değişiklikten sonra: stok, sarf farkı, üretim maliyeti, SMM özeti, gider dağıtımı ve günlük tutarlı mı;
geri alınca (eski değer yazılınca / eklenen silinince) her şey kuruşu kuruşuna eski haline dönüyor mu; kilitli dönemde yazma reddediliyor mu.
Kullanım (proje kökünden): .venv/Scripts/python test-dongusu/deneme/11-25-2026-smm-ekle-degistir-sil.py
"""
from decimal import Decimal as D

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8048", timeout=180)
SONUC: list[str] = []
DON = 1


def yaz(ad, ok, not_=""):
    SONUC.append(f"{'TUTTU ' if ok else 'TUTMADI'} · {ad}{' · ' + not_ if not_ else ''}")


def esit(ad, a, b, tol="0.01"):
    a, b = D(str(a)), D(str(b))
    yaz(ad, abs(a - b) <= D(tol), f"ekran {a.quantize(D('0.01'))} · beklenen {b.quantize(D('0.01'))}")


def al(yol):
    r = c.get(f"/api/v1/smm/donemler/{DON}/{yol}")
    r.raise_for_status()
    return r.json()


def bos_deneme_kodu():
    """Stok kalemi silinemez (yalnız sıfırlanır); betik tekrar koşulabilsin diye her koşuda kullanılmamış bir 99.99.9NN kodu seçilir."""
    r = c.get(f"/api/v1/smm/donemler/{DON}/stok", params={"arama": "99.99.9", "yalniz_hareketli": False})
    r.raise_for_status()
    dolu = {k["kod"] for k in r.json()["kayitlar"]}
    return next(f"99.99.9{n:02d}" for n in range(100) if f"99.99.9{n:02d}" not in dolu)


def durum():
    oz, st, sf, ur, gd = al("ozet"), al("stok"), al("sarf-farki"), al("uretim"), al("gider-dagitimi")
    return {
        "smm": D(oz["smm"]), "ilk_madde": D(oz["ilk_madde"]), "uretim_maliyeti": D(oz["uretim_maliyeti"]), "donem_sonu_stok": D(oz["donem_sonu_stok"]),
        "stok_sarf": D(st["toplamlar"]["sarf_tutar"]), "stok_dss": D(st["toplamlar"]["dss_tutar"]),
        "stok": {k["kod"]: k for k in st["kayitlar"]},
        "uretim_toplam": sum(D(o["toplam"]) for o in ur["ozetler"]),
        "dagitim": {k["hesap"]: (D(k["mizan_tutari"] or 0), D(k["dagitilan"] or 0)) for k in gd["kaynaklar"]},
        "sarf_toplam": {k: str(v) for k, v in sf["toplamlar"].items()} if isinstance(sf.get("toplamlar"), dict) else sf.get("toplamlar"),
    }


def ayni(ad, a, b):
    farklar = [k for k in ("smm", "ilk_madde", "uretim_maliyeti", "donem_sonu_stok", "stok_sarf", "stok_dss", "uretim_toplam")
               if abs(a[k] - b[k]) > D("0.000001")]
    farklar += [f"dagitim {h}" for h in a["dagitim"] if a["dagitim"][h] != b["dagitim"].get(h)]
    yaz(ad, not farklar, ", ".join(farklar) or "her şey eski haline döndü")


def gunlukte(ad, baslik, neden):
    """En yeni kayıtlar arasında başlığı ve nedeni tutan kaydı arar (mizan kaydında hesap kodu metinde yer almaz)."""
    g = c.get("/api/v1/gunluk", params={"boyut": 30}).json()["kayitlar"]
    x = next((k for k in g if baslik in k.get("baslik", "") and k.get("neden") == neden), None)
    yaz(ad, x is not None and bool(x.get("neden")), f"{x['baslik']} · {x.get('eski')} → {x.get('yeni')} · neden: {x.get('neden')}" if x else "kayıt yok")


def main():
    c.post("/api/v1/kimlik/giris", json={"kullanici_adi": "muhasebe1", "sifre": "Deneme2026!"}).raise_for_status()
    global YENI_KOD
    YENI_KOD = bos_deneme_kodu()
    bas = durum()

    # 1. Stok ve Envanter: hammadde kaleminde sayım miktarını değiştir (sarf artar, dönem sonu stok azalır)
    kalem = next(k for k in bas["stok"].values() if k["tur"].startswith("0001") and D(k["sayim_miktar"]) > 0 and D(k["ortalama_fiyat"]) > 0)
    kod, eski_sayim = kalem["kod"], D(kalem["sayim_miktar"])
    yeni_sayim = (eski_sayim * D("0.9")).quantize(D("0.001"))
    r = c.patch(f"/api/v1/smm/donemler/{DON}/stok/{kod}", json={"sayim_miktar": str(yeni_sayim), "neden": "Sayım düzeltmesi denemesi"})
    yaz(f"1 stok kalemi {kod} sayım {eski_sayim} → {yeni_sayim} kaydedildi", r.status_code == 200, f"HTTP {r.status_code} {r.text[:120] if r.status_code != 200 else ''}")
    s1 = durum()
    k1 = s1["stok"][kod]
    beklenen_fark = (eski_sayim - yeni_sayim) * D(kalem["ortalama_fiyat"])
    esit("1 kalemin sarf tutarı farkı = sayım farkı × ortalama fiyat", D(k1["sarf_tutar"]) - D(kalem["sarf_tutar"]), beklenen_fark)
    esit("1 kalemin dönem sonu stok farkı = −aynı tutar", D(k1["dss_tutar"]) - D(kalem["dss_tutar"]), -beklenen_fark)
    esit("1 Stok sayfası toplam sarf farkı", s1["stok_sarf"] - bas["stok_sarf"], beklenen_fark)
    esit("1 SMM özeti ilk madde farkı", s1["ilk_madde"] - bas["ilk_madde"], beklenen_fark)
    esit("1 Üretim Maliyeti toplam farkı ile özetteki üretim maliyeti farkı aynı yönde ve tutarlı",
         s1["uretim_maliyeti"] - bas["uretim_maliyeti"], s1["ilk_madde"] - bas["ilk_madde"])
    gunlukte("1 günlükte sayım düzeltmesi nedeniyle", "SMM stok kalemi güncellendi", "Sayım düzeltmesi denemesi")
    c.patch(f"/api/v1/smm/donemler/{DON}/stok/{kod}", json={"sayim_miktar": str(eski_sayim), "neden": "Deneme geri alındı"}).raise_for_status()
    ayni("1 eski sayım yazılınca her şey eski haline döndü", bas, durum())

    # 2. Stok: yeni kalem aç (Excel'de olmayan) → sonra sıfırla
    r = c.post(f"/api/v1/smm/donemler/{DON}/stok", json={"kod": YENI_KOD, "ad": "Deneme ambalaj", "birim": "AD", "tur": "0008-Ambalaj Malzeme",
                                                        "mizan_kodu": "150.01", "alim_miktar": "100", "alim_tutar": "1000", "sayim_miktar": "40", "neden": "Yeni kalem denemesi"})
    yaz("2 yeni stok kalemi açıldı", r.status_code == 201, f"HTTP {r.status_code} {r.text[:150] if r.status_code != 201 else ''}")
    if r.status_code == 201:
        s2 = durum()
        k2 = s2["stok"].get(YENI_KOD)
        yaz("2 yeni kalem Stok sayfasında", k2 is not None)
        if k2:
            esit("2 yeni kalemin sarf tutarı = 60 × 10 TL", k2["sarf_tutar"], "600")
            esit("2 SMM özeti ilk madde 600 TL arttı", s2["ilk_madde"] - bas["ilk_madde"], "600")
        r2 = c.post(f"/api/v1/smm/donemler/{DON}/stok", json={"kod": YENI_KOD, "ad": "x", "neden": "tekrar"})
        yaz("2 aynı kodla ikinci kalem reddedildi (409)", r2.status_code == 409, r2.json().get("mesaj", ""))
        c.patch(f"/api/v1/smm/donemler/{DON}/stok/{YENI_KOD}", json={"alim_miktar": "0", "alim_tutar": "0", "sayim_miktar": "0", "neden": "Deneme kalemi sıfırlandı"}).raise_for_status()
        ayni("2 kalem sıfırlanınca toplamlar eski haline döndü", bas, durum())

    # 3. Gider mizanı: 720 bakiyesini değiştir → gider dağıtımı
    giderm = {x["hesap"]: x for x in al("mizan/gider")["kayitlar"]}
    eski720 = D(giderm["720"]["bakiye"])
    r = c.patch(f"/api/v1/smm/donemler/{DON}/mizan/gider/720", json={"bakiye": str(eski720 + 100000), "neden": "720 düzeltme denemesi"})
    yaz("3 gider mizanı 720 +100.000 TL kaydedildi", r.status_code == 200, f"HTTP {r.status_code} {r.text[:150] if r.status_code != 200 else ''}")
    s3 = durum()
    esit("3 Gider dağıtımı: 720 mizan tutarı +100.000", s3["dagitim"]["720"][0] - bas["dagitim"]["720"][0], "100000")
    SONUC.append(f"BİLGİ   · 3 720 dağıtılan: {bas['dagitim']['720'][1]} → {s3['dagitim']['720'][1]} · SMM: {bas['smm']:.2f} → {s3['smm']:.2f}")
    gunlukte("3 günlükte mizan düzeltmesi nedeniyle", "SMM mizan satırı güncellendi", "720 düzeltme denemesi")
    c.patch(f"/api/v1/smm/donemler/{DON}/mizan/gider/720", json={"bakiye": str(eski720), "neden": "Deneme geri alındı"}).raise_for_status()
    ayni("3 eski bakiye yazılınca her şey eski haline döndü", bas, durum())

    # 4. Stok mizanı: elle satır ekle, sonra sil
    r = c.post(f"/api/v1/smm/donemler/{DON}/mizan/stok", json={"hesap": "157.99", "ad": "Deneme stok hesabı", "bakiye": "1234.56", "neden": "Elle satır denemesi"})
    yaz("4 stok mizanına elle satır eklendi", r.status_code == 201, f"HTTP {r.status_code} {r.text[:150] if r.status_code != 201 else ''}")
    sm = al("mizan/stok")
    yaz("4 eklenen satır mizanda ve 'elle' sayılıyor", any(x["hesap"] == "157.99" for x in sm["kayitlar"]) and (sm.get("elle") or 0) >= 1, f"elle: {sm.get('elle')}")
    r = c.delete(f"/api/v1/smm/donemler/{DON}/mizan/stok/157.99", params={"neden": "Deneme satırı silindi"})
    yaz("4 elle satır silindi", r.status_code == 200 and not any(x["hesap"] == "157.99" for x in al("mizan/stok")["kayitlar"]), f"HTTP {r.status_code}")
    ayni("4 sonrası her şey eski haline döndü", bas, durum())

    # 5. Üretim süresi: dolum süresini iki katına çıkar → işçilik dağıtımı, sonra geri al; yeni süre ekle ve sil
    sureler = al("sureler")["kayitlar"]
    s = sureler[0]
    r = c.put(f"/api/v1/smm/sureler/{s['id']}", json={"dolum_sn": str(D(s["dolum_sn"]) * 2), "neden": "Süre denemesi"})
    yaz(f"5 üretim süresi ({s['kod']}) dolum sn {s['dolum_sn']} → ×2 kaydedildi", r.status_code == 200, f"HTTP {r.status_code} {r.text[:150] if r.status_code != 200 else ''}")
    s5 = durum()
    esit("5 dağıtılan işçilik toplamı süre değişince korunur (yalnız ürünler arası pay değişir)", s5["dagitim"]["720"][1], bas["dagitim"]["720"][1])
    u5 = {(k.get("asama"), k.get("kod")): k for k in al("uretim")["kayitlar"]}
    SONUC.append(f"BİLGİ   · 5 üretim kayıt sayısı {len(u5)}; SMM {bas['smm']:.2f} → {s5['smm']:.2f}")
    c.put(f"/api/v1/smm/sureler/{s['id']}", json={"dolum_sn": s["dolum_sn"], "neden": "Deneme geri alındı"}).raise_for_status()
    ayni("5 eski süre yazılınca her şey eski haline döndü", bas, durum())
    r = c.post(f"/api/v1/smm/donemler/{DON}/sureler", json={"mamul_kod": "03.99.999", "ad": "Deneme ürün", "vardiya_uretim": "1000", "dolum_sn": "1", "neden": "Yeni süre denemesi"})
    yaz("5 yeni üretim süresi eklendi", r.status_code == 201, f"HTTP {r.status_code} {r.text[:150] if r.status_code != 201 else ''}")
    if r.status_code == 201:
        yid = r.json()["id"]
        r = c.delete(f"/api/v1/smm/sureler/{yid}", params={"neden": "Deneme süresi silindi"})
        yaz("5 eklenen süre silindi", r.status_code == 204, f"HTTP {r.status_code} {r.text[:150] if r.status_code != 204 else ''}")
    ayni("5 sonrası her şey eski haline döndü", bas, durum())

    # 6. Kilitli dönemde yazma reddedilir
    r = c.put(f"/api/v1/smm/donemler/{DON}/kilit", json={"kilitli": True, "neden": "Kilit denemesi"})
    if r.status_code == 200:
        r2 = c.patch(f"/api/v1/smm/donemler/{DON}/stok/{kod}", json={"sayim_miktar": "1", "neden": "kilitliyken"})
        yaz("6 kilitli dönemde stok düzeltmesi reddedildi", r2.status_code == 409, r2.json().get("mesaj", ""))
        r3 = c.patch(f"/api/v1/smm/donemler/{DON}/mizan/gider/720", json={"bakiye": "1", "neden": "kilitliyken"})
        yaz("6 kilitli dönemde mizan düzeltmesi reddedildi", r3.status_code == 409, r3.json().get("mesaj", ""))
        c.post("/api/v1/kimlik/giris", json={"kullanici_adi": "direktor", "sifre": "Deneme2026!"})
        r4 = c.put(f"/api/v1/smm/donemler/{DON}/kilit", json={"kilitli": False, "neden": "Kilit denemesi bitti"})
        yaz("6 kilit Genel Direktör tarafından açıldı", r4.status_code == 200, f"HTTP {r4.status_code} {r4.text[:120] if r4.status_code != 200 else ''}")
    else:
        yaz("6 dönem kilitlenebildi", False, f"HTTP {r.status_code} {r.text[:150]}")
    ayni("SON: dönem başlangıçtaki haliyle aynı", bas, durum())

    tuttu = sum(1 for x in SONUC if x.startswith("TUTTU"))
    olcu = sum(1 for x in SONUC if not x.startswith("BİLGİ"))
    print("\n".join(SONUC))
    print(f"\nTOPLAM: {tuttu} / {olcu} tuttu")
    with open(__file__.replace(".py", "-sonuc.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SONUC) + f"\n\nTOPLAM: {tuttu} / {olcu}\n")


if __name__ == "__main__":
    main()
