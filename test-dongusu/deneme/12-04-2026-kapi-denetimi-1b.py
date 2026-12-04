"""Kontrolcü denetimi (geçici betik), Plan 1b: konumdan okuma = tahmin, üretim adetleri / SMM dönem kitabı sorunlu onayı, eksik reçete.
Gerçek veritabanına ve sunucuya DOKUNMAZ: FastAPI TestClient + geçici dosya veritabanı (argüman olarak verilen klasörde).
Dosyalar bellekte üretilen uydurma kitaplardır. Kullanım: python <betik> <gecici_klasor> [bolum ...]"""
import hashlib
import io
import os
import pathlib
import sqlite3
import sys
import traceback

import tempfile  # noqa: E402

GECICI = pathlib.Path(tempfile.mkdtemp(prefix="kapi1b-")).resolve()   # proje dışı geçici klasör (sistem TEMP)
sys.argv.insert(1, str(GECICI))
DB = GECICI / "kapi-1b.db"
for uz in ("", "-wal", "-shm"):
    p = pathlib.Path(str(DB) + uz)
    if p.exists():
        p.unlink()
os.environ["VERITABANI_URL"] = "sqlite:///" + DB.as_posix()   # emniyet: varsayılan motor da gerçek veriye gitmesin
os.environ["GIRIS_ZORUNLU"] = "0"
KOK = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
assert "veri" not in DB.parts and KOK not in DB.parents, DB

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402

from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi  # noqa: E402
from backend.tohum import parametreleri_tohumla  # noqa: E402
from backend.uygulama import uygulama_olustur  # noqa: E402
from tests.backend.test_smm_asama import _excel  # noqa: E402

UZ = ".xl" + "sx"
A = "/api/v1"
H = {"X-Kullanici": "esma"}
motor = motor_olustur("sqlite:///" + DB.as_posix())
Base.metadata.create_all(motor)
Oturum = oturum_fabrikasi(motor)
with Oturum() as _s:
    parametreleri_tohumla(_s)
    _s.commit()


def _oturum():   # gerçek oturum_ver ile aynı yaşam döngüsü: istek başına oturum, başarıda commit, hatada rollback
    s = Oturum()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


c = TestClient(uygulama_olustur(oturum_bagimliligi=_oturum))
SONUC: list[tuple[str, str, str]] = []   # (bölüm, senaryo, GEÇTİ / KALDI / BİLGİ)


def parmak():
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    out = {}
    for (t,) in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
        h, n = hashlib.md5(), 0
        for r in con.execute(f'select * from "{t}"'):
            h.update(repr(r).encode())
            n += 1
        out[t] = (n, h.hexdigest())
    con.close()
    return out


def fark(a, b):
    return {t: (a.get(t, (0,))[0], b.get(t, (0,))[0]) for t in sorted(set(a) | set(b)) if a.get(t) != b.get(t)}


def sorgu(sql, *p):
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    try:
        return con.execute(sql, p).fetchall()
    finally:
        con.close()


def kitap(sayfa, satirlar, ust_bos=0):
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for _ in range(ust_bos):
        ws.append([])
    for r in satirlar:
        ws.append(r)
    return bayt(wb)


def bayt(wb):
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def post(yol, icerik=None, data=None, params=None, js=None, ad="deneme", headers=H):
    files = {"dosya": (ad + UZ, icerik)} if icerik is not None else None
    return c.post(A + yol, files=files, data=data, params=params, json=js, headers=headers)


def kisa(r):
    try:
        j = r.json()
    except Exception:
        return f"{r.status_code} (json değil, {len(r.content)} bayt)"
    if r.status_code >= 400:
        return f"{r.status_code} kod={j.get('kod')} alanlar={str(j.get('alanlar'))[:140]} mesaj={str(j.get('mesaj'))[:300]}"
    oz = j
    if isinstance(j, dict):
        oz = j.get("yukleme") or j.get("ozet") or j
    if not isinstance(oz, dict):
        return f"{r.status_code} {str(j)[:200]}"
    s = oz.get("sorunlu")
    return (f"{r.status_code} tahminli={oz.get('tahminli')} okunan={oz.get('okunan')} sorunlu={len(s) if isinstance(s, list) else s} "
            f"uyarilar={[u[:170] for u in (oz.get('uyarilar') or [])][:6]}")


def kayit(bolum, ad, kosul, ayrinti=""):
    d = "GEÇTİ" if kosul else "KALDI"
    SONUC.append((bolum, ad, d))
    print(f"  [{d}] {ad} {ayrinti}")
    return kosul


def bilgi(bolum, ad, ayrinti=""):
    SONUC.append((bolum, ad, "BİLGİ"))
    print(f"  [BİLGİ] {ad} {ayrinti}")


def kod(r):
    try:
        return r.json().get("kod")
    except Exception:
        return None


def tahminli(r):
    j = r.json()
    oz = j.get("ozet") if isinstance(j.get("ozet"), dict) else j
    return oz.get("tahminli")


def uyarilar(r):
    j = r.json()
    oz = j.get("ozet") if isinstance(j.get("ozet"), dict) else j
    return oz.get("uyarilar") or []


def senaryo(ad):
    r = c.post(f"{A}/senaryolar", json={"sezon_ad": "2026-2027", "tur": "fiyat_calismasi", "ad": ad}, headers=H)
    assert r.status_code == 201, r.text
    return r.json()["id"]


_DONEM = {}


def donem():
    """09-2026 dönem kitabı yüklenir, 10-2026 dönemi açılır (testlerdeki _ekim)."""
    if "id" not in _DONEM:
        r = post("/smm/donemler/yukle", _excel(), ad="09-2026 SMM")
        assert r.status_code == 200, r.text
        r = c.post(f"{A}/smm/donemler", json={"yil": 2026, "ay": 10}, headers=H)
        assert r.status_code == 201, r.text
        _DONEM["id"] = r.json()["id"]
    return _DONEM["id"]


def esleme(okuyucu, harita, basliklar):
    return post("/toplu-yukleme/eslemeler", js={"okuyucu": okuyucu, "harita": harita, "basliklar": [b for b in basliklar if b]})


def satir(n, **h):
    r = [None] * n
    for k, v in h.items():
        r[int(k[1:])] = v
    return r


# ======================================================================================= A: SMM konumdan okuma
def _smm_dosyalari():
    """kaynak -> (adla tanınan başlık, konumdan okunan başlık, veri satırları, eşlenecek alan, tanınmayan başlık metni)"""
    al_ad = satir(20, c1="Malzeme Kodu", c2="Açıklama", c5="Birim", c6="Giriş Miktarı", c10="Tutar", c11="Çıkış Miktarı", c19="Hareket Türü")
    al_ko = satir(20, c1="Malzeme Kodu", c2="Açıklama", c5="Birim", c6="Depo Giren", c10="Tutar", c11="Çıkış Miktarı", c19="Hareket Türü")
    al_v = [satir(20, c1="HM-1", c2="Biber", c5="KG", c6=50, c10=700, c19="Alış"), satir(20, c1="AMB-1", c2="Kavanoz", c5="AD", c6=100, c10=600, c19="Alış")]
    ia_ad = ["Malzeme Kodu", "Açıklama", None, None, "Birim", None, None, "İade Miktarı", "İade Tutarı"]
    ia_ko = ["Malzeme Kodu", "Açıklama", None, None, "Birim", None, None, "Geri Giden", "İade Tutarı"]
    ia_v = [["HM-1", "Biber", None, None, "KG", None, None, 4, 56], ["AMB-1", "Kavanoz", None, None, "AD", None, None, 2, 12]]
    ur_ad = satir(15, c0="Malzeme Kodu", c1="Açıklama", c14="Üretim Miktarı")
    ur_ko = satir(15, c0="Malzeme Kodu", c1="Açıklama", c14="TOPLAM")
    ur_v = [satir(15, c0="01-1", c1="Biber salamura", c14=200), satir(15, c0="02-1", c1="Biber 370", c14=90)]
    sy_ad, sy_ko = ["Stok Kodu", "Stok Adı", "Sayım Miktarı"], ["Stok Kodu", "Stok Adı", "Depo A"]
    sy_v = [["HM-1", "Biber", 30], ["AMB-1", "Kavanoz", 20]]
    sh_ad = satir(10, c0="Stok Kodu", c1="Stok Adı", c9="Toplam Miktar")
    sh_ko = satir(10, c0="Stok Kodu", c1="Stok Adı", c9="Depo No")
    sh_v = [satir(10, c0="01-1", c1="Biber salamura", c9=1), satir(10, c0="03-1", c1="Biber 370 etiketli", c9=2)]
    mz_ad = ["Hesap Kodu", "Hesap Adı", "Borç", "Alacak", None, None, "Bakiye"]
    mz_ko = ["Hesap Kodu", "Hesap Adı", "Borç", "Alacak", None, None, "Telefon"]
    gm_v = [["720", "İşçilik", 0, 0, None, None, 2000], ["730", "GÜG", 0, 0, None, None, 3000]]
    sm_v = [["150.01.001", "Hammadde", 0, 0, None, None, 400], ["151.04.002", "Yarı mamul", 0, 0, None, None, 150]]
    return {"alim": (al_ad, al_ko, al_v, "giris", "Depo Giren"), "iade": (ia_ad, ia_ko, ia_v, "miktar", "Geri Giden"),
            "uretim": (ur_ad, ur_ko, ur_v, "miktar", "TOPLAM"), "sayim": (sy_ad, sy_ko, sy_v, "miktar", "Depo A"),
            "sahit": (sh_ad, sh_ko, sh_v, "miktar", "Depo No"), "gider_mizan": (mz_ad, mz_ko, gm_v, "bakiye", "Telefon"),
            "stok_mizan": (mz_ad, mz_ko, sm_v, "bakiye", "Telefon")}


YAZ = {"onay": "true", "sorunlu_onay": "true"}


def bolum_a():
    did = donem()
    mizan_esleme_var = False
    for kaynak, (b_ad, b_ko, veri, alan, baslik) in _smm_dosyalari().items():
        print(f"\n== A · {kaynak}")
        yol = f"/smm/donemler/{did}/veri/{kaynak}"
        adli = kitap("Rapor", [b_ad] + veri, ust_bos=1)
        konum = kitap("Rapor", [b_ko] + veri, ust_bos=1)
        # olumlu kontrol: adla tanınan dosya onay istemez (yalnız satır kaybı onayı verilir; sorunlu_onay verilmez)
        r = post(yol + "/onizle", adli)
        kayit("A", f"{kaynak}: adla tanınan dosya önizleme tahminli=false", r.status_code == 200 and tahminli(r) is False, kisa(r))
        r = post(yol, adli, {"onay": "true"})
        kayit("A", f"{kaynak}: adla tanınan dosya yazılır (200)", r.status_code == 200, kisa(r))
        if kaynak == "stok_mizan" and mizan_esleme_var:
            # iki mizan aynı okuyucuyu (smm:mizan) paylaşır: gider mizanı için kaydedilen eşleme stok mizanında da geçerli olur
            r1 = post(yol + "/onizle", konum)
            bilgi("A", "stok_mizan: gider mizanında kaydedilen eşleme burada da geçerli (ortak okuyucu smm:mizan)", kisa(r1))
            continue
        r1 = post(yol + "/onizle", konum)
        kayit("A", f"{kaynak}: konumdan okunan dosya önizleme 200 + tahminli=true + uyarı",
              r1.status_code == 200 and tahminli(r1) is True and any("SMM Excel düzenine göre" in u and baslik in u for u in uyarilar(r1)), kisa(r1))
        p0 = parmak()
        r2 = post(yol, konum, YAZ)
        f = fark(p0, parmak())
        kayit("A", f"{kaynak}: yazan istek 422 tahmin_onayi, DB değişmedi", r2.status_code == 422 and kod(r2) == "tahmin_onayi" and not f,
              f"{kisa(r2)} DB farkı={f or 'YOK'}")
        # araya temiz istek: sızıntı var mı
        r = post(yol + "/onizle", adli)
        kayit("A", f"{kaynak}: reddedilen yazmadan sonra temiz önizleme tahminli=false", r.status_code == 200 and tahminli(r) is False, kisa(r))
        okuyucu = f"smm:{kaynak}"
        k = esleme(okuyucu, {alan: baslik}, b_ko)
        if k.status_code != 201 and kaynak.endswith("_mizan"):
            bilgi("A", f"{kaynak}: okuyucu '{okuyucu}' ile eşleme kaydı {k.status_code} kod={kod(k)}; 'smm:mizan' denenecek", k.text[:200])
            k = esleme("smm:mizan", {alan: baslik}, b_ko)
            mizan_esleme_var = k.status_code == 201
        kayit("A", f"{kaynak}: eşleme kaydı 201", k.status_code == 201, k.text[:240])
        r = post(yol + "/onizle", konum)
        kayit("A", f"{kaynak}: eşlemeden sonra önizleme tahminli=false", r.status_code == 200 and tahminli(r) is False, kisa(r))
        p0 = parmak()
        r = post(yol, konum, {"onay": "true"})
        f = fark(p0, parmak())
        kayit("A", f"{kaynak}: eşlemeden sonra yazılır (200) ve DB değişir", r.status_code == 200 and bool(f), f"{kisa(r)} DB farkı={f or 'YOK'}")

    # isteğe bağlı sütun da bildirilir: alım — giris (zorunlu) + cikis (isteğe bağlı) + ad + birim başlıkları tanınmıyor
    print("\n== A · isteğe bağlı sütunlar (alım: ad, birim, çıkış; taze başlıklarla, eşleme yok)")
    b = satir(20, c1="Malzeme Kodu", c2="Tanımlama", c5="Ölç.", c6="Ambar Giren", c10="Tutar", c11="Ambar Çıkan", c19="Hareket Türü")
    v = [satir(20, c1="HM-1", c2="Biber", c5="KG", c6=50, c10=700, c11=3, c19="Alış")]
    d = kitap("Rapor", [b] + v, ust_bos=1)
    r = post(f"/smm/donemler/{did}/veri/alim/onizle", d)
    u = [x for x in (uyarilar(r) if r.status_code == 200 else []) if "SMM Excel düzenine göre" in x]
    kayit("A", "alım: 4 konum okuması (ad, birim, giriş, çıkış) ayrı ayrı bildirildi", r.status_code == 200 and tahminli(r) is True and len(u) == 4,
          f"{len(u)} uyarı: {[x[:60] for x in u]}")
    p0 = parmak()
    r = post(f"/smm/donemler/{did}/veri/alim", d, YAZ)
    kayit("A", "alım (isteğe bağlılar konumdan): yazan istek 422, DB değişmedi", r.status_code == 422 and kod(r) == "tahmin_onayi" and not fark(p0, parmak()), kisa(r))

    # YALNIZ isteğe bağlı sütun tanınmıyor (zorunlular adla tanınıyor): 1. adım geçer, konum okuması hiç yapılmaz mı?
    print("\n== A · yalnız isteğe bağlı sütunun başlığı tanınmıyor (zorunlular adla)")
    b = satir(20, c1="Malzeme Kodu", c2="Açıklama", c5="Birim", c6="Giriş Miktarı", c10="Tutar", c11="Ambar Çıkan X", c19="Hareket Türü")
    v = [satir(20, c1="HM-1", c2="Biber", c5="KG", c6=50, c10=700, c11=7, c19="Alış")]
    d = kitap("Rapor", [b] + v, ust_bos=1)
    r = post(f"/smm/donemler/{did}/veri/alim/onizle", d)
    bilgi("A", "alım: zorunlular adla, 'çıkış' başlığı tanınmıyor (veri dolu) → önizleme", kisa(r))
    p0 = parmak()
    r = post(f"/smm/donemler/{did}/veri/alim", d, {"onay": "true"})
    f = fark(p0, parmak())
    satis = sorgu("select kod, satis_miktar, alim_miktar from smm_kalem where donem_id=? and kod='HM-1'", did)
    bilgi("A", "alım: aynı dosya yazıldı mı / çıkış sütunu okundu mu", f"{kisa(r)} HM-1 (kod, satis_miktar, alim_miktar)={satis}")

    # başlıksız ama dolu zorunlu sütun (SMM): konumdan okunuyor mu
    print("\n== A · zorunlu sütunun başlığı BOŞ, verisi dolu (sayım C)")
    d = kitap("Rapor", [["Stok Kodu", "Stok Adı", None], ["HM-1", "Biber", 30], ["AMB-1", "Kavanoz", 20]], ust_bos=1)
    r = post(f"/smm/donemler/{did}/veri/sayim/onizle", d)
    p0 = parmak()
    r2 = post(f"/smm/donemler/{did}/veri/sayim", d, YAZ)
    kayit("A", "sayım: başlıksız C sütunu yazan istekte yazılmadı", r2.status_code == 422 and not fark(p0, parmak()), f"önizle: {kisa(r)} | yaz: {kisa(r2)}")

    # çok sayfalı kitap içinden (SMM Excel'i) kaynağın okunması: konum yolu
    print("\n== A · çok sayfalı kitapta 'DSS' sayfası, miktar başlığı tanınmıyor")
    wb = Workbook()
    ws = wb.active
    ws.title = "DSS"
    for r_ in ([], ["Stok Kodu", "Stok Adı", "Raf"], ["HM-1", "Biber", 30]):
        ws.append(r_)
    wb.create_sheet("Notlar").append(["bilgi"])
    d = bayt(wb)
    r = post(f"/smm/donemler/{did}/veri/sayim/onizle", d)
    p0 = parmak()
    r2 = post(f"/smm/donemler/{did}/veri/sayim", d, YAZ)
    kayit("A", "sayım (çok sayfalı): önizleme tahminli, yazma 422, DB değişmedi",
          r.status_code == 200 and tahminli(r) is True and r2.status_code == 422 and kod(r2) == "tahmin_onayi" and not fark(p0, parmak()), f"{kisa(r)} | {kisa(r2)}")

    # Kayıtlı eşleme YALNIZ zorunlu sütunu kapsıyorsa isteğe bağlı sütun (konumda, başlığı tanınmıyor) ne oluyor
    print("\n== A · kayıtlı eşleme yalnız 'giriş'i kapsıyor; 'çıkış' (isteğe bağlı) başlığı tanınmıyor, verisi dolu")
    b = satir(20, c1="Malzeme Kodu", c2="Açıklama", c5="Birim", c6="Depo Giren", c10="Tutar", c11="Depo Çıkan", c19="Hareket Türü")
    v = [satir(20, c1="HM-1", c2="Biber", c5="KG", c6=50, c10=700, c11=9, c19="Alış")]
    d = kitap("Rapor", [b] + v, ust_bos=1)
    r = post(f"/smm/donemler/{did}/veri/alim/onizle", d)
    r2 = post(f"/smm/donemler/{did}/veri/alim", d, {"onay": "true"})
    satis = sorgu("select kod, satis_miktar, alim_miktar from smm_kalem where donem_id=? and kod='HM-1'", did)
    bilgi("A", "alım: eşleme 'Depo Giren' için kayıtlı; 'Depo Çıkan' sütunu (9) okunmadan yazıldı mı",
          f"önizle: {kisa(r)} | yaz: {r2.status_code} kod={kod(r2)} | HM-1 (kod, satis, alim)={satis}")


# ======================================================================================= B: üretim adetleri klasik düzen
UB_SABLON = ["Ürün Kodu", "Ürün Adı", "Net Süredeki Vardiyalık Kapasite", "Net Süre", "Toplam Süredeki Kapasite", "Toplam Süre",
             "Hedef Vardiyalık Üretim", "Ortalama İşçi Sayısı"]
UB_KLASIK = ["ÜRÜN KODU", "ÜRÜN ADI", "NK", "NS", "TK", "TS", "HEDEF VARDİYALIK ÜRETİM", "KİŞİ"]
U_VERI = [["T-1", "Ürün 1", 100, 7, 120, 8, 90, 10], ["T-2", "Ürün 2", 200, 7, 220, 8, 190, 12]]
SU = "Üretim Adetleri"


def kapasite(sid):
    return sorgu("select urun_kodu, net_kapasite, net_sure, toplam_kapasite, toplam_sure, hedef_uretim, ortalama_isci from uretim_kapasitesi "
                 "where senaryo_id=? order by urun_kodu", sid)


def u_onizle(sid, d):
    return post("/aktarim/uretim-adetleri/onizle", d, {"senaryo": str(sid)})


def u_uygula(sid, d, **ek):
    return post("/aktarim/uretim-adetleri/uygula", d, {"senaryo": str(sid), "neden": "denetim", **ek})


def bolum_b():
    sid = senaryo("B")
    print("\n== B · şablon başlıkları (adla tanınan)")
    d = kitap(SU, [UB_SABLON] + U_VERI)
    r = u_onizle(sid, d)
    kayit("B", "adla tanınan: önizleme tahminli=false, uyarı yok", r.status_code == 200 and tahminli(r) is False and not uyarilar(r), kisa(r))
    r = u_uygula(sid, d)
    kayit("B", "adla tanınan: onaysız yazılır (200)", r.status_code == 200, r.text[:200])
    print("  kapasite:", kapasite(sid))

    sid = senaryo("B2")
    print("\n== B · klasik düzen: C-F ve H başlıkları tanınmıyor")
    d = kitap(SU, [UB_KLASIK] + U_VERI)
    r = u_onizle(sid, d)
    u = [x for x in (uyarilar(r) if r.status_code == 200 else []) if "klasik düzene göre" in x]
    kayit("B", "klasik: önizleme tahminli=true + 5 uyarı (C,D,E,F,H)", r.status_code == 200 and tahminli(r) is True and len(u) == 5, f"{len(u)} uyarı; {kisa(r)}")
    p0 = parmak()
    r = u_uygula(sid, d, onay="true", sorunlu_onay="true")
    f = fark(p0, parmak())
    kayit("B", "klasik: uygula 422 tahmin_onayi, hiçbir kapasite yazılmadı", r.status_code == 422 and kod(r) == "tahmin_onayi" and not f and not kapasite(sid),
          f"{kisa(r)} DB farkı={f or 'YOK'}")
    r = u_onizle(sid, kitap(SU, [UB_SABLON] + U_VERI))
    kayit("B", "sızıntı: reddedilen yazmadan sonra temiz önizleme tahminli=false", r.status_code == 200 and tahminli(r) is False, kisa(r))
    r = u_onizle(sid, d)
    kayit("B", "sızıntı: temiz önizlemeden sonra klasik önizleme yine tahminli=true", r.status_code == 200 and tahminli(r) is True, kisa(r))

    print("\n== B · başlığı boş ama verisi dolu sütun / başlığı ve verisi boş sütun")
    d1 = kitap(SU, [["Ürün Kodu", "Ürün Adı", None, None, None, None, "Hedef Vardiyalık Üretim"], ["T-9", "Ürün 9", 77, None, None, None, 50]])
    r = u_onizle(sid, d1)
    p0 = parmak()
    r2 = u_uygula(sid, d1)
    kayit("B", "başlıksız dolu C: önizleme tahminli, uygula 422, DB değişmedi",
          r.status_code == 200 and tahminli(r) is True and r2.status_code == 422 and kod(r2) == "tahmin_onayi" and not fark(p0, parmak()), f"{kisa(r)} | {kisa(r2)}")
    d2 = kitap(SU, [["Ürün Kodu", "Ürün Adı", None, None, None, None, "Hedef Vardiyalık Üretim"], ["T-9", "Ürün 9", None, None, None, None, 50]])
    r = u_onizle(sid, d2)
    r2 = u_uygula(sid, d2)
    kayit("B", "başlığı ve verisi boş sütunlar: tahmin değil, yazılır", r.status_code == 200 and tahminli(r) is False and r2.status_code == 200, f"{kisa(r)} | {r2.status_code}")
    # H (8. sütun) başlıksız dolu
    d3 = kitap(SU, [UB_SABLON[:7] + [None]] + [["T-8", "Ürün 8", 1, 2, 3, 4, 5, 6]])
    r2 = u_uygula(sid, d3)
    kayit("B", "başlıksız dolu H: uygula 422 tahmin_onayi", r2.status_code == 422 and kod(r2) == "tahmin_onayi", kisa(r2))
    # başlıksız sütunda yalnız birim satırı ('(adet)') var, veri yok: şablon benzeri
    d4 = kitap(SU, [["Ürün Kodu", "Ürün Adı", None, None, None, None, "Hedef Vardiyalık Üretim"], [None, None, "(adet)", "(saat)", None, None, "(adet)"],
                    ["T-7", "Ürün 7", None, None, None, None, 50]])
    r = u_onizle(sid, d4)
    bilgi("B", "başlıksız sütunda yalnız birim satırı '(adet)' var, veri yok → tahmin sayılıyor mu", kisa(r))
    # B (ürün adı) başlığı tanınmıyor
    d5 = kitap(SU, [["Ürün Kodu", "Tanımlama"] + UB_SABLON[2:]] + U_VERI)
    r = u_onizle(sid, d5)
    r2 = u_uygula(sid, d5)
    kayit("B", "B sütunu (ürün adı) başlığı tanınmıyor: tahminli + 422", r.status_code == 200 and tahminli(r) is True and r2.status_code == 422, f"{kisa(r)} | {kisa(r2)}")

    print("\n== B · kayıtlı eşlemeden sonra")
    k = esleme("uretim_adetleri", {"net_kapasite": "NK", "net_sure": "NS", "toplam_kapasite": "TK", "toplam_sure": "TS", "ortalama_isci": "KİŞİ"}, UB_KLASIK)
    kayit("B", "eşleme kaydı 201", k.status_code == 201, k.text[:200])
    d = kitap(SU, [UB_KLASIK] + U_VERI)
    r = u_onizle(sid, d)
    kayit("B", "eşlemeden sonra önizleme tahminli=false", r.status_code == 200 and tahminli(r) is False, kisa(r))
    r = u_uygula(sid, d)
    k_ = kapasite(sid)
    kayit("B", "eşlemeden sonra yazılır, değerler doğru sütunlardan",
          r.status_code == 200 and any(x[0] == "T-1" and [float(v) for v in x[1:]] == [100, 7, 120, 8, 90, 10] for x in k_), f"{r.status_code} {k_}")

    # KISMİ eşleme: kullanıcı yalnız bir sütunu eşlerse diğer tanınmayan sütunlar ne oluyor (sessiz 0 mı)
    print("\n== B · KISMİ eşleme: yalnız 'KAP1' eşlendi; 'SUR1', 'KAP2', 'SUR2', 'ADAM' tanınmıyor")
    sid2 = senaryo("B3")
    bas = ["ÜRÜN KODU", "ÜRÜN ADI", "KAP1", "SUR1", "KAP2", "SUR2", "HEDEF VARDİYALIK ÜRETİM", "ADAM"]
    d = kitap(SU, [bas] + U_VERI)
    r0 = u_uygula(sid2, d)
    k = esleme("uretim_adetleri", {"net_kapasite": "KAP1"}, bas)
    r = u_onizle(sid2, d)
    r2 = u_uygula(sid2, d)
    k_ = kapasite(sid2)
    sessiz = r2.status_code == 200 and any(x[0] == "T-1" and float(x[2] or 0) == 0 for x in k_)
    kayit("B", "kısmi eşleme: eşlenmeyen dolu sütunlar (SUR1/KAP2/SUR2/ADAM) sessizce 0 yazılMAMALI",
          not sessiz, f"eşlemesiz uygula: {r0.status_code} {kod(r0)} | eşleme: {k.status_code} | önizle: {kisa(r)} | uygula: {r2.status_code} {kod(r2)} | kapasite={k_}")

    # kod A'da değil (bir sütun kaymış): klasik düzen uygulanmaz; tanınmayan başlıklı dolu sütunlar ne oluyor
    print("\n== B · düzen bir sütun kaymış (kod B, hedef H): tanınmayan başlıklı dolu sütunlar")
    sid3 = senaryo("B4")
    bas = ["Sıra", "ÜRÜN KODU", "ÜRÜN ADI", "Q1", "Q2", "Q3", "Q4", "HEDEF VARDİYALIK ÜRETİM", "Q5"]
    d = kitap(SU, [bas] + [[i + 1] + r_ for i, r_ in enumerate(U_VERI)])
    r = u_onizle(sid3, d)
    r2 = u_uygula(sid3, d)
    bilgi("B", "kaymış düzen: tanınmayan dolu sütunlar yok sayılıp 0 mı yazılıyor", f"önizle: {kisa(r)} | uygula: {r2.status_code} {kod(r2)} | kapasite={kapasite(sid3)}")

    # akıllı tahmin + klasik: hedef başlığı kısaltılmış
    print("\n== B · hedef başlığı kısaltılmış (akıllı tahmin) + C-F tanınmıyor")
    sid4 = senaryo("B5")
    bas = ["Ürn. Kodu", "Ürün Adı", "NK", "NS", "TK", "TS", "Hedef Vard. Üretim", "İşçi"]
    d = kitap(SU, [bas] + U_VERI + [["T-3", "Ürün 3", 300, 7, 320, 8, 290, 14]])
    r = u_onizle(sid4, d)
    p0 = parmak()
    r2 = u_uygula(sid4, d)
    kayit("B", "akıllı tahminli dosya: uygula 422, DB değişmedi", r2.status_code == 422 and not fark(p0, parmak()), f"{kisa(r)} | {kisa(r2)}")


# ======================================================================================= C1: üretim adetleri sorunlu satır
def bolum_c1():
    sid = senaryo("C1")
    diger = senaryo("C1-diger")
    d = kitap(SU, [UB_SABLON, ["T-1", "Ürün 1", 100, 7, 120, 8, 90, 10], ["T-2", "Ürün 2", 200, 7, 220, 8, "abc", 12], ["T-3", "Ürün 3", "#DIV/0!", 7, 220, 8, 5, 12]])
    print("\n== C1 · üretim adetleri: 2 okunamayan satır")
    r = u_onizle(sid, d)
    print("  önizle:", kisa(r))
    for ad, ek, prm in (("sorunlu_onay yok", {}, None), ("sorunlu_onay=false", {"sorunlu_onay": "false"}, None), ("sorunlu_onay=''", {"sorunlu_onay": ""}, None),
                        ("onay=true (satır kaybı onayı) ama sorunlu_onay yok", {"onay": "true"}, None),
                        ("sorunlu_onay yalnız sorgu dizgisinde", {}, {"sorunlu_onay": "true"})):
        p0 = parmak()
        r = post("/aktarim/uretim-adetleri/uygula", d, {"senaryo": str(sid), "neden": "denetim", **ek}, params=prm)
        f = fark(p0, parmak())
        kayit("C1", f"{ad}: 409 sorunlu_satir_onayi (sorunlu=2), DB değişmedi",
              r.status_code == 409 and kod(r) == "sorunlu_satir_onayi" and r.json()["alanlar"].get("sorunlu") == 2 and not f and not kapasite(sid),
              f"{kisa(r)} DB farkı={f or 'YOK'}")
    p0 = parmak()
    r = u_uygula(sid, d, sorunlu_onay="true")
    f = fark(p0, parmak())
    kayit("C1", "sorunlu_onay=true: 200, yalnız T-1 yazıldı", r.status_code == 200 and [x[0] for x in kapasite(sid)] == ["T-1"], f"{r.status_code} {r.text[:160]} DB farkı={f}")
    g = sorgu("select tablo, kayit_id, islem, kullanici, yeni from degisiklik_kaydi where tablo='uretim_adetleri'")
    kayit("C1", "günlük kaydı: tablo=uretim_adetleri, kullanıcı=esma, sorunlu=2, sorunlu_onay", len(g) == 1 and g[0][3] == "esma" and '"sorunlu": 2' in g[0][4]
          and '"sorunlu_onay": true' in g[0][4], str(g)[:400])
    r = c.get(f"{A}/gunluk", params={"senaryo": sid}, headers=H)
    kendi = [x for x in (r.json()["kayitlar"] if r.status_code == 200 else []) if "Üretim adetleri" in str(x.get("baslik"))]
    kayit("C1", "/gunluk?senaryo=<bu> 200 ve kayıt görünüyor", r.status_code == 200 and len(kendi) == 1, f"{r.status_code} {str(kendi)[:500]}")
    r = c.get(f"{A}/gunluk", params={"senaryo": diger}, headers=H)
    baska = [x for x in (r.json()["kayitlar"] if r.status_code == 200 else []) if "Üretim adetleri" in str(x.get("baslik"))]
    kayit("C1", "/gunluk?senaryo=<başka> 200 ve kayıt GÖRÜNMÜYOR", r.status_code == 200 and not baska, f"{r.status_code} {str(baska)[:200]}")
    for yol, prm in (("/gunluk", {}), ("/gunluk", {"senaryo": sid, "tur": "hedef"}), ("/gunluk", {"senaryo": sid, "q": "Üretim"}), ("/gunluk", {"senaryo": sid, "kullanici": "esma"}),
                     ("/gunluk", {"senaryo": sid, "urun_kodu": "T-1"}), ("/gunluk/ozet", {"senaryo": sid}), ("/gunluk/ozet", {}),
                     ("/disa-aktar/gunluk" + UZ, {"senaryo": sid}), ("/disa-aktar/gunluk" + UZ, {})):
        r = c.get(A + yol, params=prm, headers=H)
        kayit("C1", f"GET {yol.replace(UZ, '.<excel>')} {prm} bozulmadı (200)", r.status_code == 200, f"{r.status_code} {r.text[:150] if r.status_code != 200 else ''}")
    # onaylı yükleme: sorunlu yoksa günlük kaydı düşmemeli; sorunlu_onay=true gereksiz gönderilirse de
    r = u_uygula(sid, kitap(SU, [UB_SABLON, ["T-5", "Ürün 5", 1, 2, 3, 4, 5, 6]]), sorunlu_onay="true")
    g2 = sorgu("select count(*) from degisiklik_kaydi where tablo='uretim_adetleri'")[0][0]
    kayit("C1", "sorunsuz dosyada sorunlu_onay=true gönderilse de onay kaydı düşmez", r.status_code == 200 and g2 == 1, f"{r.status_code} kayıt sayısı={g2}")
    # bütün satırlar okunamıyor
    sidx = senaryo("C1-hepsi")
    dx = kitap(SU, [UB_SABLON, ["T-1", "Ürün 1", 100, 7, 120, 8, "abc", 10]])
    r = u_uygula(sidx, dx)
    r2 = u_uygula(sidx, dx, sorunlu_onay="true")
    bilgi("C1", "bütün satırlar okunamıyor: onaysız / onaylı", f"{r.status_code} {kod(r)} / {r2.status_code} {r2.text[:160]} kapasite={kapasite(sidx)}")
    # geri al: onaylı yükleme geri alınabiliyor mu
    r = c.post(f"{A}/aktarim/uretim-adetleri/son-yuklemeyi-geri-al", params={"senaryo": sid}, headers=H)
    bilgi("C1", "son yüklemeyi geri al", f"{r.status_code} {r.text[:160]} kapasite={kapasite(sid)}")
    # kilitli senaryo + sorunlu_onay
    sidk = senaryo("C1-kilit")
    r = c.put(f"{A}/senaryolar/{sidk}/kilit", json={"kilitli": True}, headers=H)
    r2 = u_uygula(sidk, d, sorunlu_onay="true")
    bilgi("C1", "kilitli çalışma + sorunlu_onay=true", f"kilit: {r.status_code} | uygula: {r2.status_code} {kod(r2)} kapasite={kapasite(sidk)}")
    # tahmin + sorunlu birlikte: hangisi önce
    dk = kitap(SU, [UB_KLASIK, ["T-1", "Ürün 1", 100, 7, 120, 8, "abc", 10]])
    sidy = senaryo("C1-tahmin")
    r = u_uygula(sidy, dk, sorunlu_onay="true")
    bilgi("C1", "klasik düzen (eşleme B bölümünde kayıtlıysa geçer) + sorunlu satır + sorunlu_onay", f"{r.status_code} {kod(r)} kapasite={kapasite(sidy)}")


# ======================================================================================= C2: SMM dönem kitabı
def _kitap_degistir(icerik, degisiklikler, ekle=()):
    wb = load_workbook(io.BytesIO(icerik))
    for sayfa, satir_, sutun_, deger in degisiklikler:
        wb[sayfa].cell(row=satir_, column=sutun_).value = deger
    for sayfa, r in ekle:
        wb[sayfa].append(r)
    return bayt(wb)


def _kucuk(metin=False):
    wb = Workbook()
    wb.remove(wb.active)
    for ad, satirlar in (("DBS", [["HM-1", "Biber", 100, "yok" if metin else 1000]]), ("HM-YM ALIŞ SATIŞ", [[None, "HM-1", "Biber", 9, 9, "KG", 100, 1400, 0, 0, 1400]]),
                         ("DSS", [["HM-1", "Biber", 40]]), ("TABLO", [])):
        ws = wb.create_sheet(ad)
        ws.append([None] * 9 + [0] if ad == "TABLO" else [])
        ws.append(["başlık"])
        for r in satirlar:
            ws.append(r)
    return bayt(wb)


def donemler():
    return sorgu("select id, yil, ay, kilitli from smm_donem order by yil, ay")


def dy(icerik, ad, **veri):
    return post("/smm/donemler/yukle", icerik, veri or None, ad=ad)


def bolum_c2():
    temiz = _excel()
    metinli = _kitap_degistir(temiz, [("DBS", 3, 4, "yok")])
    AD = "03-2025 SMM"
    print("\n== C2 · yeni dönem, DBS tutar hücresi metin")
    r = post("/smm/donemler/yukle/onizle", metinli, ad=AD)
    j = r.json() if r.status_code == 200 else {}
    kayit("C2", "önizleme: 1 sorunlu hücre + 'ayrıca onay istenecek' uyarısı", r.status_code == 200 and len(j.get("sorunlu", [])) == 1
          and any("onay istenecek" in u for u in j.get("uyarilar", [])), f"{r.status_code} sorunlu={j.get('sorunlu')} uyarilar={j.get('uyarilar')}")
    for ad, veri, prm in (("onaysız", None, None), ("sorunlu_onay=false", {"sorunlu_onay": "false"}, None), ("onay=true + uzerine_yaz=true (sorunlu_onay yok)", {"onay": "true", "uzerine_yaz": "true"}, None),
                          ("sorunlu_onay yalnız sorgu dizgisinde", None, {"sorunlu_onay": "true"})):
        p0 = parmak()
        r = post("/smm/donemler/yukle", metinli, veri, params=prm, ad=AD)
        f = fark(p0, parmak())
        kayit("C2", f"yeni dönem, {ad}: 409 sorunlu_satir_onayi {{sorunlu:1,hucre:true}}, dönem açılmadı",
              r.status_code == 409 and kod(r) == "sorunlu_satir_onayi" and r.json()["alanlar"] == {"sorunlu": 1, "hucre": True} and not f
              and not [x for x in donemler() if (x[1], x[2]) == (2025, 3)], f"{kisa(r)} DB farkı={f or 'YOK'}")
    r = dy(metinli, AD, sorunlu_onay="true")
    did = r.json().get("id") if r.status_code == 200 else None
    g = sorgu("select kullanici, yeni from degisiklik_kaydi where tablo='smm_donem' and islem='toplu_yukle' order by id desc limit 1")
    kayit("C2", "sorunlu_onay=true: 200, günlükte sorunlu=1 + sorunlu_onay + kullanıcı", r.status_code == 200 and g and g[0][0] == "esma" and '"sorunlu_onay": true' in g[0][1]
          and '"sorunlu": 1' in g[0][1], f"{r.status_code} {str(g)[:300]}")
    r = c.get(f"{A}/gunluk", headers=H)
    satir_ = [x for x in (r.json()["kayitlar"] if r.status_code == 200 else []) if "SMM dönemi" in str(x.get("baslik"))]
    kayit("C2", "/gunluk'ta 'Okunamayan satır onayı' görünüyor", r.status_code == 200 and "Okunamayan satır onayı" in str(satir_), str(satir_)[:600])

    print("\n== C2 · dönem yüklü: uzerine_yaz / onay / sorunlu_onay sırası")
    ozet = lambda: sorgu("select count(*), coalesce(sum(cast(dbs_tutar as real)),0) from smm_kalem where donem_id=?", did)  # noqa: E731
    once = ozet()

    def dene(ad, icerik, veri, beklenen_kod, beklenen_durum=409):
        p0 = parmak()
        r_ = post("/smm/donemler/yukle", icerik, veri, ad=AD)
        f_ = fark(p0, parmak())
        tamam = r_.status_code == beklenen_durum and kod(r_) == beklenen_kod and (bool(f_) if beklenen_durum == 200 else not f_)
        kayit("C2", f"{ad}: {beklenen_durum} kod={beklenen_kod}" + ("" if beklenen_durum == 200 else ", DB değişmedi"), tamam, f"{kisa(r_) if r_.status_code >= 400 else r_.status_code} DB farkı={f_ or 'YOK'}")
        return r_
    dene("metinli, hiçbir onay yok (dönem yüklü)", metinli, None, None)
    dene("metinli, yalnız sorunlu_onay (uzerine_yaz yok)", metinli, {"sorunlu_onay": "true"}, None)
    dene("metinli, uzerine_yaz (sorunlu_onay yok)", metinli, {"uzerine_yaz": "true"}, "sorunlu_satir_onayi")
    dene("metinli, uzerine_yaz + onay (sorunlu_onay yok)", metinli, {"uzerine_yaz": "true", "onay": "true"}, "sorunlu_satir_onayi")
    kucuk_m = _kucuk(metin=True)
    dene("küçük+metinli, uzerine_yaz", kucuk_m, {"uzerine_yaz": "true"}, "satir_kaybi_onayi")
    dene("küçük+metinli, uzerine_yaz + sorunlu_onay (onay yok)", kucuk_m, {"uzerine_yaz": "true", "sorunlu_onay": "true"}, "satir_kaybi_onayi")
    dene("küçük+metinli, uzerine_yaz + onay (sorunlu_onay yok)", kucuk_m, {"uzerine_yaz": "true", "onay": "true"}, "sorunlu_satir_onayi")
    kayit("C2", "bütün retlerden sonra dönem kalemleri aynı", ozet() == once, f"{once} → {ozet()}")
    # kilit
    r = c.put(f"{A}/smm/donemler/{did}/kilit", json={"kilitli": True, "zorla": True}, headers=H)
    dene("kilitli dönem, metinli + bütün onaylar", metinli, {"uzerine_yaz": "true", "onay": "true", "sorunlu_onay": "true"}, "donem_kilitli")
    r = c.put(f"{A}/smm/donemler/{did}/kilit", json={"kilitli": False, "zorla": True}, headers=H)
    print("  kilit aç:", r.status_code, r.text[:120])
    dene("küçük+metinli, üç onay birlikte", kucuk_m, {"uzerine_yaz": "true", "onay": "true", "sorunlu_onay": "true"}, None, 200)
    g = sorgu("select yeni from degisiklik_kaydi where tablo='smm_donem' and islem='toplu_yukle' order by id desc limit 1")
    kayit("C2", "üç onaylı yüklemenin günlüğünde sorunlu_onay + onayli_kayip birlikte", bool(g) and '"sorunlu_onay": true' in g[0][0] and "onayli_kayip" in g[0][0], str(g)[:300])
    r = dy(temiz, AD, uzerine_yaz="true")
    kayit("C2", "temiz kitap sorunlu_onay istemez (uzerine_yaz ile 200)", r.status_code == 200, kisa(r) if r.status_code >= 400 else "")

    print("\n== C2 · tarama kapsamı: hangi sayfadaki metin hücre onay istiyor (yeni dönem 04-2025)")
    AD2 = "04-2025 SMM"
    denemeler = {
        "DBS miktar (C3)": [("DBS", 3, 3, "yüz")],
        "HM-YM ALIŞ SATIŞ giriş (G3)": [("HM-YM ALIŞ SATIŞ", 3, 7, "1.234,5")],
        "HM-YM ALIŞ SATIŞ tutar (K3)": [("HM-YM ALIŞ SATIŞ", 3, 11, "x")],
        "ÜRETİM miktar (O3)": [("ÜRETİM", 3, 15, "x")],
        "DSS sayım (C3)": [("DSS", 3, 3, "x")],
        "GİDER MİZAN bakiye 720 (G2)": [("GİDER MİZAN", 2, 7, "bin")],
        "20 KOD reçete miktarı": None, "51 işçilik hücresi (J3)": [("51", 3, 10, "x")],
    }
    wb = load_workbook(io.BytesIO(temiz))
    ws20 = wb["20 KOD"]
    r20 = [[x.value for x in rr] for rr in ws20.iter_rows(min_row=1, max_row=4)]
    print("  '20 KOD' ilk satırlar:", [[(i, v) for i, v in enumerate(rr) if v is not None] for rr in r20])
    mik = next((i for i, v in enumerate(r20[2]) if v == 0.5), None)
    if mik is not None:
        denemeler["20 KOD reçete miktarı"] = [("20 KOD", 3, mik + 1, "yarım")]
    for ad, deg in denemeler.items():
        if deg is None:
            bilgi("C2", f"{ad}: hücre bulunamadı, denenmedi")
            continue
        dosya = _kitap_degistir(temiz, deg)
        o = post("/smm/donemler/yukle/onizle", dosya, ad=AD2)
        ns = len(o.json().get("sorunlu", [])) if o.status_code == 200 else None
        p0 = parmak()
        r = dy(dosya, AD2)
        f = fark(p0, parmak())
        if r.status_code == 200:   # sessizce yazıldı: geri al ki sonraki deneme yeni dönemle başlasın
            yid = r.json()["id"]
            ek = ""
            if "MİZAN" in ad:
                ek = f" smm_donem.gider_mizan={sorgu('select gider_mizan from smm_donem where id=?', yid)}"
            if "KOD" in ad:
                ek = f" reçete satırı (ana, malzeme, miktar)={sorgu('select * from smm_recete_satiri where donem_id=? limit 2', yid)}"[:420]
            g_ = c.post(f"{A}/smm/donemler/{yid}/son-yuklemeyi-geri-al", headers=H)
            kayit("C2", f"metin hücre · {ad}: onaysız yazılMAMALI", False, f"önizleme {o.status_code} sorunlu={ns}; yükleme 200 (onaysız yazıldı){ek}; geri al {g_.status_code}")
        else:
            kayit("C2", f"metin hücre · {ad}: onaysız yazılmadı", r.status_code in (409, 422) and not f, f"önizleme {o.status_code} sorunlu={ns}; {kisa(r)}")


# ======================================================================================= D: eksik reçete (48fdbe7)
TB = ["Alternatif Numarası", "Malzeme Kodu", "Malzeme Açıklaması", "Satır No", "Ürün Ağacı Kalem Tipi", "Tüketim Malzeme Kodu",
      "Tüketim Malzeme Adı", "Tüketim Miktarı", "Tüketim Birimi", "Fire Oranı", "Fireli Miktar"]
FB = ["Ü.Ağacı Sev", "Ürün  Ağacı Tipi", "Malzeme", "Açıklama", "Alternatif Numarası", "Miktar", "Miktar Br.", "Seçenek Açıklaması", "Statu"]


def ts(kod_, no, mal, miktar, fire=0, birim="AD"):
    return ["00", kod_, "Deneme " + kod_, no, 2, mal, "Ad " + str(mal), miktar, birim, fire, 0]


def tb(kod_):
    return [None, kod_, "Deneme " + kod_, 0, 0, None, None, 0, None, 0, 0]


def agac(m, bozuk_ust=False, bozuk_torun=False):
    a, y, t = f"03.ZZ{m}", f"02.ZZ{m}", f"16.ZZ{m}"
    return [tb(a), ts(a, 1, y, 1), ts(a, 2, f"ZZETK-{m}", "yok" if bozuk_ust else 1, 2),
            tb(y), ts(y, 1, t, 0.2, 4.17, "KG"), ts(y, 2, f"ZZAMB-{m}", 1),
            tb(t), ts(t, 1, f"ZZHM-{m}", "yok" if bozuk_torun else 0.95, 5, "KG"), ts(t, 2, f"ZZTUZ-{m}", 0.05, 0, "KG")]


def fagac(m, alt_bozuk=False, blok_bozuk=None, torun_blok_bozuk=None):
    a, y, t = f"03.ZZ{m}", f"02.ZZ{m}", f"16.ZZ{m}"
    return [[a, "0 - 10.000.000", a, "Mamul", "00", 1, "AD", None, 1], ["0", "10-2", y, "Yari", "00", 1, "AD", None, 1],
            ["0*", "20-2", f"ZZETK-{m}", "Etiket", "00", "yok" if alt_bozuk else 1.02, "AD", None, 1],
            [y, "0 - 10.000.000", y, "Yari", "00", 1 if blok_bozuk is None else blok_bozuk, "AD", None, 1], ["1", "10-2", t, "Tursu", "00", 0.20834, "KG", None, 1],
            ["1*", "20-2", f"ZZAMB-{m}", "Kavanoz", "00", 1, "AD", None, 1],
            [t, "0 - 10.000.000", t, "Tursu", "00", 0.20834 if torun_blok_bozuk is None else torun_blok_bozuk, "KG", None, 1],
            ["2*", "10-2", f"ZZHM-{m}", "Ham", "00", 0.2078, "KG", None, 1]]


def ra_dene(sid, ad, icerik, urunler, eksik_beklenir):
    on = post("/aktarim/recete-agaci/onizle", icerik, {"senaryo": str(sid)}, ad="agac")
    if on.status_code != 200:
        kayit("D", f"{ad}: önizleme 200", False, kisa(on))
        return
    j = on.json()
    ur = {u["kod"]: u for u in j["urunler"]}
    print(f"\n== D · {ad}\n  önizle: ürünler={[(u['kod'], u['durum'], u['eksik_satir'], u['secili']) for u in j['urunler']][:6]} eksik_receteli={j['sayilar'].get('eksik_receteli')} "
          f"sorunlu(liste)={len(j['ozet']['sorunlu'])} hatalı={[h['kod'] for h in j['hatali']][:5]}")
    p0 = parmak()
    r = c.post(f"{A}/aktarim/recete-agaci/uygula", files={"dosya": ("agac" + UZ, icerik)}, data={"senaryo": str(sid), "neden": "denetim", "urunler": urunler}, headers=H)
    f = fark(p0, parmak())
    hedef = urunler[-1].strip()
    if eksik_beklenir:
        kayit("D", f"{ad}: önizlemede eksik_satir>0 ve seçili değil; uygula 422 eksik_recete; DB değişmedi",
              hedef in ur and ur[hedef]["eksik_satir"] > 0 and not ur[hedef]["secili"] and r.status_code == 422 and kod(r) == "eksik_recete" and not f,
              f"{kisa(r) if r.status_code >= 400 else str(r.status_code) + ' ' + r.text[:200]} DB farkı={f or 'YOK'}")
    else:
        kayit("D", f"{ad}: tam ağaç yazılır (200)", r.status_code == 200 and bool(f), f"{r.status_code} {r.text[:200] if r.status_code != 200 else ''}")


def bolum_d():
    sid = senaryo("D")
    ra_dene(sid, "TBLRESULT olumlu kontrol (tam ağaç)", kitap("TBLRESULT", [TB] + agac(9)), ["03.ZZ9"], False)
    ra_dene(sid, "BOMT05 olumlu kontrol (tam ağaç)", kitap("FINALLIST", [FB] + fagac(8)), ["03.ZZ8"], False)
    ra_dene(sid, "BOMT05 yarı mamul BLOK BAŞLIĞI miktarı metin", kitap("FINALLIST", [FB] + fagac(7, blok_bozuk="yok")), ["03.ZZ7"], True)
    ra_dene(sid, "BOMT05 yarı mamul BLOK BAŞLIĞI miktarı boş", kitap("FINALLIST", [FB] + fagac(6, blok_bozuk="")), ["03.ZZ6"], True)
    ra_dene(sid, "BOMT05 yarı mamul BLOK BAŞLIĞI miktarı 0", kitap("FINALLIST", [FB] + fagac(5, blok_bozuk=0)), ["03.ZZ5"], True)
    ra_dene(sid, "BOMT05 TORUN (16.) blok başlığı miktarı metin", kitap("FINALLIST", [FB] + fagac(4, torun_blok_bozuk="yok")), ["03.ZZ4"], True)
    ra_dene(sid, "BOMT05 iyi + eksik birlikte seçildi", kitap("FINALLIST", [FB] + fagac(3) + fagac(2, blok_bozuk="yok")), ["03.ZZ3", "03.ZZ2"], True)
    ra_dene(sid, "BOMT05 alt satır miktarı metin", kitap("FINALLIST", [FB] + fagac(1, alt_bozuk=True)), ["03.ZZ1"], True)
    ra_dene(sid, "TBLRESULT üst satır miktarı metin", kitap("TBLRESULT", [TB] + agac(11, bozuk_ust=True)), ["03.ZZ11"], True)
    ra_dene(sid, "TBLRESULT torun satırı miktarı metin", kitap("TBLRESULT", [TB] + agac(12, bozuk_torun=True)), ["03.ZZ12"], True)
    # 5000 sınırı: önce 5002 okunamayan satır, SONRA eksik ürün
    buyuk = [tb("16.ZZBIG")] + [ts("16.ZZBIG", i, f"ZZX-{i}", "yok") for i in range(1, 5003)]
    ra_dene(sid, "TBLRESULT 5002 okunamayan satırdan SONRA gelen eksik ürün", kitap("TBLRESULT", [TB] + buyuk + agac(13, bozuk_ust=True)), ["03.ZZ13"], True)
    fbuyuk = [["16.ZZBIG", "0 - 10.000.000", "16.ZZBIG", "Buyuk", "00", 1, "KG", None, 1]] + [["0*", "10-2", f"ZZX-{i}", "X", "00", "yok", "KG", None, 1] for i in range(1, 5003)]
    ra_dene(sid, "BOMT05 5002 okunamayan satırdan SONRA blok başlığı bozuk yarı mamul", kitap("FINALLIST", [FB] + fbuyuk + fagac(14, blok_bozuk="yok")), ["03.ZZ14"], True)
    ra_dene(sid, "BOMT05 5002 okunamayan satırdan sonra TAM ağaç (yanlış ret olmamalı)", kitap("FINALLIST", [FB] + fbuyuk + fagac(15)), ["03.ZZ15"], False)
    # önceki denetimde açık kalan 3. yol: tüketim kodu boş, miktarı dolu satır (48fdbe7 kapsamında değil; durum tespiti)
    a = agac(16)
    a[2] = ts("03.ZZ16", 2, None, 5)
    icerik = kitap("TBLRESULT", [TB] + a)
    on = post("/aktarim/recete-agaci/onizle", icerik, {"senaryo": str(sid)}, ad="agac")
    j = on.json() if on.status_code == 200 else {}
    u = [(x["kod"], x["eksik_satir"], x["secili"], x["satir_sayisi"]) for x in j.get("urunler", [])]
    r = c.post(f"{A}/aktarim/recete-agaci/uygula", files={"dosya": ("agac" + UZ, icerik)}, data={"senaryo": str(sid), "neden": "denetim", "urunler": ["03.ZZ16"]}, headers=H)
    kayit("D", "(önceki denetimin 3. yolu) TBLRESULT tüketim kodu BOŞ, miktarı dolu satır: eksik sayılmalı", r.status_code == 422,
          f"önizle ürünler={u} sorunlu={len(j.get('ozet', {}).get('sorunlu', []))}; uygula {r.status_code} {kod(r)} {r.text[:160]}")


# ======================================================================================= E: gerileme / sızıntı / diğer uçlar
def _uret():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sablon_uret_denetim", KOK / "sablonlar" / "uret.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bolum_e():
    u = _uret()
    sid = senaryo("E")
    did = donem()
    S = {"senaryo": str(sid)}
    smm = {"10": "alim", "11": "iade", "12": "uretim", "13": "sayim", "14": "sahit", "15": "gider_mizan", "16": "stok_mizan"}
    uclar = {
        "01": ("/aktarim/satin-alma/onizle", S, "/aktarim/satin-alma/uygula", {**S, "gecerlilik_basi": "2026-12-01", "neden": "denetim"}, None),
        "02": ("/import/fiyat-listesi", S, "/import/fiyat-listesi/uygula", {**S, "gecerlilik_basi": "2026-12-02", "neden": "denetim"}, None),
        "03": ("/aktarim/uretim-adetleri/onizle", S, "/aktarim/uretim-adetleri/uygula", {**S, "neden": "denetim"}, None),
        "04": ("/aktarim/gider-dagitim/onizle", S, "/aktarim/gider-dagitim/uygula", {**S, "neden": "denetim"}, None),
        "06": ("/aktarim/stok-devri/onizle", S, "/aktarim/stok-devri/uygula", {**S, "neden": "denetim"}, None),
        "07": ("/satis-gecmisi/onizle", None, "/satis-gecmisi/yukle", None, None),
        "08": ("/liste-fiyatlari/onizle", None, "/liste-fiyatlari/yukle", None, {"senaryo": sid}),
        "09": ("/smm/receteler/onizle", None, "/smm/receteler/yukle", None, None),
    }
    for no, k in smm.items():
        uclar[no] = (f"/smm/donemler/{did}/veri/{k}/onizle", None, f"/smm/donemler/{did}/veri/{k}", {"onay": "true"}, None)
    print("\n== E · şablonlardan (sablonlar/uret.py) üretilen dolu dosyalar onay istemeden yüklenmeli")
    for t in u.SABLONLAR:
        if t.no not in uclar:
            bilgi("E", f"şablon {t.no} {t.ad}: bu denetimde denenmedi (ayrı akış)")
            continue
        o_yol, o_veri, y_yol, y_veri, y_prm = uclar[t.no]
        d = bayt(u.kitap(t, dolu=True))
        try:
            o = post(o_yol, d, o_veri)
            th = tahminli(o) if o.status_code == 200 else None
            y = post(y_yol, d, y_veri, params=y_prm)
            kayit("E", f"şablon {t.no} {t.ad}: önizleme tahminli değil, onaysız yazılır (200)", o.status_code == 200 and not th and y.status_code == 200,
                  f"önizle {o.status_code} tahminli={th} uyarı={[x[:110] for x in (uyarilar(o) if o.status_code == 200 else [])][:3]} | yaz {kisa(y) if y.status_code >= 400 else 200}")
        except Exception as e:  # noqa: BLE001
            kayit("E", f"şablon {t.no} {t.ad}", False, f"istisna: {e!r}")

    print("\n== E · bağlam sızıntısı: aynı istemcide art arda ve eşzamanlı")
    konum = kitap("Rapor", [["Stok Kodu", "Stok Adı", "Raf Gözü"], ["HM-1", "Biber", 30], ["AMB-1", "Kavanoz", 20]], ust_bos=1)
    adli = kitap("Rapor", [["Stok Kodu", "Stok Adı", "Sayım Miktarı"], ["HM-1", "Biber", 30], ["AMB-1", "Kavanoz", 20]], ust_bos=1)
    yol = f"/smm/donemler/{did}/veri/sayim"
    sira = []
    for i in range(3):
        sira.append(("önizle-konum", tahminli(post(yol + "/onizle", konum))))
        sira.append(("önizle-adlı", tahminli(post(yol + "/onizle", adli))))
        sira.append(("yaz-konum", kod(post(yol, konum, YAZ))))
        sira.append(("yaz-adlı", post(yol, adli, {"onay": "true"}).status_code))
        sira.append(("GET", c.get(f"{A}/smm/donemler/{did}/veri", headers=H).status_code))
    beklenen = [("önizle-konum", True), ("önizle-adlı", False), ("yaz-konum", "tahmin_onayi"), ("yaz-adlı", 200), ("GET", 200)] * 3
    kayit("E", "art arda 15 istek: önizleme tahmin yapar, yazma reddeder, temiz istek temiz kalır", sira == beklenen, str(sira))
    # tanıma ucu (toplu-yukleme/tani) sonra yazma
    t_ = c.post(f"{A}/toplu-yukleme/tani", files=[("dosyalar", ("d" + UZ, konum))], headers=H)
    tj = t_.json()["dosyalar"][0] if t_.status_code == 200 else {}
    bilgi("E", "toplu-yukleme/tani konumdan okunan sayım dosyası", f"{t_.status_code} taninan={tj.get('taninan')} tur={tj.get('tur')} tahminli={tj.get('tahminli')} okuyucu={tj.get('okuyucu')}")
    r = post(yol, konum, YAZ)
    kayit("E", "tanımadan sonra yazma yine 422", r.status_code == 422 and kod(r) == "tahmin_onayi", kisa(r))
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor
    p0 = parmak()

    def is_(i):
        if i % 3 == 0:
            r_ = post(yol + "/onizle", konum)
            return ("önizle-konum", r_.status_code, tahminli(r_) if r_.status_code == 200 else kod(r_))
        if i % 3 == 1:
            r_ = post(yol + "/onizle", adli)
            return ("önizle-adlı", r_.status_code, tahminli(r_) if r_.status_code == 200 else kod(r_))
        r_ = post(yol, konum, YAZ)
        return ("yaz-konum", r_.status_code, kod(r_))
    with ThreadPoolExecutor(12) as ex:
        sonuc = Counter(ex.map(is_, range(90)))
    f = fark(p0, parmak())
    kayit("E", "eşzamanlı 90 istek (12 iş parçacığı): sızıntı yok, DB değişmedi",
          dict(sonuc) == {("önizle-konum", 200, True): 30, ("önizle-adlı", 200, False): 30, ("yaz-konum", 422, "tahmin_onayi"): 30} and not f, f"{dict(sonuc)} DB farkı={f or 'YOK'}")

    print("\n== E · yazan diğer uçlar: tahminle / konumdan okuyup 422 vermeyen var mı")
    sid2 = senaryo("E2")
    S2 = {"senaryo": str(sid2)}

    def yaz_dene(ad, o_yol, o_veri, y_yol, y_veri, icerik, y_prm=None, beklenen=422):
        o = post(o_yol, icerik, o_veri)
        p0_ = parmak()
        y = post(y_yol, icerik, y_veri, params=y_prm)
        f_ = fark(p0_, parmak())
        th = tahminli(o) if o.status_code == 200 else None
        kayit("E", f"{ad}: tahminli dosya yazan uçta {beklenen} ve DB değişmedi", y.status_code == beklenen and not f_,
              f"önizle {o.status_code} tahminli={th} {'' if o.status_code == 200 else kisa(o)} | yaz {kisa(y) if y.status_code >= 400 else '200 YAZILDI'} DB farkı={f_ or 'YOK'}")
        return o, y
    salma = kitap("S.ALMA BF", [["Mlzm.", "Açklm.", "Mlzm. Tp.", "Stk. Brm.", "Pr. Brm.", "Btç. Brm. Fytlr."], ["ZZ.10.001", "Deneme A", "0001-Hammadde", "KG", "TL", 18.5],
                                ["ZZ.11.001", "Deneme B", "0017-Yardımcı Malzeme", "KG", "TL", 4.2], ["ZZ.11.002", "Deneme C", "0017-Yardımcı Malzeme", "KG", "TL", 5.2]])
    yaz_dene("satın alma", "/aktarim/satin-alma/onizle", S2, "/aktarim/satin-alma/uygula", {**S2, "gecerlilik_basi": "2026-12-01", "neden": "denetim", "onay": "true"}, salma)
    yaz_dene("fiyat listesi", "/import/fiyat-listesi", S2, "/import/fiyat-listesi/uygula", {**S2, "gecerlilik_basi": "2026-12-01", "neden": "denetim", "onay": "true"}, salma)
    sg = kitap("Sayfa1", [["Ürn. Kodu", "Müşteri", "Tarih", "Fiyat", "Para Birimi", "Adet"], ["ZZ-1", "Deneme Ltd", "01.10.2026", 12.5, "TL", 10],
                          ["ZZ-2", "Deneme Ltd", "02.10.2026", 13.5, "TL", 20], ["ZZ-3", "Deneme Ltd", "03.10.2026", 14.5, "TL", 30]])
    yaz_dene("satış geçmişi", "/satis-gecmisi/onizle", None, "/satis-gecmisi/yukle", None, sg, {"onay": "true", "kayitlilari_da_ekle": "true"})
    lf = kitap("Sayfa1", [["Ürn. Kodu", "Yıl", "Liste Fyt."], ["ZZ-1", 2026, 12.5], ["ZZ-2", 2026, 13.5], ["ZZ-3", 2026, 14.5]])
    yaz_dene("liste fiyatları", "/liste-fiyatlari/onizle", None, "/liste-fiyatlari/yukle", None, lf, {"onay": "true", "senaryo": sid2})
    sd = kitap("Stokta Kalan", [["Ürn. Kodu", "Stok Adedi", "Stok Brm. Maliyeti"], ["ZZ-1", 100, 12.5], ["ZZ-2", 200, 13.5], ["ZZ-3", 300, 14.5]])
    yaz_dene("stok devri", "/aktarim/stok-devri/onizle", S2, "/aktarim/stok-devri/uygula", {**S2, "neden": "denetim", "onay": "true"}, sd)
    tbk = list(TB)
    tbk[1], tbk[5], tbk[7], tbk[9] = "Mlz. Kodu", "Tüketim Mlz. Kodu", "Tüketim Mikt.", "Fire Oran."
    rc = kitap("TBLRESULT", [tbk, tb("ZZ03-1"), ts("ZZ03-1", 1, "ZZ02-1", 1), ts("ZZ03-1", 2, "ZZETK-1", 1), ts("ZZ03-1", 3, "ZZETK-2", 2, 1)])
    yaz_dene("SMM reçete dökümü", "/smm/receteler/onizle", None, "/smm/receteler/yukle", YAZ, rc)
    o = post("/aktarim/recete-agaci/onizle", rc, S2, ad="agac")
    p0 = parmak()
    y = c.post(f"{A}/aktarim/recete-agaci/uygula", files={"dosya": ("agac" + UZ, rc)}, data={**S2, "neden": "denetim", "urunler": ["ZZ03-1"]}, headers=H)
    bilgi("E", "reçete ağacı (tahminli TBLRESULT başlıkları)", f"önizle {kisa(o)} | uygula {kisa(y) if y.status_code >= 400 else '200 YAZILDI'} DB farkı={fark(p0, parmak()) or 'YOK'}")

    # satın alma / fiyat listesi: klasik düzende BAŞLIKSIZ I sütunu revize fiyat olarak konumdan okunuyor (import_servisi._revize_sutunu)
    print("\n== E · satın alma / fiyat listesi: başlıksız I sütunu (revize fiyat) konumdan")
    sb = ["Malzeme", "Açıklama", "Malzeme Tipi", "Stok Birimi", "Para Birimi", "Bütçe Birim Fiyatları"]
    for ad, baslik in (("başlık satırı 6 sütun (I hiç yok)", sb), ("I başlığı boş hücre", sb + [None, None, None])):
        d = kitap("S.ALMA BF", [baslik, ["ZZ.20.001", "Deneme R1", "0001-Hammadde", "KG", "TL", 18.5, None, None, 777.77],
                                ["ZZ.20.002", "Deneme R2", "0017-Yardımcı Malzeme", "KG", "TL", 4.2, None, None, 888.88]])
        sidr = senaryo("E-rev-" + ad[:8])
        SR = {"senaryo": str(sidr)}
        o = post("/aktarim/satin-alma/onizle", d, SR)
        p0 = parmak()
        y = post("/aktarim/satin-alma/uygula", d, {**SR, "gecerlilik_basi": "2026-12-01", "neden": "denetim", "onay": "true"})
        f = fark(p0, parmak())
        iz = sorgu("select count(*) from degisiklik_kaydi where yeni like '%777.77%' or yeni like '%888.88%'")[0][0]
        tablolar = [t for t in parmak() if sorgu(f'select count(*) from "{t}" where ' + " or ".join(
            f'cast("{k[1]}" as text) like \'%777.77%\'' for k in sorgu(f'pragma table_info("{t}")')))[0][0]] if y.status_code == 200 else []
        kayit("E", f"satın alma · {ad}: başlıksız I'daki sayı (777,77) onaysız revize fiyat olarak yazılMAMALI",
              not (y.status_code == 200 and tablolar), f"önizle {o.status_code} tahminli={tahminli(o) if o.status_code == 200 else None} "
              f"uyarı={[x[:120] for x in (uyarilar(o) if o.status_code == 200 else [])][:3]} | uygula {y.status_code} {kod(y)} | 777,77 geçen tablolar={tablolar} günlük izi={iz}")
        o = post("/import/fiyat-listesi", d, SR)
        y = post("/import/fiyat-listesi/uygula", d, {**SR, "gecerlilik_basi": "2026-12-03", "neden": "denetim", "onay": "true"})
        bilgi("E", f"fiyat listesi · {ad}", f"önizle {o.status_code} tahminli={tahminli(o) if o.status_code == 200 else None} | uygula {y.status_code} {kod(y)} {y.text[:200]}")


BOLUMLER = {"a": bolum_a, "b": bolum_b, "c1": bolum_c1, "c2": bolum_c2, "d": bolum_d, "e": bolum_e}

if __name__ == "__main__":
    for ad in (sys.argv[2:] or list(BOLUMLER)):
        print(f"\n################ BÖLÜM {ad.upper()}")
        try:
            BOLUMLER[ad]()
        except Exception:  # noqa: BLE001
            SONUC.append((ad.upper(), "bölüm istisnayla kesildi", "KALDI"))
            traceback.print_exc(file=sys.stdout)
    print("\n################ ÖZET")
    for b in sorted({x[0] for x in SONUC}):
        s = [x for x in SONUC if x[0] == b]
        print(f"{b}: {sum(1 for x in s if x[2] == 'GEÇTİ')} geçti, {sum(1 for x in s if x[2] == 'KALDI')} kaldı, {sum(1 for x in s if x[2] == 'BİLGİ')} bilgi")
    for x in SONUC:
        if x[2] == "KALDI":
            print("  KALDI:", x[0], "·", x[1])
