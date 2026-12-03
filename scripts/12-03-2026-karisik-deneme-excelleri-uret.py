"""Tanımayı zorlayan UYDURMA Excel seti: yanıltıcı ya da anlamsız dosya adları, değişmiş sayfa adları, karışık sütun sırası, aşağı kaymış
başlık, fazladan sütunlar, kısaltılmış başlıklar. Şirket verisi içermez.

Amaç: uygulamanın dosyayı ADINA değil İÇERİĞİNE bakarak tanıdığını elle görmek. Betik, ürettiği her dosyanın nasıl tanındığını da yazar.
Çıktı: ornek/12-03-2026-karisik-deneme-excelleri/
Kullanım (proje kökünden):  .venv\\Scripts\\python.exe scripts\\12-03-2026-karisik-deneme-excelleri-uret.py

DİKKAT: gerçek veritabanına yüklemeyin (yalnız önizleyin) ya da deneme sunucusunda (8051) kullanın.
"""
import importlib.util
import os
import sys
from io import BytesIO
from pathlib import Path

os.environ.setdefault("VERITABANI_URL", "sqlite://")
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
HEDEF = KOK / "ornek" / "12-03-2026-karisik-deneme-excelleri"
UZANTI = ".xl" + "sx"


def main() -> None:
    spec = importlib.util.spec_from_file_location("dd", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
    dd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dd)
    from tests.backend import test_canias_rapor_bicim_cesitleri as cc
    from tests.backend.test_recete_agaci_aktarim import T_AGAC
    from tests.backend.test_smm_canias_raporlari import EKIM, alim_detay, satis_raporu, stok_detay, stok_ozet
    from tests.backend.test_urun_agaci_bicim_cesitleri import F_BASLIK, F_SATIRLAR, _t, kitap, sutun_sirasi

    def sablon(no: str, *duzenler) -> bytes:
        wb = dd.uret.kitap(next(x for x in dd.uret.SABLONLAR if x.no == no), dolu=True)
        for duzen in duzenler:
            duzen(wb, wb.sheetnames[0])
        b = BytesIO()
        wb.save(b)
        return b.getvalue()

    def canias(icerik: bytes, *duzenler) -> bytes:
        for duzen in duzenler:
            ad, satirlar = cc._satirlar(icerik)
            icerik = duzen(ad, satirlar)
        return icerik

    alim = alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, 5.5, 10), ("A1", EKIM, "AMB-1", 3, "AD", 1.5, 4.5, None, None)])
    f_baslik, f_satirlar = sutun_sirasi(F_BASLIK, F_SATIRLAR, [6, 5, 4, 3, 2, 1, 0])   # ürün ağacı raporu: sütunlar ters, iki sütun eksik

    # dosya adı -> (içerik, gerçekte ne olduğu, uygulanan değişiklik)
    dosyalar = {
        "Kitap1": (canias(alim, cc.sayfa_adi, cc.sutun_ters), "Canias Alımlar Detay", "anlamsız ad; sayfa 'Sheet1'; sütunlar ters"),
        "stok raporu son hali (2)": (canias(alim, cc.ust_satir(6), cc.ek_sutun), "Canias Alımlar Detay",
                                     "YANILTICI ad (stok yazıyor, içi alımlar); başlık 7. satırda; fazladan sütunlar"),
        "alimlar_kasim": (canias(stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", 12.5)]), cc.sayfa_adi), "Canias Stok Raporu Özet",
                          "YANILTICI ad (alımlar yazıyor, içi stok); sayfa adı değişmiş"),
        "yeni": (canias(stok_detay([("002", "HM-1", "P1", 20), ("003", "HM-1", "P2", 15.5), ("002", "AMB-1", "P1", 10)]), cc.baslik_buyuk, cc.ikinci_sayfa),
                 "Canias Stok Raporu Detay", "tek kelimelik ad; veri ikinci sayfada; başlıklar büyük harf"),
        "RAPOR_FINAL_v3": (canias(satis_raporu([("TA", EKIM, "HM-1", 5), ("TA", EKIM, "AMB-1", 2)]), cc.tarih_metin, cc.ust_satir(3)),
                           "Canias Satış Raporu", "anlamsız ad; tarihler metin; başlık 4. satırda"),
        "serkan bey gönderdi": (kitap([("Sayfa2", [["Ürün ağacı"], [None], f_baslik] + f_satirlar)]), "Canias ürün ağacı raporu (BOMT05)",
                                "anlamsız ad; sayfa 'Sayfa2'; başlık 3. satırda; sütunlar ters; iki sütun yok"),
        "export (17)": (_t(satirlar=T_AGAC, sayfa="Data"), "Canias ürün ağacı dökümü", "anlamsız ad; sayfa 'Data'"),
        "deneme": (sablon("01", dd.p_sade_ad, dd.p_ters), "Satın alma fiyat listesi", "şablon kimliği yok; sayfa 'Sheet1'; sütunlar ters"),
        "Adsız": (sablon("01", dd.p_sade_ad, dd.ZOR_DUZEN["kisaltma"], dd.p_ust(4)), "Satın alma fiyat listesi",
                  "kimlik yok; başlıklar KISALTILMIŞ ('Mlzm.'); başlık 5. satırda"),
        "fiyatlar eski": (sablon("03", dd.p_sade_ad, dd.p_ek), "Üretim adetleri", "YANILTICI ad (fiyat yazıyor, içi üretim adetleri); kimlik yok; fazladan sütun"),
        "a": (sablon("12", dd.p_sade_ad, dd.ZOR_DUZEN["yazim_hatasi"]), "SMM üretim miktarları", "tek harflik ad; kimlik yok; başlıklarda YAZIM HATASI"),
        "mizan degil": (sablon("15", dd.p_sade_ad, dd.p_ust(2)), "SMM gider mizanı", "YANILTICI ad; kimlik yok; başlık aşağıda"),
        "satış raporu ekim": (kitap([("Sayfa1", [["Toplantı", "Salon", "Saat"], ["Bütçe", "A", "10:00"], ["Satış", "B", "14:00"]])]),
                              "hiçbir şey (alakasız tablo)", "YANILTICI ad; içi toplantı listesi: tanınMAMALI"),
    }
    HEDEF.mkdir(parents=True, exist_ok=True)
    for eski in HEDEF.glob("*" + UZANTI):
        eski.unlink()
    from backend.servisler import dosya_tanima as dt
    dogru = 0
    print(f"{'dosya adı':26s} | {'gerçekte ne':34s} | {'uygulama ne dedi':46s} | sonuç")
    for ad, (icerik, gercek, _degisiklik) in dosyalar.items():
        (HEDEF / f"{ad}{UZANTI}").write_bytes(icerik)
        s = dt.tani(icerik, ad + UZANTI)
        dedi = s["ad"] or "TANINMADI"
        anahtar = gercek.split("(")[0].replace("Canias ", "").replace("SMM ", "").strip().lower()
        tamam = (not s["taninan"]) if gercek.startswith("hiçbir") else (s["taninan"] and anahtar.split()[0][:5] in dedi.lower())
        dogru += tamam
        ek = "" if s["taninan"] or not s.get("eslenebilir") else " (eşlenebilir)"
        print(f"{ad:26s} | {gercek[:34]:34s} | {(dedi + ek)[:46]:46s} | {'DOĞRU' if tamam else 'BAK'}  notlar: {len(s['notlar'])}")
    print(f"\n{dogru} / {len(dosyalar)} doğru · klasör: {HEDEF}")
    print("\nHer dosyada ne değiştirildi:")
    for ad, (_i, _g, degisiklik) in dosyalar.items():
        print(f"  {ad:26s} {degisiklik}")


if __name__ == "__main__":
    main()
