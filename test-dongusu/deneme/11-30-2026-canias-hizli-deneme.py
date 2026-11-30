"""Canias raporları hızlı kullanıcı denemesi (8048 test sunucusu, uydurma veri).

Serkan Bey'in gönderdiği beş raporun DÜZENİNDE (başlıklar aynen) uydurma dosyalar üretir; içindeki kodlar test veritabanındaki gerçek
kodlardır. Her yükleme ekranında: önizleme 200 mü, yüklemeyi durduran hata var mı, uyarılar ne; sonra yükleyip son yüklemeyi geri alır
(test veritabanı eski haline döner). Gerçek şirket verisi kullanılmaz.
Kullanım (proje kökünden): .venv/Scripts/python test-dongusu/deneme/11-30-2026-canias-hizli-deneme.py
"""
import io
import sys

import httpx
from openpyxl import Workbook

sys.stdout.reconfigure(encoding="utf-8")
A = "/api/v1"
c = httpx.Client(base_url="http://127.0.0.1:8048", timeout=300)
c.post(f"{A}/kimlik/giris", json={"kullanici_adi": "direktor", "sifre": "Deneme2026!"}).raise_for_status()
SONUC: list[str] = []
EKIM = 46296   # 01.10.2026 (Excel seri)


def yaz(ad, ok, not_=""):
    SONUC.append(f"{'TUTTU ' if ok else 'TUTMADI'} · {ad}{' · ' + not_ if not_ else ''}")


def kitap(sayfa, satirlar) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for r in satirlar:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def uyarilar(j) -> list[str]:
    return j.get("uyarilar") or (j.get("ozet") or {}).get("uyarilar") or []


# ---------------------------------------------------------------- test veritabanından kodlar
donem = next(d for d in c.get(f"{A}/smm/donemler").json()["kayitlar"] if d["ay"] == 10)
DON = donem["id"]
if donem.get("kilitli"):
    c.post(f"{A}/smm/donemler/{DON}/kilit-ac", json={"neden": "hızlı deneme"})
stok = c.get(f"{A}/smm/donemler/{DON}/stok", params={"yalniz_hareketli": False}).json()["kayitlar"]
hm = [k["kod"] for k in stok if (k.get("mizan_kodu") or "").startswith(("150", "151"))][:4]
urunler = [u["kod"] for u in c.get(f"{A}/urunler", params={"senaryo": 2}).json()["kayitlar"]][:3]
malzemeler = [m["kod"] for m in c.get(f"{A}/malzemeler", params={"senaryo": 2}).json()["kayitlar"]][:3]
SONUC.append(f"BİLGİ   · kodlar: SMM 150/151 {hm} · ürün {urunler} · malzeme {malzemeler}")

ALIM_OZET = ["Malzeme", "Malzeme Açıklaması", "Miktar", "Miktar Br.", "Satın Alma Fiyatı (TL)", "P. Br.", "Satın Alma Fiyatı (TL)",
             "Toplam Masraf (TL)"]
ALIM_DETAY = ["Gelen Fatura Tipi", "Satınalma Fatura No", "Satınalma Fatura Kalemi", "Tedarikçi Num.", "Tedarikçi Adı", "Belge Tarihi",
              "Malzeme", "Malzeme Açıklaması", "Miktar", "Miktar Br.", "Satın Alma Fiyatı", "Satın Alma Para Birimi", "Satın Alma Fiyatı(TL)",
              "Toplam Net(TL)", "Toplam Masraf(TL)", "Diğer Masraflar(TL)", "Satınalma Sip. Tipi", "Sipariş Miktarı", "Satınalma Sip. No",
              "Satınalma Sip. Kalemi", "Sipariş Fiyatı", "Sipariş Para Birimi", "Sipariş Fiyatı(TL)", "Harici Fatura Tip/Seri",
              "Harici Fatura No", "Gönderim Tarihi", "Ödeme Koşulu"]
SATIS = ["Malzeme", "Malzeme Açıklaması", "Müşteri", "Müşteri Adı", "Posta Kodu", "Başlangıç Tarihi", "Satış Departmanı", "Satış Belge Tipi",
         "Sal. Bel. Num.", "Kalem Num.", "Miktar", "Miktar Br.", "2. Br. Miktarı", "2.Miktar Br.", "Açık Miktar", "Satış Fiyatı",
         "Fiyat Faktörü", "Brüt Değer", "Alt Toplam", "KDV Değeri", "Genel Toplam", "P. Br.", "Seçili Kur Fiyatı", "Seçili Kur Neti",
         "F. P. Br.", "Seçili Kur İnd.li Neti", "Seçili Kur KDVsi", "Genel Toplam", "Fatura Alıcısı", "Fatura Alıcı Adı",
         "Fatura Alıcısı Num.", "Mal Alıcı", "Hes. Maliyet Miktarı 1", "Kâr / Zarar Miktarı 1", "Kâr oranı 1", "Hes. Maliyet Miktarı 2",
         "Kâr / Zarar Miktarı 2", "Kâr oranı 2", "Hes. Maliyet Miktarı 3", "Kâr / Zarar Miktarı 3", "Kâr oranı 3", "Satış Kalem Tipi",
         "Mal Alıcı Adı", "Mal Alıcısı Num.", "Satın Alma Bilgisi", "Seçenek Açıklaması", "Müşteri Sipariş Numarası", "Açıklama", "Ülke",
         "Malzeme Markası"]
STOK_DETAY = ["Tesis", "Depo", "St.Yeri", "Ö.St.Tipi", "Malzeme", "Malzeme Açıklaması", "Parti No", "Toplam Stok", "Stok Birimi",
              "2.Toplam Stok", "Sanal rezervasyon", "2.Miktar Br.", "Malzeme Tipi", "Mlz.Grb.", "Seçenek Açıklaması", "Rapor PB.",
              "Para Birimi"]


def satis_satiri(kod, t, miktar, fiyat, pb, tip):
    r = [None] * len(SATIS)
    r[0], r[1], r[2], r[3], r[5], r[7], r[10], r[11], r[15], r[16], r[21] = kod, "x", "M00001", "UYDURMA MUSTERI", t, tip, miktar, "AD", fiyat, 1, pb
    return r


def detay_satiri(tip, t, kod, miktar, fiyat, pb, net, masraf, diger):
    return [tip, "F1", 10, "T-1", "UYDURMA TEDARIKCI", t, kod, "x", miktar, "KG", fiyat, pb, fiyat, net, masraf, diger, "40", miktar, "S1", 10,
            fiyat, pb, fiyat, "A", "E1", t, "030"]


alim_ozet = kitap("TBLSMRRESULT", [ALIM_OZET] + [[k, "x", 100, "KG", 1.5, "USD", 63.0, 2.4] for k in hm] + [["PLT.00001", "palet", 5, "AD", 500, "TL", 500, 0]])
alim_detay = kitap("TBLDTLRESULT", [ALIM_DETAY] + [detay_satiri("A1", EKIM + 3, k, 50, 20, "TL", 1000, 0, 25) for k in hm]
                   + [detay_satiri("MT1", EKIM + 5, hm[0], 1, 0, "TL", 0, 40, 0)] + [detay_satiri("A1", EKIM - 2, m, 10, 1.2, "USD", 600, 0, 0) for m in malzemeler])
satis = kitap("IASSALHEADLIST", [SATIS] + [satis_satiri(u, EKIM + 10, 1000, 2.5, "USD", "F21") for u in urunler]
              + [satis_satiri(hm[0], EKIM + 12, 200, 30, "TL", "F01"), satis_satiri("PLT.00001", EKIM + 12, 3, 400, "TL", "F01"),
                 satis_satiri(urunler[0], EKIM + 14, -50, 2.5, "USD", "F08")])
stok_detay = kitap("IASINVITEMLIST", [STOK_DETAY] + [["01", d, "001", "1", k, "x", "P1", q, "KG", 0, 0, None, "0003", "G", None, 25, "TL"]
                                                       for k in hm + urunler for d, q in (("002", 400), ("012", -30))])
stok_ozet = kitap("Pivot", [["Toplam Stok"], ["Malzeme", "Malzeme Açıklaması", "Stok Birimi", "Toplam Stok"]] + [[k, "x", "KG", 370] for k in hm])


def smm(kaynak, icerik, ad, masraf=None):
    data = {} if masraf is None else {"masraf_dahil": masraf}
    o = c.post(f"{A}/smm/donemler/{DON}/veri/{kaynak}/onizle", files={"dosya": (ad, icerik)}, data=data)
    if o.status_code != 200:
        yaz(f"SMM {kaynak} · {ad} önizleme", False, o.text[:200]); return
    j = o.json()
    yaz(f"SMM {kaynak} · {ad} önizleme", True, f"{j.get('bicim_ad')} · {j.get('dosyadaki')} kalem · sorunlu {len(j.get('sorunlu') or [])}")
    for u in uyarilar(j)[:6]:
        SONUC.append(f"        uyarı: {u[:170]}")
    r = c.post(f"{A}/smm/donemler/{DON}/veri/{kaynak}", files={"dosya": (ad, icerik)}, data={"onay": "true", **data})
    yaz(f"SMM {kaynak} · {ad} yükleme (seçim sorulmadan)", r.status_code == 200, r.text[:160] if r.status_code != 200 else "")
    if r.status_code == 200:
        g = c.post(f"{A}/smm/donemler/{DON}/veri/{kaynak}/son-yuklemeyi-geri-al", json={"neden": "hızlı deneme geri"})
        yaz(f"SMM {kaynak} · geri al", g.status_code == 200, g.text[:120] if g.status_code != 200 else "")


smm("alim", alim_ozet, "Alımlar Özet.xlsx")
smm("alim", alim_detay, "Alımlar Detay.xlsx")
smm("satis", satis, "Satış Raporu.xlsx")
smm("sayim", stok_ozet, "Stok Raporu Özet.xlsx")
smm("sayim", stok_detay, "Stok Raporu Detay.xlsx")

# ---------------------------------------------------------------- Fiyat Çalışması
o = c.post(f"{A}/satis-gecmisi/onizle", files={"dosya": ("Satış Raporu.xlsx", satis)})
yaz("Satış Geçmişi önizleme", o.status_code == 200 and not o.json().get("hatalar"), o.text[:200] if o.status_code != 200 else
    f"eklenecek {o.json().get('eklenecek')} · hata {len(o.json().get('hatalar') or [])}")
for u in uyarilar(o.json())[:5]:
    SONUC.append(f"        uyarı: {u[:170]}")
r = c.post(f"{A}/satis-gecmisi/yukle", files={"dosya": ("Satış Raporu.xlsx", satis)})
yaz("Satış Geçmişi yükleme", r.status_code == 200, r.text[:200])
if r.status_code == 200:
    yaz("Satış Geçmişi geri al", c.post(f"{A}/satis-gecmisi/son-yuklemeyi-geri-al", json={"neden": "hızlı deneme geri"}).status_code == 200)

o = c.post(f"{A}/import/fiyat-listesi", files={"dosya": ("Alımlar Detay.xlsx", alim_detay)},
           data={"senaryo": "2", "gecerlilik_basi": "2026-11-30"})
yaz("Malzeme Fiyatları › Fiyat listesi önizleme (Alımlar Detay)", o.status_code == 200, o.text[:200] if o.status_code != 200 else
    f"değişen {len(o.json().get('degisen') or [])}")
for u in uyarilar(o.json())[:5] if o.status_code == 200 else []:
    SONUC.append(f"        uyarı: {u[:170]}")

o = c.post(f"{A}/aktarim/stok-devri/onizle", files={"dosya": ("Stok Raporu Detay.xlsx", stok_detay)}, data={"senaryo": "2"})
yaz("Stokta kalan önizleme (Stok Raporu Detay)", o.status_code == 200 and not o.json().get("hatalar"), o.text[:200] if o.status_code != 200 else
    f"hata {len(o.json().get('hatalar') or [])}")
for u in uyarilar(o.json())[:6] if o.status_code == 200 else []:
    SONUC.append(f"        uyarı: {u[:170]}")
o = c.post(f"{A}/aktarim/stok-devri/onizle", files={"dosya": ("Stok Raporu Özet.xlsx", stok_ozet)}, data={"senaryo": "2"})
yaz("Stokta kalan: Stok Raporu Özet anlaşılır mesajla reddedilir", o.status_code == 422 and o.json().get("kod") == "canias_ozet_rapor",
    o.json().get("mesaj", "")[:150])

print("\n".join(SONUC))
print(f"\nTOPLAM: {sum(1 for s in SONUC if s.startswith('TUTTU'))} / {sum(1 for s in SONUC if s.startswith(('TUTTU', 'TUTMADI')))} tuttu")
