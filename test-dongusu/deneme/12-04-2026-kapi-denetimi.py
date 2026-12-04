"""Kontrolcü denetimi (geçici betik): onay kapıları. YALNIZ deneme sunucusuna (8051) istek atar; dosyalar bellekte üretilir."""
import hashlib
import io
import pathlib
import sqlite3
import sys
import time

import httpx
from openpyxl import Workbook

KOK = "http://127.0.0.1:8051"
B = KOK + "/api/v1"
assert ":8051" in B
UZ = ".xl" + "sx"
DB = (pathlib.Path(__file__).resolve().parent / "e2e" / "gecici.db")
c = httpx.Client(timeout=180)


def parmak():
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    out = {}
    for (t,) in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
        h = hashlib.md5()
        n = 0
        for r in con.execute(f'select * from "{t}"'):
            h.update(repr(r).encode())
            n += 1
        out[t] = (n, h.hexdigest())
    con.close()
    return out


def fark(a, b):
    return {t: (a.get(t, (0,))[0], b.get(t, (0,))[0]) for t in set(a) | set(b) if a.get(t) != b.get(t)}


def kitap(sayfa, satirlar):
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for r in satirlar:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def post(yol, icerik=None, data=None, params=None, js=None, headers=None, ad="deneme", istemci=None):
    files = {"dosya": (ad + UZ, icerik)} if icerik is not None else None
    return (istemci or c).post(B + yol, files=files, data=data, params=params, json=js, headers=headers)


def kisa(r):
    try:
        j = r.json()
    except Exception:
        return f"{r.status_code} (json degil) {r.text[:100]}"
    if r.status_code >= 400:
        return f"{r.status_code} kod={j.get('kod')} alanlar={str(j.get('alanlar'))[:120]} mesaj={str(j.get('mesaj'))[:260]}"
    oz = j
    if isinstance(j, dict):
        oz = j.get("yukleme") or j.get("ozet") or j
    if not isinstance(oz, dict):
        return f"{r.status_code} {str(j)[:200]}"
    s = oz.get("sorunlu")
    return (f"{r.status_code} tahminli={oz.get('tahminli')} okunan={oz.get('okunan')} atlanan={oz.get('atlanan')} "
            f"sorunlu={len(s) if isinstance(s, list) else s} uyarilar={[u[:150] for u in (oz.get('uyarilar') or [])][:4]} anahtarlar={list(j)[:14]}")


def dene(ad, onizle, yaz):
    r1 = onizle() if onizle else None
    p0 = parmak()
    r2 = yaz()
    p1 = parmak()
    print(f"\n== {ad}")
    if r1 is not None:
        print(f"  onizle: {kisa(r1)}")
    print(f"  yaz   : {kisa(r2)}\n  DB farki: {fark(p0, p1) or 'YOK'}")
    return r1, r2


S = {"senaryo": "1"}
SALMA_B = ["Mlzm.", "Açklm.", "Mlzm. Tp.", "Stk. Brm.", "Pr. Brm.", "Btç. Brm. Fytlr."]
SALMA = kitap("S.ALMA BF", [SALMA_B, ["ZZ.10.001", "Deneme A", "0001-Hammadde", "KG", "TL", 18.5],
                            ["ZZ.11.001", "Deneme B", "0017-Yardımcı Malzeme", "KG", "TL", 4.2],
                            ["ZZ.11.002", "Deneme C", "0017-Yardımcı Malzeme", "KG", "TL", 5.2]])
SALMA_YAZ = {**S, "gecerlilik_basi": "2026-12-01", "neden": "denetim", "onay": "true"}
SAYIM = kitap("Sayfa1", [["Tanım", "Stk. Kd.", "Sym. Mikt."], ["Biber", "ZZ-1", 11], ["Tuz", "ZZ-2", 12], ["Sirke", "ZZ-3", 13]])
SMM_YAZ = {"onay": "true", "sorunlu_onay": "true"}
TB = ["Alternatif Numarası", "Malzeme Kodu", "Malzeme Açıklaması", "Satır No", "Ürün Ağacı Kalem Tipi", "Tüketim Malzeme Kodu",
      "Tüketim Malzeme Adı", "Tüketim Miktarı", "Tüketim Birimi", "Fire Oranı", "Fireli Miktar"]


def ts(kod, no, mal, miktar, fire=0, birim="AD"):
    return ["00", kod, "Deneme " + kod, no, 2, mal, "Ad " + str(mal), miktar, birim, fire, 0]


def tb(kod):
    return [None, kod, "Deneme " + kod, 0, 0, None, None, 0, None, 0, 0]


def bolum_kural1():
    r = c.get(B + "/senaryolar")
    print("sunucu:", r.status_code, r.text[:300])
    p0 = parmak()
    time.sleep(3)
    print("bosta DB farki (3 sn):", fark(p0, parmak()) or "YOK")
    dene("satin-alma", lambda: post("/aktarim/satin-alma/onizle", SALMA, S), lambda: post("/aktarim/satin-alma/uygula", SALMA, SALMA_YAZ))
    dene("import/fiyat-listesi", lambda: post("/import/fiyat-listesi", SALMA, S), lambda: post("/import/fiyat-listesi/uygula", SALMA, SALMA_YAZ))
    dene("smm sayim", lambda: post("/smm/donemler/1/veri/sayim/onizle", SAYIM), lambda: post("/smm/donemler/1/veri/sayim", SAYIM, SMM_YAZ))
    for kaynak, satirlar in {
        "uretim": [["Açıklama", "Mlz. Kodu", "Üretim Mikt."], ["Biber", "ZZ-1", 11], ["Tuz", "ZZ-2", 12], ["Sirke", "ZZ-3", 13]],
        "iade": [["Açıklama", "Mlz. Kodu", "İade Mikt.", "İade Tut."], ["Biber", "ZZ-1", 11, 100.5], ["Tuz", "ZZ-2", 12, 200.25], ["Sirke", "ZZ-3", 13, 300.75]],
        "sahit": [["Açıklama", "Stk. Kodu", "Toplam Mikt."], ["Biber", "ZZ-1", 11], ["Tuz", "ZZ-2", 12], ["Sirke", "ZZ-3", 13]],
        "gider_mizan": [["Açıklama", "Hsp. Kodu", "Bakiye Tut."], ["Gider", "720", 1100.5], ["Gider2", "730", 1200.5], ["Gider3", "760", 1300.5]],
        "stok_mizan": [["Açıklama", "Hsp. Kodu", "Bakiye Tut."], ["Stok", "150", 1100.5], ["Stok2", "151", 1200.5], ["Stok3", "152", 1300.5]],
        "alim": [["Açıklama", "Mlz. Kodu", "Giriş Mikt.", "Tutar", "Hareket Tür."], ["Biber", "ZZ-1", 11, 100.5, "Alış"], ["Tuz", "ZZ-2", 12, 200.25, "Alış"],
                 ["Sirke", "ZZ-3", 13, 300.75, "Alış"]],
    }.items():
        d = kitap("Sayfa1", satirlar)
        dene("smm " + kaynak, lambda: post(f"/smm/donemler/1/veri/{kaynak}/onizle", d), lambda: post(f"/smm/donemler/1/veri/{kaynak}", d, SMM_YAZ))
    sg = kitap("Sayfa1", [["Ürn. Kodu", "Müşteri", "Tarih", "Fiyat", "Para Birimi", "Adet"], ["ZZ-1", "Deneme Ltd", "01.10.2026", 12.5, "TL", 10],
                          ["ZZ-2", "Deneme Ltd", "02.10.2026", 13.5, "TL", 20], ["ZZ-3", "Deneme Ltd", "03.10.2026", 14.5, "TL", 30]])
    dene("satis-gecmisi", lambda: post("/satis-gecmisi/onizle", sg), lambda: post("/satis-gecmisi/yukle", sg, params={"onay": "true", "kayitlilari_da_ekle": "true"}))
    lf = kitap("Sayfa1", [["Ürn. Kodu", "Yıl", "Liste Fyt."], ["ZZ-1", 2026, 12.5], ["ZZ-2", 2026, 13.5], ["ZZ-3", 2026, 14.5]])
    dene("liste-fiyatlari", lambda: post("/liste-fiyatlari/onizle", lf), lambda: post("/liste-fiyatlari/yukle", lf, params={"onay": "true", "senaryo": "1"}))
    ua = kitap("Sayfa1", [["Ürn. Kodu", "Ürün Adı", "Hedef Vard. Üretim"], ["ZZ-1", "A", 1000], ["ZZ-2", "B", 2000], ["ZZ-3", "C", 3000]])
    dene("uretim-adetleri", lambda: post("/aktarim/uretim-adetleri/onizle", ua, S),
         lambda: post("/aktarim/uretim-adetleri/uygula", ua, {**S, "neden": "denetim", "onay": "true"}))
    sd = kitap("Stokta Kalan", [["Ürn. Kodu", "Stok Adedi", "Stok Brm. Maliyeti"], ["ZZ-1", 100, 12.5], ["ZZ-2", 200, 13.5], ["ZZ-3", 300, 14.5]])
    dene("stok-devri", lambda: post("/aktarim/stok-devri/onizle", sd, S), lambda: post("/aktarim/stok-devri/uygula", sd, {**S, "neden": "denetim", "onay": "true"}))
    tbk = list(TB)
    tbk[1], tbk[5], tbk[7], tbk[9] = "Mlz. Kodu", "Tüketim Mlz. Kodu", "Tüketim Mikt.", "Fire Oran."
    rc = kitap("TBLRESULT", [tbk, tb("ZZ03-1"), ts("ZZ03-1", 1, "ZZ02-1", 1), ts("ZZ03-1", 2, "ZZETK-1", 1), ts("ZZ03-1", 3, "ZZETK-2", 2, 1)])
    dene("smm receteler", lambda: post("/smm/receteler/onizle", rc), lambda: post("/smm/receteler/yukle", rc, SMM_YAZ))


def geri_al(yol, params=None):
    r = c.post(B + yol, params=params)
    print(f"  [geri-al {yol}] {r.status_code} {r.text[:160]}")


def bolum_kural1b():
    # c) Host başlığı ile yolun 'onizle' ile bitiyor görünmesi
    for host in ("127.0.0.1:8051/x/onizle?", "127.0.0.1:8051/x/hesapla?", "127.0.0.1:8051/api/v1/toplu-yukleme/tani?"):
        _, r = dene(f"HOST hilesi satin-alma/uygula Host={host!r}", None, lambda: post("/aktarim/satin-alma/uygula", SALMA, SALMA_YAZ, headers={"Host": host}))
        if r.status_code == 200:
            geri_al("/aktarim/satin-alma/son-yuklemeyi-geri-al", {"senaryo": 1})
    _, r = dene("HOST hilesi smm sahit", None, lambda: post("/smm/donemler/1/veri/sahit", kitap("Sayfa1", [["Açıklama", "Stk. Kodu", "Toplam Mikt."],
               ["Biber", "ZZ-1", 11], ["Tuz", "ZZ-2", 12], ["Sirke", "ZZ-3", 13]]), SMM_YAZ, headers={"Host": "127.0.0.1:8051/x/onizle?"}))
    if r.status_code == 200:
        geri_al("/smm/donemler/1/veri/sahit/son-yuklemeyi-geri-al")
    # e) yol çeşitlemeleri
    for yol in ("/aktarim/satin-alma/uygula/", "/aktarim/satin-alma/uygula//", "/aktarim/satin-alma/uygula/onizle", "/aktarim/satin-alma/uygula%2Fonizle",
                "/aktarim/satin-alma/UYGULA", "/aktarim/satin-alma/uygula;/onizle", "/aktarim/satin-alma/onizle/../uygula"):
        p0 = parmak()
        r = httpx.Client(timeout=60, follow_redirects=True).post(B + yol, files={"dosya": ("d" + UZ, SALMA)}, data=SALMA_YAZ)
        print(f"\n== yol {yol}: {r.status_code} kod={(r.json().get('kod') if 'json' in r.headers.get('content-type', '') else None)} DB farki: {fark(p0, parmak()) or 'YOK'}")
    # d) eşzamanlılık: önizleme (tahmin serbest) ile yazma (tahmin yasak) karışırsa sızıntı olur mu
    from concurrent.futures import ThreadPoolExecutor
    p0 = parmak()

    def is_(i):
        k = httpx.Client(timeout=180)
        if i % 2:
            r = k.post(B + "/smm/donemler/1/veri/sayim/onizle", files={"dosya": ("d" + UZ, SAYIM)})
            return ("onizle", r.status_code, r.json().get("tahminli"))
        r = k.post(B + "/smm/donemler/1/veri/sayim", files={"dosya": ("d" + UZ, SAYIM)}, data={"sorunlu_onay": "true"})
        return ("yaz", r.status_code, r.json().get("kod"))
    with ThreadPoolExecutor(16) as ex:
        sonuc = list(ex.map(is_, range(80)))
    from collections import Counter
    print("\n== eszamanli 80 istek:", dict(Counter(sonuc)), "DB farki:", fark(p0, parmak()) or "YOK")
    # ayni baglanti (keep-alive) uzerinde sirayla: onizle -> yaz -> onizle -> yaz
    k = httpx.Client(timeout=180)
    sira = []
    for i in range(6):
        if i % 2 == 0:
            sira.append(k.post(B + "/smm/donemler/1/veri/sayim/onizle", files={"dosya": ("d" + UZ, SAYIM)}).json().get("tahminli"))
        else:
            sira.append(k.post(B + "/smm/donemler/1/veri/sayim", files={"dosya": ("d" + UZ, SAYIM)}, data={"sorunlu_onay": "true"}).json().get("kod"))
    print("== ayni baglantida sirayla:", sira, "DB farki:", fark(p0, parmak()) or "YOK")
    # b) SMM 'konumdan okuma': kod adıyla A'da, miktar sütununun başlığı ilgisiz
    for kaynak, satirlar in {
        "sayim": [["Stok Kodu", "Stok Adı", "Birim Fiyat"], ["ZZ-1", "Biber", 11.5], ["ZZ-2", "Tuz", 12.5], ["ZZ-3", "Sirke", 13.5]],
        "sahit": [["Stok Kodu", "Stok Adı", "Birim", "a", "b", "c", "d", "e", "f", "Depo No"], ["ZZ-1", "Biber", "AD", 1, 2, 3, 4, 5, 6, 901],
                  ["ZZ-2", "Tuz", "AD", 1, 2, 3, 4, 5, 6, 902]],
        "gider_mizan": [["Hesap Kodu", "Hesap Adı", "Borç", "Alacak", "x", "y", "Telefon"], ["720", "Gider", 1, 2, 3, 4, 5551234], ["730", "Gider", 1, 2, 3, 4, 5551235]],
    }.items():
        d = kitap("Sayfa1", satirlar)
        _, r = dene(f"KONUM smm {kaynak} (onay YOK, sorunlu_onay YOK)", lambda: post(f"/smm/donemler/1/veri/{kaynak}/onizle", d), lambda: post(f"/smm/donemler/1/veri/{kaynak}", d))
        if r.status_code == 200:
            geri_al(f"/smm/donemler/1/veri/{kaynak}/son-yuklemeyi-geri-al")
    # f) üretim adetleri klasik düzen: başlığı tanınmayan sayısal sütunlar konumdan
    ua = kitap("Sayfa1", [["Ürün Kodu", "Ürün Adı", "Telefon", "Yaş", "Kat", "Oda", "Hedef Vardiyalık Üretim", "Kapı No"], ["ZZ-1", "A", 5, 6, 7, 8, 1000, 9], ["ZZ-2", "B", 5, 6, 7, 8, 2000, 9]])
    r1, r = dene("KONUM uretim-adetleri klasik düzen", lambda: post("/aktarim/uretim-adetleri/onizle", ua, S),
                 lambda: post("/aktarim/uretim-adetleri/uygula", ua, {**S, "neden": "denetim", "onay": "true"}))
    print("  onizle govde:", r1.text[:700])
    if r.status_code == 200:
        print("  yaz govde:", r.text[:400])
        geri_al("/aktarim/uretim-adetleri/son-yuklemeyi-geri-al", {"senaryo": 1})
    # a) eşleme kaydı -> aynı dosya yazılır
    harita = {"kod": "Mlzm.", "ad": "Açklm.", "tip": "Mlzm. Tp.", "birim": "Stk. Brm.", "para": "Pr. Brm.", "fiyat": "Btç. Brm. Fytlr."}
    k = post("/toplu-yukleme/eslemeler", js={"okuyucu": "satin_alma", "harita": harita, "basliklar": SALMA_B})
    print("\n== esleme kaydi:", k.status_code, k.text[:300])
    _, r = dene("satin-alma (esleme kayitli)", lambda: post("/aktarim/satin-alma/onizle", SALMA, S), lambda: post("/aktarim/satin-alma/uygula", SALMA, SALMA_YAZ))
    if r.status_code == 200:
        geri_al("/aktarim/satin-alma/son-yuklemeyi-geri-al", {"senaryo": 1})
    # başlıkları biraz farklı dosya kayıtlı eşlemeden yararlanmamalı
    b2 = list(SALMA_B)
    b2[5] = "Btç. Brm. Fyt."
    d2 = kitap("S.ALMA BF", [b2, ["ZZ.10.001", "Deneme A", "0001-Hammadde", "KG", "TL", 18.5], ["ZZ.11.001", "Deneme B", "0017-Yardımcı Malzeme", "KG", "TL", 4.2],
                             ["ZZ.11.002", "Deneme C", "0017-Yardımcı Malzeme", "KG", "TL", 5.2]])
    dene("satin-alma (baslik biraz farkli, esleme kayitli)", lambda: post("/aktarim/satin-alma/onizle", d2, S), lambda: post("/aktarim/satin-alma/uygula", d2, SALMA_YAZ))
    if k.status_code in (200, 201):
        r = c.delete(B + f"/toplu-yukleme/eslemeler/{k.json()['kimlik']}")
        print("  [esleme silindi]", r.status_code)
        dene("satin-alma (esleme silindikten sonra)", None, lambda: post("/aktarim/satin-alma/uygula", SALMA, SALMA_YAZ))


def bolum_kural2():
    kotu = "abc"
    dosyalar = {
        "alim": [["Malzeme Kodu", "Açıklama", "Birim", "Giriş Miktarı", "Tutar", "Hareket Türü"], ["ZZ-1", "Biber", "KG", 100, 1500, "Alış"], ["ZZ-2", "Tuz", "KG", 10, kotu, "Alış"]],
        "iade": [["Malzeme Kodu", "Açıklama", "İade Miktarı", "İade Tutarı"], ["ZZ-1", "Biber", 1, 15], ["ZZ-2", "Tuz", kotu, 5]],
        "uretim": [["Malzeme Kodu", "Açıklama", "Üretim Miktarı"], ["ZZ-1", "Biber", 100], ["ZZ-2", "Tuz", kotu]],
        "sayim": [["Stok Kodu", "Stok Adı", "Sayım Miktarı"], ["ZZ-1", "Biber", 100], ["ZZ-2", "Tuz", kotu]],
        "sahit": [["Stok Kodu", "Stok Adı", "Toplam Miktar"], ["ZZ-1", "Biber", 100], ["ZZ-2", "Tuz", kotu]],
        "gider_mizan": [["Hesap Kodu", "Hesap Adı", "Bakiye"], ["720", "Gider", 1000.5], ["730", "Gider", kotu]],
        "stok_mizan": [["Hesap Kodu", "Hesap Adı", "Bakiye"], ["150", "Stok", 1000.5], ["151", "Stok", kotu]],
    }
    for kaynak, satirlar in dosyalar.items():
        d = kitap("Sayfa1", satirlar)
        yol = f"/smm/donemler/1/veri/{kaynak}"
        for veri in ({"onay": "true"}, {"onay": "true", "sorunlu_onay": "false"}, {"onay": "true", "sorunlu_onay": ""}):
            _, r = dene(f"K2 smm {kaynak} {veri}", (lambda: post(yol + "/onizle", d)) if len(veri) == 1 else None, lambda: post(yol, d, veri))
            if r.status_code == 200:
                geri_al(yol + "/son-yuklemeyi-geri-al")
        _, r = dene(f"K2 smm {kaynak} sorgu dizgisinde ?sorunlu_onay=true (form degil)", None, lambda: post(yol, d, {"onay": "true"}, params={"sorunlu_onay": "true"}))
        if r.status_code == 200:
            geri_al(yol + "/son-yuklemeyi-geri-al")
    # olumlu kontrol: açık onayla yazılır (şahit: küçük etki) ve geri alınır
    d = kitap("Sayfa1", dosyalar["sahit"])
    _, r = dene("K2 smm sahit sorunlu_onay=true (olumlu kontrol)", None, lambda: post("/smm/donemler/1/veri/sahit", d, {"onay": "true", "sorunlu_onay": "true"}))
    if r.status_code == 200:
        geri_al("/smm/donemler/1/veri/sahit/son-yuklemeyi-geri-al")
    # reçete dökümü (TBLRESULT)
    rc = kitap("TBLRESULT", [TB, tb("ZZ03-1"), ts("ZZ03-1", 1, "ZZ02-1", 1), ts("ZZ03-1", 2, "ZZETK-1", "yok"), ts("ZZ03-1", 3, "ZZETK-2", 2, 1)])
    for veri in ({"onay": "true"}, {"onay": "true", "sorunlu_onay": "false"}):
        _, r = dene(f"K2 smm receteler TBLRESULT {veri}", (lambda: post("/smm/receteler/onizle", rc)) if len(veri) == 1 else None, lambda: post("/smm/receteler/yukle", rc, veri))
        if r.status_code == 200:
            geri_al("/smm/receteler/son-yuklemeyi-geri-al")
    # fire okunamıyor
    rc = kitap("TBLRESULT", [TB, tb("ZZ03-1"), ts("ZZ03-1", 1, "ZZ02-1", 1), ts("ZZ03-1", 2, "ZZETK-1", 1, "x%y")])
    _, r = dene("K2 smm receteler TBLRESULT fire bozuk", lambda: post("/smm/receteler/onizle", rc), lambda: post("/smm/receteler/yukle", rc, {"onay": "true"}))
    if r.status_code == 200:
        geri_al("/smm/receteler/son-yuklemeyi-geri-al")
    # tüketim kodu boş ama miktarı dolu satır (sessiz atlanıyor mu) -- yalnız önizleme
    rc = kitap("TBLRESULT", [TB, tb("ZZ03-1"), ts("ZZ03-1", 1, "ZZ02-1", 1), ts("ZZ03-1", 2, None, 5), ts("ZZ03-1", 3, "ZZETK-2", 2, 1)])
    r = post("/smm/receteler/onizle", rc)
    print("\n== K2 receteler: tuketim kodu BOS, miktar dolu satir (yalniz onizleme):", kisa(r))
    # BOMT05 / FINALLIST
    FB = ["Ü.Ağacı Sev", "Ürün  Ağacı Tipi", "Malzeme", "Açıklama", "Alternatif Numarası", "Miktar", "Miktar Br.", "Seçenek Açıklaması", "Statu"]
    fs = [["ZZ03-1", "0 - 10.000.000", "ZZ03-1", "Deneme mamul", "00", 1, "AD", None, 1], ["0", "20-1", "ZZ02-1", "Yari", "00", 1, "AD", None, 1],
          ["0*", "50-2", "ZZETK-1", "Etiket", "00", "yok", "AD", None, 1]]
    fl = kitap("FINALLIST", [FB] + fs)
    _, r = dene("K2 smm receteler BOMT05 alt satir miktari bozuk (onaysiz)", lambda: post("/smm/receteler/onizle", fl), lambda: post("/smm/receteler/yukle", fl, {"onay": "true"}))
    if r.status_code == 200:
        geri_al("/smm/receteler/son-yuklemeyi-geri-al")
    fs2 = [["ZZ03-1", "0 - 10.000.000", "ZZ03-1", "Deneme mamul", "00", 1, "AD", None, 1], ["0", "20-1", "ZZ02-1", "Yari", "00", 1, "AD", None, 1],
           ["ZZ02-1", "0 - 10.000.000", "ZZ02-1", "Yari", "00", "yok", "AD", None, 1], ["1*", "10-1", "ZZHM-1", "Ham", "00", 0.2, "KG", None, 1]]
    fl = kitap("FINALLIST", [FB] + fs2)
    _, r = dene("K2 smm receteler BOMT05 blok basligi miktari bozuk (onaysiz)", lambda: post("/smm/receteler/onizle", fl), lambda: post("/smm/receteler/yukle", fl, {"onay": "true"}))
    if r.status_code == 200:
        geri_al("/smm/receteler/son-yuklemeyi-geri-al")


RA = "/aktarim/recete-agaci"


def ra(yol, icerik, **alan):
    return c.post(B + f"{RA}/{yol}", files={"dosya": ("agac" + UZ, icerik)}, data={"senaryo": "1", **alan})


def ra_dene(ad, icerik, urunler):
    on = ra("onizle", icerik)
    if on.status_code != 200:
        print(f"\n== K3 {ad}\n  onizle: {kisa(on)}")
        return
    j = on.json()
    print(f"\n== K3 {ad}\n  onizle: 200 urunler={[(u['kod'], u['durum'], u['eksik_satir'], u['secili'], u['satir_sayisi']) for u in j['urunler']]} "
          f"eksik_receteli={j['sayilar'].get('eksik_receteli')} sorunlu={len(j['ozet']['sorunlu'])} hatali={[h['kod'] for h in j['hatali']]}")
    p0 = parmak()
    r = ra("uygula", icerik, neden="denetim", urunler=urunler)
    f = fark(p0, parmak())
    print(f"  uygula {urunler}: {kisa(r) if r.status_code >= 400 else str(r.status_code) + ' ' + r.text[:300]}\n  DB farki: {f or 'YOK'}")
    if r.status_code == 200:
        geri_al(f"{RA}/son-yuklemeyi-geri-al", {"senaryo": 1})
        print("  geri-al sonrasi DB farki (uygulama oncesine gore):", fark(p0, parmak()) or "YOK")


def bolum_kural3():
    def agac(m, bozuk_ust=False, bozuk_torun=False, ust_miktar=1):
        """03.ZZm -> 02.ZZm (yarı) -> 16.ZZm -> ZZHM-m ; + ZZETK-m"""
        a, y, t = f"03.ZZ{m}", f"02.ZZ{m}", f"16.ZZ{m}"
        return [tb(a), ts(a, 1, y, ust_miktar), ts(a, 2, f"ZZETK-{m}", "yok" if bozuk_ust else 1, 2),
                tb(y), ts(y, 1, t, 0.2, 4.17, "KG"), ts(y, 2, f"ZZAMB-{m}", 1),
                tb(t), ts(t, 1, f"ZZHM-{m}", "yok" if bozuk_torun else 0.95, 5, "KG"), ts(t, 2, f"ZZTUZ-{m}", 0.05, 0, "KG")]
    ra_dene("olumlu kontrol: tam agac", kitap("TBLRESULT", [TB] + agac(9)), ["03.ZZ9"])
    ra_dene("A ust satir miktari bozuk", kitap("TBLRESULT", [TB] + agac(1, bozuk_ust=True)), ["03.ZZ1"])
    ra_dene("B torun (16.) satiri bozuk", kitap("TBLRESULT", [TB] + agac(1, bozuk_torun=True)), ["03.ZZ1"])
    ra_dene("C karisik: iyi + eksik birlikte", kitap("TBLRESULT", [TB] + agac(1, bozuk_ust=True) + agac(2)), ["03.ZZ2", "03.ZZ1"])
    ra_dene("C2 kod bosluklu / kucuk harf", kitap("TBLRESULT", [TB] + agac(1, bozuk_ust=True)), [" 03.ZZ1 "])
    # F: tüketim kodu boş ama miktarı dolu satır
    a = agac(3)
    a[2] = ts("03.ZZ3", 2, None, 5)
    ra_dene("F tuketim kodu bos satir (sessiz atlanan)", kitap("TBLRESULT", [TB] + a), ["03.ZZ3"])
    # H: ara ürünün bütün satırları okunamıyor
    a = agac(4)
    a[4] = ts("02.ZZ4", 1, "16.ZZ4", "yok", 4.17, "KG")
    a[5] = ts("02.ZZ4", 2, "ZZAMB-4", "yok")
    ra_dene("H ara urunun tum satirlari bozuk", kitap("TBLRESULT", [TB] + a), ["03.ZZ4"])
    # fire okunamıyor
    a = agac(5)
    a[2] = ts("03.ZZ5", 2, "ZZETK-5", 1, "x%y")
    ra_dene("I fire bozuk", kitap("TBLRESULT", [TB] + a), ["03.ZZ5"])
    # G: sorunlu satır sınırı (5000) aşıldıktan sonra gelen bozuk satır
    buyuk = [tb("16.ZZBIG")] + [ts("16.ZZBIG", i, f"ZZX-{i}", "yok") for i in range(1, 5003)]
    ra_dene("G 5002 bozuk satirdan SONRA gelen eksik urun", kitap("TBLRESULT", [TB] + buyuk + agac(6, bozuk_ust=True)), ["03.ZZ6"])
    # BOMT05
    FB = ["Ü.Ağacı Sev", "Ürün  Ağacı Tipi", "Malzeme", "Açıklama", "Alternatif Numarası", "Miktar", "Miktar Br.", "Seçenek Açıklaması", "Statu"]

    def fagac(m, alt_bozuk=False, blok_bozuk=False):
        a, y, t = f"03.ZZ{m}", f"02.ZZ{m}", f"16.ZZ{m}"
        return [[a, "0 - 10.000.000", a, "Mamul", "00", 1, "AD", None, 1], ["0", "10-2", y, "Yari", "00", 1, "AD", None, 1],
                ["0*", "20-2", f"ZZETK-{m}", "Etiket", "00", "yok" if alt_bozuk else 1.02, "AD", None, 1],
                [y, "0 - 10.000.000", y, "Yari", "00", "yok" if blok_bozuk else 1, "AD", None, 1], ["1", "10-2", t, "Tursu", "00", 0.20834, "KG", None, 1],
                ["1*", "20-2", f"ZZAMB-{m}", "Kavanoz", "00", 1, "AD", None, 1],
                [t, "0 - 10.000.000", t, "Tursu", "00", 0.20834, "KG", None, 1], ["2*", "10-2", f"ZZHM-{m}", "Ham", "00", 0.2078, "KG", None, 1]]
    ra_dene("D BOMT05 olumlu kontrol", kitap("FINALLIST", [FB] + fagac(8)), ["03.ZZ8"])
    ra_dene("D BOMT05 alt satir bozuk", kitap("FINALLIST", [FB] + fagac(7, alt_bozuk=True)), ["03.ZZ7"])
    ra_dene("E BOMT05 yari mamul BLOK BASLIGI miktari bozuk", kitap("FINALLIST", [FB] + fagac(7, blok_bozuk=True)), ["03.ZZ7"])


def bolum_ek():
    # Host hilesi: ham bağlantı ile (istemci kitaplığının Host'u düzeltmediğinden emin olmak için)
    import http.client
    from starlette.requests import Request
    for h in (b"h/x/onizle?", b"h:80/x/onizle?", b"h"):
        q = Request({"type": "http", "method": "POST", "path": "/api/v1/aktarim/satin-alma/uygula", "headers": [(b"host", h)], "scheme": "http",
                     "server": ("127.0.0.1", 8051), "query_string": b"", "root_path": ""})
        print(f"starlette: Host={h!r} -> request.url.path={q.url.path!r}")
    istek = httpx.Request("POST", B + "/aktarim/satin-alma/uygula", files={"dosya": ("d" + UZ, SALMA)}, data=SALMA_YAZ)
    govde = istek.read()
    for host in ("127.0.0.1:8051/x/onizle?", "127.0.0.1:8051"):
        p0 = parmak()
        k = http.client.HTTPConnection("127.0.0.1", 8051, timeout=60)
        k.putrequest("POST", "/api/v1/aktarim/satin-alma/uygula", skip_host=True)
        k.putheader("Host", host)
        k.putheader("Content-Type", istek.headers["content-type"])
        k.putheader("Content-Length", str(len(govde)))
        k.endheaders()
        k.send(govde)
        y = k.getresponse()
        metin = y.read().decode("utf-8", "replace")
        print(f"\n== HAM Host={host!r}: {y.status} {metin[:230]}\n  DB farki: {fark(p0, parmak()) or 'YOK'}")
        if y.status == 200:
            geri_al("/aktarim/satin-alma/son-yuklemeyi-geri-al", {"senaryo": 1})
    # Kural 2'nin kapsamı dışındaki yazan uçlar: okunamayan satırla onaysız yazıyor mu (bilgi)
    sb = ["Malzeme", "Açıklama", "Malzeme Tipi", "Stok Birimi", "Para Birimi", "Bütçe Birim Fiyatları"]
    d = kitap("S.ALMA BF", [sb, ["ZZ.10.001", "Deneme A", "0001-Hammadde", "KG", "TL", 18.5], ["ZZ.11.001", "Deneme B", "0017-Yardımcı Malzeme", "KG", "TL", "abc"]])
    _, r = dene("KAPSAM DISI satin-alma: fiyati okunamayan satir, onaysiz", lambda: post("/aktarim/satin-alma/onizle", d, S),
                lambda: post("/aktarim/satin-alma/uygula", d, {**S, "gecerlilik_basi": "2026-12-01", "neden": "denetim"}))
    if r.status_code == 200:
        print("  yaz govde:", r.text[:300])
        geri_al("/aktarim/satin-alma/son-yuklemeyi-geri-al", {"senaryo": 1})
    _, r = dene("KAPSAM DISI import/fiyat-listesi: fiyati okunamayan satir, onaysiz", lambda: post("/import/fiyat-listesi", d, S),
                lambda: post("/import/fiyat-listesi/uygula", d, {**S, "gecerlilik_basi": "2026-12-01", "neden": "denetim"}))
    if r.status_code == 200:
        print("  yaz govde:", r.text[:300])
        geri_al("/import/fiyat-listesi/son-yuklemeyi-geri-al", {"senaryo": 1})
    ua = kitap("Sayfa1", [["Ürün Kodu", "Ürün Adı", "Hedef Vardiyalık Üretim"], ["ZZ-1", "A", 1000], ["ZZ-2", "B", "abc"]])
    _, r = dene("KAPSAM DISI uretim-adetleri: hedefi okunamayan satir, onaysiz", lambda: post("/aktarim/uretim-adetleri/onizle", ua, S),
                lambda: post("/aktarim/uretim-adetleri/uygula", ua, {**S, "neden": "denetim"}))
    if r.status_code == 200:
        print("  yaz govde:", r.text[:300])
        geri_al("/aktarim/uretim-adetleri/son-yuklemeyi-geri-al", {"senaryo": 1})


if __name__ == "__main__":
    for ad in sys.argv[1:]:
        print(f"\n################ {ad}")
        globals()["bolum_" + ad]()
