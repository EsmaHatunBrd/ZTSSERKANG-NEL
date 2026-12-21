"""Kapsamlı yükleme testi için kodla üretilmiş (UYDURMA) Excel seti ve boş bir deneme veritabanı.

Gerçek veritabanına ve şirket dosyalarına dokunmaz. Çıktı: test-dongusu/kullanici-testi/
  dosyalar/<grup>/NNN-ad.xlsx   (her çalıştırmada yeniden yazılır)
  deneme.db                     (yalnız --db-sifirla verilirse ya da hiç yoksa yeniden kurulur: Kasım 2026 dönemi + bir çalışma)
Kullanım:  .venv\\Scripts\\python.exe scripts\\12-21-2026-test-seti-uret.py [--db-sifirla]
Senaryolar: docs/12-21-2026-kapsamli-yukleme-test-senaryolari.md
"""
import sys
from datetime import date
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
HEDEF = KOK / "test-dongusu" / "kullanici-testi"
UZANTI = ".xl" + "sx"


def _seri(t: date) -> int:
    """Excel seri gün sayısı (Canias tarihleri böyle gelir)."""
    return (t - date(1899, 12, 30)).days


KASIM, EKIM = _seri(date(2026, 11, 12)), _seri(date(2026, 10, 20))


def tablo(sayfa: str, matris: list[list], ek_sayfalar: list[tuple[str, list[list]]] | None = None, once: bool = False) -> bytes:
    """Tek sayfalı kitap; `ek_sayfalar` verilirse onlar da eklenir (`once`: ek sayfalar asıl sayfadan ÖNCE gelir)."""
    wb = Workbook()
    sayfalar = [(sayfa, matris)]
    sayfalar = (list(ek_sayfalar or []) + sayfalar) if once else (sayfalar + list(ek_sayfalar or []))
    for i, (ad, satirlar) in enumerate(sayfalar):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = ad
        for r in satirlar:
            ws.append(list(r))
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


# ---------------------------------------------------------------- matris işlemleri (başlık satırı: `h`, 0 tabanlı)
def sutun_no(m, h, ad):
    return m[h].index(ad)


def sutun_sil(m, h, *adlar):
    silinecek = {sutun_no(m, h, a) for a in adlar}
    return [[v for i, v in enumerate(r) if i not in silinecek] if len(r) > max(silinecek) else list(r) for r in m]


def sutun_ekle(m, h, ad, deger):
    return [list(r) + ([ad] if i == h else [deger] if i > h else []) for i, r in enumerate(m)]


def adlandir(m, h, yeni: dict):
    return [[yeni.get(v, v) for v in r] if i == h else list(r) for i, r in enumerate(m)]


def sirala(m, h, sira: list[str]):
    """Başlıkları `sira` ile başlayacak şekilde yeniden dizer; sayılmayan sütunlar özgün sırasıyla arkaya gider."""
    once = [sutun_no(m, h, a) for a in sira]
    dizi = once + [i for i in range(len(m[h])) if i not in once]
    return [[r[i] if i < len(r) else None for i in dizi] if j >= h else list(r) for j, r in enumerate(m)]


def degistir(m, satir, sutun, deger):
    m = [list(r) for r in m]
    m[satir][sutun] = deger
    return m


def main() -> None:
    from sablonlar import uret
    from tests.backend.test_mutabakat import BOZUK_SEVIYE, TBL, _tblresult
    from tests.backend.test_mutabakat_fiyat import URETIM, URETIM_BASLIK
    from tests.backend.test_recete_agaci_aktarim import T_AGAC
    from tests.backend.test_smm_canias_raporlari import DETAY_BASLIK, alim_ozet, satis_raporu, stok_detay, stok_ozet
    from tests.backend.test_urun_agaci_bicim_cesitleri import _t
    from tests.backend.test_urun_agaci_finallist import finallist
    from tests.backend.test_yukleme_guvenligi_fiyat import _kitap as fiyat_kitabi
    from tests.backend.test_yukleme_guvenligi_smm import _mizan

    def sablon(no: str) -> bytes:
        b = BytesIO()
        uret.kitap(next(x for x in uret.SABLONLAR if x.no == no), dolu=True).save(b)
        return b.getvalue()

    def sablon_matrisi(no: str) -> tuple[str, list[list]]:
        """Şablonun örnek verili ilk sayfası: (sayfa adı, satırlar). Sondaki boş hücreler ve boş satırlar atılır."""
        ws = uret.kitap(next(x for x in uret.SABLONLAR if x.no == no), dolu=True).worksheets[0]
        m = []
        for r in ws.iter_rows(values_only=True):
            r = list(r)
            while r and r[-1] is None:
                r.pop()
            if r:
                m.append(r)
        return ws.title, m

    def alim_matrisi(satirlar) -> list[list]:
        """Canias Alımlar Detay. satirlar: (tip, tarih, kod, miktar, birim, TL fiyat, Toplam Net(TL), Toplam Masraf(TL), Diğer Masraflar(TL))."""
        m = [list(DETAY_BASLIK)]
        for i, (tip, t, kod, mk, br, fiyat, net, ms, dg) in enumerate(satirlar, start=1):
            m.append([tip, f"F{i:04d}", 10, "T-001", "Uydurma Tedarik A.Ş.", t, kod, f"{kod} açıklama", mk, br, fiyat, "TL", fiyat, net, ms, dg,
                      "NB", mk, "S-1", 10, fiyat, "TL", fiyat, "A", "E-1", t, "30 gün"])
        return m

    def yalniz(no: str, kod: str = "99.03.001") -> bytes:
        """Şablonun örnek verisinden yalnız `kod` satırları (başlık korunur)."""
        sayfa, m = sablon_matrisi(no)
        return tablo(sayfa, [m[0]] + [r for r in m[1:] if r[0] == kod])

    alim = lambda m: tablo("TBLDTLRESULT", m)  # noqa: E731
    ALIM = [("A1", KASIM, "99.10.001", 12000, "KG", 19.2, 230400, 1200, 300), ("A1", KASIM, "99.11.001", 800, "KG", 4.2, 3360, None, None),
            ("A1", KASIM, "99.11.003", 50, "KG", 92.02, 4601, 50, None), ("A1", KASIM, "99.20.001", 30000, "AD", 6.9, 207000, 900, None),
            ("A1", KASIM, "99.20.003", 30000, "AD", 2.3, 69000, None, None)]
    AM = alim_matrisi(ALIM)
    SA_SAYFA, SA = sablon_matrisi("01")          # satın alma fiyat listesi: başlık 0. satırda
    SAYIM_SAYFA, SAYIM = sablon_matrisi("13")    # sayım: başlık 1. satırda (0. satır serbest)
    AGAC_SAYFA, AGAC = sablon_matrisi("09")      # Canias ürün ağacı dökümü: başlık 0. satırda
    FIYAT = sutun_no(SA, 0, "Bütçe Birim Fiyatları")

    g: dict[str, dict[str, bytes]] = {
        # ------------------------------------------------------------ 1. Temiz dosyalar: tanınır, sayım tutar, yüklenir
        "1-temiz-sablonlar": {
            "101-satin-alma-fiyat-listesi": sablon("01"), "102-urun-recetesi": sablon("05"), "103-uretim-adetleri": sablon("03"),
            "104-gider-dagitim": sablon("04"), "105-malzeme-fiyat-listesi": sablon("02"),
            # şablon örneklerinde reçetesi olmayan ürünler de var (99.03.002 / 003): temiz sette yalnız kartı açılan ürün (99.03.001) kalır;
            # özgün hâlleri 4. grupta "kartı olmayan ürün" senaryosudur
            "106-stokta-kalan": yalniz("06"), "107-satis-gecmisi": yalniz("07"), "108-liste-fiyatlari": yalniz("08"),
            "109-canias-urun-agaci-dokumu": sablon("09"),
            "110-smm-alim-satis": sablon("10"), "111-smm-iadeler": sablon("11"), "112-smm-uretim": sablon("12"),
            "113-smm-sayim": sablon("13"), "114-smm-sahit-numune": sablon("14"), "115-smm-gider-mizani": sablon("15"),
            "116-smm-stok-mizani": sablon("16"),
        },
        "2-temiz-canias-raporlari": {
            "201-canias-alimlar-detay": alim(AM),
            # masraf sütunu uygulamada BİRİM BAŞINA TL sayılır (doğrulanmalı): 12.000 × 0,10 = 1.200 TL
            "202-canias-alimlar-ozet": alim_ozet([("99.10.001", 12000, "KG", 19.2, "TL", 19.2, 0.1), ("99.11.003", 50, "KG", 2.15, "USD", 92.02, 1),
                                                  ("99.20.001", 30000, "AD", 6.9, "TL", 6.9, 0.03)]),
            "203-canias-satis-raporu": satis_raporu([("F01", KASIM, "99.10.001", 500), ("F01", KASIM, "99.11.003", 5)]),
            "204-canias-stok-detay": stok_detay([("D1", "99.10.001", "P1", 1500), ("D2", "99.10.001", "P2", 600), ("D1", "99.11.003", "P1", 18),
                                                 ("D1", "99.20.001", "P1", 9500)]),
            "205-canias-stok-ozet": stok_ozet([("99.10.001", "KG", 2100), ("99.11.003", "KG", 18), ("99.20.001", "AD", 9500)]),
            "206-canias-urun-agaci-raporu": finallist([]),
            "207-canias-toplu-recete": _t(satirlar=T_AGAC),
        },
        # ------------------------------------------------------------ 3. Sütun farkları
        "3-sutun-farklari": {
            # sütunlar başka sırada: adla bulunur, sonuç 201 ile aynı olmalı
            "301-alim-sutun-sirasi-karisik": alim(sirala(AM, 0, ["Malzeme", "Miktar", "Toplam Net(TL)", "Belge Tarihi", "Gelen Fatura Tipi"])),
            # fazladan iki sütun: yükleme engellenmez
            "302-alim-fazla-sutunlar": alim(sutun_ekle(sutun_ekle(AM, 0, "Onaylayan", "Uydurma Kişi"), 0, "İç Not", "kontrol edildi")),
            # isteğe bağlı masraf sütunları yok
            "303-alim-masraf-sutunlari-yok": alim(sutun_sil(AM, 0, "Toplam Masraf(TL)", "Diğer Masraflar(TL)")),
            # zorunlu sütun yok
            "304-alim-miktar-sutunu-yok": alim(sutun_sil(AM, 0, "Miktar")),
            "305-alim-malzeme-kodu-sutunu-yok": alim(sutun_sil(AM, 0, "Malzeme")),
            # başlık adları farklı: uygulama tahmin eder, onay ister
            "306-fiyat-listesi-baslik-adlari-farkli": tablo("Liste", adlandir(SA, 0, {
                "Malzeme": "Stok Kodu", "Açıklama": "Tanım", "Para Birimi": "Döviz", "Bütçe Birim Fiyatları": "Birim Fiyat"})),
            "307-fiyat-listesi-para-birimi-yok": tablo(SA_SAYFA, sutun_sil(SA, 0, "Para Birimi")),
            "308-fiyat-listesi-fiyat-sutunu-yok": tablo(SA_SAYFA, sutun_sil(SA, 0, "Bütçe Birim Fiyatları", "Revize Bütçe Birim Fiyatı")),
            # iki sayı sütunu, hiçbir bilinen ada benzemiyor: kullanıcı "Sütunları eşle" ile gösterir
            "309-fiyat-listesi-belirsiz-iki-fiyat": tablo("Liste", [
                ["Stk", "Tanım", "Dvz", "Liste", "Net"], ["99.10.001", "Test Taze Hıyar", "TL", 20, 18.5], ["99.11.001", "Test Tuz", "TL", 5, 4.2],
                ["99.11.003", "Test Sitrik Asit", "USD", 2.5, 2.1], ["99.20.001", "Test Kavanoz 370 ml", "TL", 7, 6.4]]),
            # hafif farklı adlar: bilinen adlara benziyor
            "311-fiyat-listesi-benzer-baslik-adlari": tablo("S.ALMA BF", adlandir(SA, 0, {
                "Malzeme": "Malzeme Kodu", "Açıklama": "Malzeme Adı", "Bütçe Birim Fiyatları": "Birim Fiyat"})),
            "310-sayim-baslik-adlari-farkli": tablo("Sayfa1", adlandir(SAYIM, 1, {"StokKartıKodu": "Kod", "StokKartıAdı": "Ad", "Sayım Miktarı": "Sayılan"})),
        },
        # ------------------------------------------------------------ 4. Satır sorunları
        "4-satir-sorunlari": {
            "401-alim-donem-disi-ve-hizmet": alim(alim_matrisi(ALIM + [("A1", EKIM, "99.10.001", 100, "KG", 19, 1900, None, None),
                                                                       ("A1", KASIM, "H.NAK", 1, "AD", 5000, 5000, None, None)])),
            "402-alim-ayni-malzeme-uc-alis": alim(alim_matrisi([
                ("A1", _seri(date(2026, 11, 3)), "99.10.001", 4000, "KG", 18.0, 72000, None, None),
                ("A1", _seri(date(2026, 11, 14)), "99.10.001", 5000, "KG", 19.5, 97500, None, None),
                ("A1", _seri(date(2026, 11, 25)), "99.10.001", 3000, "KG", 21.0, 63000, None, None),
                ("A1", KASIM, "99.11.001", 800, "KG", 4.2, 3360, None, None)])),
            "403-alim-bozuk-miktar-ve-tutar": alim(degistir(degistir(AM, 2, 8, "abc"), 4, 13, "x")),
            "404-alim-kodu-bos-satir": alim(degistir(AM, 3, 6, None)),
            "405-stok-ozet-okunamayan-ve-genel-toplam": stok_ozet([("99.10.001", "KG", 2100), ("99.11.003", "KG", "abc"), ("99.99.999", "KG", 0)],
                                                                 genel_toplam=2100),
            "406-satis-eksi-donem-disi-kalemsiz": satis_raporu([("F01", KASIM, "99.10.001", 500), ("F01", EKIM, "99.10.001", 40),
                                                                ("F01", KASIM, "99.11.003", -5), ("F01", KASIM, "ZZZ-9", 1)]),
            "407-gider-mizani-alt-hesap-yinelenen": _mizan([("710", 10), ("720", 2000), ("720.01", 5), ("730", 3000), ("720", 7), ("740", "x"),
                                                            (None, 5015)]),
            "408-recete-dokumu-kodu-bos-ve-okunamayan": _tblresult(TBL),
            "409-urun-agaci-raporu-bozuk-seviye": finallist([BOZUK_SEVIYE]),
            "410-uretim-adetleri-yinelenen-ve-kodsuz": fiyat_kitabi(URETIM_BASLIK, URETIM),
            "411-fiyat-listesi-bozuk-fiyat-ve-yinelenen": tablo(SA_SAYFA, SA + [
                ["99.30.001", "Test Bozuk Fiyat", "0017-Yardımcı Malzeme", "KG", "TL", "abc", "S"],
                ["99.11.001", "Test Tuz", "0017-Yardımcı Malzeme", "KG", "TL", 4.9, "S"],
                [None, "Ara toplam", None, None, None, 36.1, None],
                ["99.30.002", "Test Eksi Fiyat", "0017-Yardımcı Malzeme", "KG", "TL", -3, "S"]]),
            # ürün kartı olmayan kodlar (99.03.002 / 003): tek hatalı satırda dosyanın tamamı reddedilir
            "412-stokta-kalan-karti-olmayan-urun": sablon("06"), "413-satis-gecmisi-karti-olmayan-urun": sablon("07"),
            "414-liste-fiyatlari-karti-olmayan-urun": sablon("08"),
        },
        # ------------------------------------------------------------ 5. Biçim sorunları
        "5-bicim-sorunlari": {
            "501-fiyat-listesi-sayilar-metin": tablo(SA_SAYFA, [r if i == 0 else [f"{v:.2f}".replace(".", ",") if j == FIYAT and v is not None else v
                                                                                 for j, v in enumerate(r)] for i, r in enumerate(SA)]),
            "502-fiyat-listesi-binlik-ayracli-metin": tablo(SA_SAYFA, SA + [["99.30.003", "Test Pahalı Katkı", "0017-Yardımcı Malzeme", "KG", "TL",
                                                                            "1.234,56", "S"]]),
            "503-alim-tarihler-metin": alim([r if i == 0 else [("12.11.2026" if j in (5, 25) else v) for j, v in enumerate(r)]
                                             for i, r in enumerate(AM)]),
            "504-fiyat-listesi-baslik-4-satirda": tablo(SA_SAYFA, [["UYDURMA GIDA A.Ş."], ["Satın alma fiyat listesi · Kasım 2026"], []] + SA),
            "505-fiyat-listesi-bos-satirli": tablo(SA_SAYFA, [x for r in SA for x in (r, [])]),
            "506-fiyat-listesi-ikinci-sayfada": tablo(SA_SAYFA, SA, [("Kapak", [["Bu kitabın ilk sayfası yalnız açıklamadır."], ["Liste ikinci sayfada."]])],
                                                      once=True),
            "507-fiyat-listesi-yalniz-baslik": tablo(SA_SAYFA, SA[:1]),
            "508-bombos-kitap": tablo("Sayfa1", []),
            "509-fiyat-listesi-sondaki-toplam-satiri": tablo(SA_SAYFA, SA + [["TOPLAM", None, None, None, None, sum(r[FIYAT] for r in SA[1:]), None]]),
        },
        # ------------------------------------------------------------ 6. Tanınmayan dosyalar
        "6-taninmayan": {
            "601-personel-listesi": tablo("Personel", [["Sicil", "Ad Soyad", "Bölüm", "İşe Giriş"], [1001, "Uydurma Kişi Bir", "Dolum", "01.03.2020"],
                                                       [1002, "Uydurma Kişi İki", "Depo", "15.07.2022"]]),
            "602-banka-ekstresi": tablo("Ekstre", [["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"], ["01.11.2026", "Devir", None, None, 150000],
                                                   ["03.11.2026", "Uydurma Tedarik ödeme", 42000, None, 108000],
                                                   ["05.11.2026", "Uydurma Market tahsilat", None, 61500, 169500]]),
            "603-smm-kitabi-iskeleti": tablo("DBS", [["x"]], [(a, [["x"]]) for a in ("HM-YM ALIŞ SATIŞ", "DSS", "TABLO")]),
            "604-notlar-serbest-metin": tablo("Notlar", [["Kasım kapanışı için yapılacaklar"], ["1) Sayım dosyası istenecek"], ["2) Mizan kontrol"]]),
        },
        # ------------------------------------------------------------ 7. Tekrar ve düzeltme (101 yüklendikten SONRA)
        "7-tekrar-ve-duzeltme": {
            # 101'in düzeltilmiş hâli: hıyar 18,50 → 21,00; tuz aynı; yeni malzeme 99.20.005
            "701-satin-alma-fiyat-listesi-duzeltilmis": tablo(SA_SAYFA, degistir(SA, 1, FIYAT, 21.0) + [
                ["99.20.005", "Test Etiket 370 ml", "0008-Ambalaj Malzeme", "AD", "TL", 0.85, "S"]]),
            # 201'in düzeltilmiş hâli: hıyar miktarı 12.000 → 12.500
            "702-canias-alimlar-detay-duzeltilmis": alim(alim_matrisi([("A1", KASIM, "99.10.001", 12500, "KG", 19.2, 240000, 1200, 300)] + ALIM[1:])),
        },
        # ------------------------------------------------------------ 8. Reçete
        "8-recete": {
            # ara mamulün (01.99.001) kendi ağacı dosyada yok: 02.99.001 onu kullanıyor ama içi boş
            "801-urun-agaci-ara-mamul-agaci-eksik": tablo(AGAC_SAYFA, [r for r in AGAC if len(r) < 2 or r[1] != "01.99.001"]),
            # bileşen miktarı okunamıyor
            "802-urun-agaci-miktar-okunamiyor": tablo(AGAC_SAYFA, degistir(AGAC, 2, 7, "yok")),
        },
    }
    csv = "\r\n".join(";".join("" if v is None else (f"{v:.2f}".replace(".", ",") if isinstance(v, float) else str(v)) for v in r) for r in SA)
    ham = {"5-bicim-sorunlari": {"510-fiyat-listesi-noktali-virgullu.csv": ("\ufeff" + csv + "\r\n").encode("utf-8")}}

    dizin = HEDEF / "dosyalar"
    if dizin.exists():
        for p in dizin.rglob("*"):
            if p.is_file():
                p.unlink()
    adet = 0
    for grup, dosyalar in g.items():
        (dizin / grup).mkdir(parents=True, exist_ok=True)
        for ad, icerik in dosyalar.items():
            (dizin / grup / f"{ad}{UZANTI}").write_bytes(icerik)
            adet += 1
    for grup, dosyalar in ham.items():
        for ad, icerik in dosyalar.items():
            (dizin / grup / ad).write_bytes(icerik)
            adet += 1
    print(f"hazir: {adet} dosya ->", dizin)

    db = HEDEF / "deneme.db"
    if "--db-sifirla" in sys.argv or not db.exists():
        for ek in ("", "-shm", "-wal"):
            p = Path(str(db) + ek)
            if p.exists():
                p.unlink()
        from backend import tohum
        from backend.depo import modeller as m
        from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi
        from backend.servisler import import_servisi as imp
        engine = motor_olustur(f"sqlite:///{db.as_posix()}")
        Base.metadata.create_all(engine)
        with oturum_fabrikasi(engine)() as s:
            tohum.parametreleri_tohumla(s)
            s.add(m.SmmDonem(yil=2026, ay=11, olusturan="test"))
            sz = imp.sezon_getir_veya_olustur(s, "2026-2027")
            s.add(m.Senaryo(sezon_id=sz.id, tur="fiyat_calismasi", ad="Kullanıcı testi", olusturan="test"))
            s.commit()
        engine.dispose()
        print("veritabani sifirlandi:", db)
    else:
        print("veritabani korundu (sifirlamak icin --db-sifirla):", db)


if __name__ == "__main__":
    main()
