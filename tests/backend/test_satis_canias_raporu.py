"""Satış geçmişi yüklemesi: Canias "Satış Raporu" (IASSALHEADLIST) dökümü olduğu gibi kabul edilir.

Tüm veri UYDURMADIR (kodlar, müşteri adları, fiyatlar). Gerçek rapor kullanılmaz.
"""
from datetime import datetime
from decimal import Decimal as D_
from io import BytesIO

from openpyxl import Workbook

from backend.depo import modeller as m
from backend.servisler import satis_okuyucu
from tests.backend.test_api import istemci  # noqa: F401

A = "/api/v1/satis-gecmisi"

CANIAS_BASLIKLARI = [
    "Malzeme", "Malzeme Açıklaması", "Müşteri", "Müşteri Adı", "Posta Kodu", "Başlangıç Tarihi", "Satış Departmanı", "Satış Belge Tipi",
    "Sal. Bel. Num.", "Kalem Num.", "Miktar", "Miktar Br.", "2. Br. Miktarı", "2.Miktar Br.", "Açık Miktar", "Satış Fiyatı", "Fiyat Faktörü",
    "Brüt Değer", "Alt Toplam", "KDV Değeri", "Genel Toplam", "P. Br.", "Seçili Kur Fiyatı", "Seçili Kur Neti", "F. P. Br.",
    "Seçili Kur İnd.li Neti", "Seçili Kur KDVsi", "Genel Toplam", "Fatura Alıcısı", "Fatura Alıcı Adı", "Fatura Alıcısı Num.", "Mal Alıcı",
    "Hes. Maliyet Miktarı 1", "Kâr / Zarar Miktarı 1", "Kâr oranı 1", "Hes. Maliyet Miktarı 2", "Kâr / Zarar Miktarı 2", "Kâr oranı 2",
    "Hes. Maliyet Miktarı 3", "Kâr / Zarar Miktarı 3", "Kâr oranı 3", "Satış Kalem Tipi", "Mal Alıcı Adı", "Mal Alıcısı Num.",
    "Satın Alma Bilgisi", "Seçenek Açıklaması", "Müşteri Sipariş Numarası", "Açıklama", "Ülke", "Malzeme Markası",
]
assert len(CANIAS_BASLIKLARI) == 50

URUN_A, URUN_B = "03.045.007.002.00301", "03.045.007.002.00302"
GIZLI_AD = "Uydurma Gida Ticaret Ltd"      # Müşteri Adı / Fatura Alıcı Adı / Mal Alıcı Adı: hiçbir yerde saklanmamalı
GIZLI_POSTA = "99999"


def _satir(malzeme, musteri, tarih, belge, miktar, fiyat, faktor, pb, departman="002", ulke="Australia"):
    d = dict.fromkeys(range(50))
    d.update({0: malzeme, 1: "UYDURMA URUN 370 CC", 2: musteri, 3: GIZLI_AD, 4: GIZLI_POSTA, 5: tarih, 6: departman, 7: belge, 8: "SB000001",
              9: 10, 10: miktar, 11: "AD", 15: fiyat, 16: faktor, 20: 111.11, 21: pb, 22: 96.05, 27: 222.22, 28: "M00999", 29: GIZLI_AD,
              42: GIZLI_AD, 48: ulke, 49: "Berrak"})
    return [d[i] for i in range(50)]


TL_F01 = _satir(URUN_A, "M00101", 46317, "F01", 100, 25.5, 1, "TL", departman="001", ulke="Turkey")          # seri tarih 22.10.2026
USD_F21 = _satir(URUN_B, "M00149", datetime(2026, 10, 23), "F21", 3786, 1.94, 1, "USD")                      # datetime hücresi
EUR_FAKTOR_100 = _satir(URUN_A, "M00149", 46318, "F21", 500, 194, 100, "EUR")                               # 194 / 100 = 1.94
F08 = _satir(URUN_B, "M00101", 46319, "F08", 10, 0, None, "TL", departman="001")                            # faktör boş -> 1
PLT = _satir("PLT-0001", "M00149", 46317, "F21", 2, 15, 1, "USD")                                            # ürün kartı yok
EKSI = _satir(URUN_A, "M00101", 46320, "F01", -50, 25.5, 1, "TL", departman="001")                          # iade olabilir


def _kitap(satirlar, basliklar=CANIAS_BASLIKLARI) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "IASSALHEADLIST"
    ws.append(list(basliklar))
    for s in satirlar:
        ws.append(s)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _urunler(c):
    for kod in (URUN_A, URUN_B):
        r = c.put(f"/api/v1/urunler/{kod}", json={"ad": f"Test {kod}", "ambalaj_hacmi": "370", "hat": "Niko", "taze_tursu_sinifi": "Turşu/Turşu",
                                                   "suzme_kg": "0.18"})
        assert r.status_code == 200, r.text


def _gonder(c, uc, icerik, ad="satis-raporu.xlsx"):
    return c.post(f"{A}/{uc}", files={"dosya": (ad, icerik)}, headers={"X-Kullanici": "esma"})


def _tum_veritabani_metni(oturum) -> str:
    oturum.flush()
    return "\n".join(oturum.connection().connection.driver_connection.iterdump())


# ---------------------------------------------------------------- okuyucu
def test_okuyucu_canias_duzenini_tanir_ve_esler():
    satirlar = satis_okuyucu.oku(_kitap([TL_F01, USD_F21, EUR_FAKTOR_100, F08, PLT, EKSI]), "Satis Raporu.xlsx")
    assert [r["satir_no"] for r in satirlar] == [2, 3, 4, 5, 6, 7]
    a, b, c, d, e, f = satirlar
    assert (a["urun_kodu"], a["musteri"], a["tarih"].isoformat(), a["fiyat"], a["para_birimi"], a["adet"], a["belge_tipi"]) == \
        (URUN_A, "M00101", "2026-10-22", D_("25.5"), "TL", D_("100"), "F01")
    assert (b["tarih"].isoformat(), b["fiyat"], b["para_birimi"], b["adet"], b["belge_tipi"]) == ("2026-10-23", D_("1.94"), "USD", D_("3786"), "F21")
    assert (c["fiyat"], c["para_birimi"], c["tarih"].isoformat()) == (D_("1.94"), "EUR", "2026-10-23")
    assert isinstance(c["fiyat"], D_)
    assert (d["belge_tipi"], d["fiyat"]) == ("F08", D_("0"))
    assert e["urun_kodu"] == "PLT-0001" and e["hatalar"] == []      # ürün eşleşmesi serviste denetlenir
    assert f["iade"] is True and f["hatalar"] == []   # eksi miktar hata değil; serviste atlanır
    assert all(r["kaynak"] == "canias" for r in satirlar)
    for r in satirlar:   # KVKK veri en azı: yalnız eşlenen alanlar; ad/posta kodu/ülke okunmaz
        assert set(r) == {"satir_no", "urun_kodu", "musteri", "tarih", "fiyat", "para_birimi", "adet", "belge_tipi", "kaynak", "iade", "hatalar"}
        assert GIZLI_AD not in repr(r) and GIZLI_POSTA not in repr(r)


def test_okuyucu_iki_genel_toplam_ve_sablon_duzeni_ayri():
    assert satis_okuyucu.canias_mi(CANIAS_BASLIKLARI)
    assert not satis_okuyucu.canias_mi(list(satis_okuyucu.BASLIKLAR))
    # iki "Genel Toplam" başlığı ve "Müşteri"/"Müşteri Adı" yan yana: müşteri KODU sütunu seçilir
    assert satis_okuyucu._canias_sutunlari(CANIAS_BASLIKLARI)["musteri"] == 2


def test_okuyucu_canias_eksik_zorunlu_sutun():
    basliklar = [b if b != "Miktar" else "Miktar X" for b in CANIAS_BASLIKLARI]
    try:
        satis_okuyucu.oku(_kitap([TL_F01], basliklar), "a.xlsx")
    except Exception as h:   # DogrulamaHatasi
        assert "Miktar" in str(h) and h.alanlar["eksik_sutunlar"] == ["Miktar"]
    else:
        raise AssertionError("eksik sütun reddedilmeliydi")


def test_okuyucu_canias_csv_seri_tarih_metin():
    baslik = ";".join(CANIAS_BASLIKLARI)
    hucre = ["" if v is None else str(v) for v in TL_F01]
    satirlar = satis_okuyucu.oku((baslik + "\n" + ";".join(hucre) + "\n").encode("utf-8"), "rapor.csv")
    assert satirlar[0]["tarih"].isoformat() == "2026-10-22" and satirlar[0]["fiyat"] == D_("25.5")


def test_okuyucu_tarih_bicimleri():
    t = satis_okuyucu._canias_tarih
    assert t(46317).isoformat() == "2026-10-22"
    assert t(46317.0).isoformat() == "2026-10-22"
    assert t(datetime(2026, 1, 2, 0, 0)).isoformat() == "2026-01-02"
    assert t("02.01.2026").isoformat() == "2026-01-02" and t("2026-01-02").isoformat() == "2026-01-02"
    assert t(46317.5) is None and t(-1) is None and t("abc") is None and t(None) is None


# ---------------------------------------------------------------- API
def test_onizle_belge_tipi_sayilari_uyari_ve_urunsuz(istemci, oturum):
    c = istemci; _urunler(c)
    r = _gonder(c, "onizle", _kitap([TL_F01, USD_F21, EUR_FAKTOR_100, F08, PLT, EKSI]))
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["okunan"] == 6
    assert o["belge_tipleri"] == {"F01": 2, "F08": 1, "F21": 3}
    assert o["urunle_eslesmeyen"] == 1
    assert o["hatalar"] == []   # PLT (kartsız) ve eksi miktar (iade) satırları hata değil, atlanır
    assert o["eklenecek"] == 4
    uyarilar = " | ".join(o["ozet"]["uyarilar"])
    assert "Canias Satış Raporu düzeni tanındı: F01: 2 satır, F08: 1 satır, F21: 3 satır." in uyarilar
    dogrula = [u for u in o["ozet"]["uyarilar"] if "belge tipindeki" in u]
    assert len(dogrula) == 1 and "F08" in dogrula[0] and "doğrulanmalı" in dogrula[0] and "F01" not in dogrula[0] and "F21" not in dogrula[0]
    assert "1 satırda miktar eksi (iade olabilir — doğrulanmalı); bu satırlar atlanır" in uyarilar
    assert "1 satır (1 farklı kod) ürün kartıyla eşleşmedi (palet, hammadde vb.); bu satırlar atlanır" in uyarilar
    assert GIZLI_AD not in r.text
    assert oturum.query(m.SatisGecmisi).count() == 0   # önizleme yazmaz


def test_eksi_miktar_ve_kartsiz_satir_atlanir_digerleri_yazilir(istemci, oturum):
    c = istemci; _urunler(c)
    r = _gonder(c, "yukle", _kitap([TL_F01, USD_F21, PLT, EKSI]))
    assert r.status_code == 200, r.text
    assert r.json()["eklenen"] == 2
    assert any("miktar eksi" in u for u in r.json()["uyarilar"])
    assert oturum.query(m.SatisGecmisi).count() == 2


def test_urun_karti_olmayan_satirlar_atlanir_digerleri_eklenir(istemci, oturum):
    """Canias raporunda palet/hammadde gibi ürün kartı olmayan kodlar yüklemeyi engellemez; atlanır ve yanıtta bildirilir."""
    c = istemci; _urunler(c)
    r = _gonder(c, "yukle", _kitap([TL_F01, USD_F21, PLT]))
    assert r.status_code == 200, r.text
    y = r.json()
    assert y["eklenen"] == 2 and y["hatalar"] == []
    assert any("ürün kartıyla eşleşmedi" in u and "atlanır" in u for u in y["uyarilar"])
    assert oturum.query(m.SatisGecmisi).count() == 2


def test_yukle_tekrar_yuklemede_ikilenmez_ve_musteri_adi_saklanmaz(istemci, oturum):
    c = istemci; _urunler(c)
    dosya = _kitap([TL_F01, USD_F21, EUR_FAKTOR_100, F08])
    r = _gonder(c, "yukle", dosya)
    assert r.status_code == 200, r.text
    y = r.json()
    assert (y["eklenen"], y["atlanan_kayitli"], y["belge_tipleri"]) == (4, 0, {"F01": 1, "F08": 1, "F21": 2})
    assert any("F08" in u and "doğrulanmalı" in u for u in y["uyarilar"])

    kayitlar = c.get(A).json()["kayitlar"]
    by = {(k["urun_kodu"], k["tarih"]): k for k in kayitlar}
    k = by[(URUN_A, "2026-10-22")]
    assert (k["musteri"], k["fiyat"], k["para_birimi"], k["adet"], k["belge_tipi"]) == ("M00101", "25.5", "TL", "100", "F01")
    assert (by[(URUN_B, "2026-10-23")]["fiyat"], by[(URUN_B, "2026-10-23")]["para_birimi"]) == ("1.94", "USD")
    assert (by[(URUN_A, "2026-10-23")]["fiyat"], by[(URUN_A, "2026-10-23")]["belge_tipi"]) == ("1.94", "F21")
    assert by[(URUN_B, "2026-10-24")]["belge_tipi"] == "F08"

    r2 = _gonder(c, "yukle", dosya)
    assert r2.status_code == 200 and (r2.json()["eklenen"], r2.json()["atlanan_kayitli"]) == (0, 4)
    assert oturum.query(m.SatisGecmisi).count() == 4
    o = _gonder(c, "onizle", dosya).json()
    assert (o["eklenecek"], o["kayitli"]) == (0, 4)

    # KVKK: müşteri adı, posta kodu, ülke hiçbir tabloda (satış, değişiklik günlüğü, yükleme yedeği) yok
    dokum = _tum_veritabani_metni(oturum)
    assert GIZLI_AD not in dokum and "Australia" not in dokum and "UYDURMA URUN" not in dokum
    assert "M00101" in dokum   # müşteri KODU saklanır


def test_sablon_yuklemesi_degismedi(istemci, oturum):
    """Şablon düzeni: yanıtta belge_tipleri/uyarilar yok, satırda belge_tipi boş."""
    c = istemci; _urunler(c)
    csv = f"urun_kodu;musteri;tarih;fiyat;para_birimi;adet\n{URUN_A};X;2025-01-01;1,5;TL;3\n".encode("utf-8")
    r = c.post(f"{A}/yukle", files={"dosya": ("s.csv", csv)}, headers={"X-Kullanici": "esma"})
    assert r.json() == {"eklenen": 1, "hatalar": [], "atlanan_kayitli": 0}
    o = c.post(f"{A}/onizle", files={"dosya": ("s.csv", csv)}).json()
    assert "belge_tipleri" not in o and "urunle_eslesmeyen" not in o
    assert c.get(A).json()["kayitlar"][0]["belge_tipi"] is None


def test_buyuk_canias_raporu_bellek_ve_toplu_yazma(istemci, oturum):
    """Ölçek denetimi (hızlı sürüm): 3.000 satırlık 50 sütunlu Canias kitabı. Okuma tepe belleği satır başına ~1 KB'ı aşmaz
    (100.000 satır ≈ 100 MB üst sınır); yazma tek flush ile yapılır. 100.000 satırlık tam ölçüm rapordadır (30.11.2026).
    CSV ile 100.000 satır sınırı: test_faz5_satis.py::test_en_fazla_satir_siniri."""
    import tracemalloc
    c = istemci; _urunler(c)
    n = 3000
    satirlar = []
    for i in range(n):
        s = list(USD_F21)
        s[2] = f"M{i % 500:05d}"
        s[5] = 46000 + i % 365
        s[10] = 1 + i % 997
        satirlar.append(s)
    dosya = _kitap(satirlar)
    tracemalloc.start()
    okunan = satis_okuyucu.oku(dosya, "buyuk.xlsx")
    _, tepe = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(okunan) == n
    assert tepe < n * 1024 + 10 * 1024 * 1024, tepe
    r = _gonder(c, "yukle", dosya)
    assert r.status_code == 200 and r.json()["eklenen"] == n, r.text[:300]
    assert oturum.query(m.SatisGecmisi).count() == n
