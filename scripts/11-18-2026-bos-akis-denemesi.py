"""Sıfırdan (boş veritabanı) kullanım denemesi: parametre → malzeme → havuz → ürün → reçete → hesap. Kullanım: python <bu dosya> <geçici.db>"""
import os, sys
os.environ["GIRIS_ZORUNLU"]="0"; os.environ["ONBELLEK_ISITMA"]="0"
os.environ["VERITABANI_URL"]="sqlite:///"+sys.argv[1]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient
from backend.uygulama import app
c=TestClient(app); H={"X-Kullanici":"deneme"}; A="/api/v1"
def p(ad,r):
    print(f"{ad}: {r.status_code}", (r.text[:220] if r.status_code>=400 else ""))
    return r
s=p("senaryo",c.post(f"{A}/senaryolar",json={"sezon_ad":"2030-2031","tur":"fiyat_calismasi","ad":"Bos"},headers=H)).json()["id"]
print("havuzlar:", [h["kod"] for h in c.get(f"{A}/gider-havuzlari?senaryo={s}").json().get("kayitlar",[])])
for a,v in [("enflasyon","0.25"),("satis_kar","0.2"),("vardiya_saati","7.5"),("kur.USD","40"),("faiz.TL","0.4"),("stok_ay.TL","6")]:
    p("param "+a,c.post(f"{A}/parametreler/{a}/degerler?senaryo={s}",json={"deger":v,"gecerlilik_basi":"2026-06-01","neden":"ilk"},headers=H))
p("malzeme karti",c.post(f"{A}/malzemeler",json={"kod":"KAV","ad":"Kavanoz","tip":"0008-Ambalaj Malzeme","birim":"AD","para_birimi":"TL","zs":"S"},headers=H))
p("malzeme fiyati",c.post(f"{A}/malzemeler/KAV/fiyatlar?senaryo={s}",json={"fiyat":"6","gecerlilik_basi":"2026-06-01","neden":"ilk"},headers=H))
from backend.servisler.gider_servisi import HAVUZ_KODLARI, AMBALAJ_BAZLI
for k in HAVUZ_KODLARI:
    g={"ad":k,"neden":"ilk","toplam_tutar":"1000000","baz_tipi":"adet" if k in AMBALAJ_BAZLI else "saniye"}
    if k not in AMBALAJ_BAZLI: g["baz_miktar"]="100000000"
    p("havuz "+k,c.put(f"{A}/gider-havuzlari/{k}?senaryo={s}",json=g,headers=H))
p("ambalaj",c.put(f"{A}/ambalaj-siniflari?senaryo={s}",json={"siniflar":[{"ad":"370 ml kavanoz","hacim":"370","uretim_adedi":"100000","katsayi":"0.5"}],"neden":"ilk"},headers=H))
print("havuzlar sonra:", [h["kod"] for h in c.get(f"{A}/gider-havuzlari?senaryo={s}").json().get("kayitlar",[])])
p("urun",c.put(f"{A}/urunler/T1",json={"ad":"Test 370 ml","ambalaj_hacmi":"370","hat":"Niko","taze_tursu_sinifi":"Turşu/Turşu","suzme_kg":"0.18"},headers=H))
p("hedef",c.put(f"{A}/urunler/T1/uretim-hedefi?senaryo={s}",json={"vardiya_uretim_adedi":"50000","dolum_personel":"10","etiketleme_adedi":"30000","etiket_personel":"5","mal_kabul_miktar_kg":"0.2","neden":"ilk"},headers=H))
p("recete",c.post(f"{A}/urunler/T1/recete?senaryo={s}",json=[{"malzeme_kodu":"KAV","ad":"Kavanoz","miktar":"1","birim":"AD"}],headers=H))
r=p("hesapla",c.post(f"{A}/urunler/T1/hesapla",json={"senaryo_id":s},headers=H))
print("sonuc:", r.json() if r.status_code>=400 else r.json().get("sonuc",{}).get("toplam_birim_maliyet"))
