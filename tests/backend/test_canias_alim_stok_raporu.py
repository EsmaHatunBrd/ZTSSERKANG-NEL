"""Fiyat Çalışması: Canias "Alımlar Detay" (Fiyat listesi yükle) ve "Stok Raporu Detay" (Veri Aktar › Stokta kalan) olduğu gibi yüklenir.

Tüm veri UYDURMADIR (kodlar, tedarikçi adları, fiyatlar, depolar). Gerçek rapor kullanılmaz.
"""
from datetime import date
from decimal import Decimal as D_
from io import BytesIO

from openpyxl import Workbook, load_workbook
from sqlalchemy import select

from backend.depo import modeller as m
from backend.servisler import canias_rapor_okuyucu as cr, fiyat_servisi
from tests.backend.test_api import _kur, _senaryo, istemci  # noqa: F401

API = "/api/v1"
H = {"X-Kullanici": "esma"}
FL = "import/fiyat-listesi"
SD = "aktarim/stok-devri"

ALIM_BASLIKLARI = [
    "Gelen Fatura Tipi", "Satınalma Fatura No", "Satınalma Fatura Kalemi", "Tedarikçi Num.", "Tedarikçi Adı", "Belge Tarihi", "Malzeme",
    "Malzeme Açıklaması", "Miktar", "Miktar Br.", "Satın Alma Fiyatı", "Satın Alma Para Birimi", "Satın Alma Fiyatı(TL)", "Toplam Net(TL)",
    "Toplam Masraf(TL)", "Diğer Masraflar(TL)", "Satınalma Sip. Tipi", "Sipariş Miktarı", "Satınalma Sip. No", "Satınalma Sip. Kalemi",
    "Sipariş Fiyatı", "Sipariş Para Birimi", "Sipariş Fiyatı(TL)", "Harici Fatura Tip/Seri", "Harici Fatura No", "Gönderim Tarihi",
    "Ödeme Koşulu",
]
assert len(ALIM_BASLIKLARI) == 27
GIZLI_TEDARIKCI = "Uydurma Tarim Urunleri Ltd"     # hiçbir yerde saklanmamalı
GIZLI_TEDARIKCI_NO = "T99991"

STOK_BASLIKLARI = ["Tesis", "Depo", "St.Yeri", "Ö.St.Tipi", "Malzeme", "Malzeme Açıklaması", "Parti No", "Toplam Stok", "Stok Birimi",
                   "2.Toplam Stok", "Sanal rezervasyon", "2.Miktar Br.", "Malzeme Tipi", "Mlz.Grb.", "Seçenek Açıklaması", "Rapor PB.",
                   "Para Birimi"]
assert len(STOK_BASLIKLARI) == 17

KAVANOZ, TUZ, ETIKET, KAPAK = "20.30.000.000.0001", "10.001.001.00101", "84.001.025.000.00", "20.30.000.000.0002"
URUN_A, URUN_B, URUN_C = "03.045.007.002.00301", "03.045.007.002.00302", "03.045.007.002.00303"


def _alim(kod, tarih, miktar, fiyat, para, tip="A1", masraf=0):
    d = dict.fromkeys(range(27))
    d.update({0: tip, 1: "SF000001", 2: 10, 3: GIZLI_TEDARIKCI_NO, 4: GIZLI_TEDARIKCI, 5: tarih, 6: kod, 7: "UYDURMA MALZEME", 8: miktar,
              9: "AD", 10: fiyat, 11: para, 12: 999.99, 13: 12345.67, 14: masraf, 15: masraf, 18: "SS0001", 26: "30 GÜN"})
    return [d[i] for i in range(27)]


def _stok(kod, depo, miktar, rapor_pb, birim="AD", para="TL"):
    d = dict.fromkeys(range(17))
    d.update({0: "01", 1: depo, 2: "A", 4: kod, 5: "UYDURMA URUN", 6: "P1", 7: miktar, 8: birim, 12: "MAMUL", 15: rapor_pb, 16: para})
    return [d[i] for i in range(17)]


def _kitap(sayfa, basliklar, satirlar, ust=None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    if ust:
        ws.append(ust)
    ws.append(list(basliklar))
    for r in satirlar:
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _alimlar(satirlar) -> bytes:
    return _kitap("TBLDTLRESULT", ALIM_BASLIKLARI, satirlar)


def _stoklar(satirlar) -> bytes:
    return _kitap("IASINVITEMLIST", STOK_BASLIKLARI, satirlar)


def _yolla(c, yol, icerik, ad="Alimlar Detay.xlsx", **alan):
    return c.post(f"{API}/{yol}", files={"dosya": (ad, icerik)}, data={k: str(v) for k, v in alan.items()}, headers=H)


def _malzeme(c, oturum, sid, kod, fiyat, para="TL", kaynak="import"):
    assert c.post(f"{API}/malzemeler", json={"kod": kod, "ad": kod, "tip": "t", "birim": "AD", "para_birimi": para, "zs": "S"},
                  headers=H).status_code in (200, 201)
    fiyat_servisi.fiyat_ekle(oturum, sid, kod, D_(fiyat), date(2026, 6, 1), "tohum", kaynak=kaynak, para_birimi=para)
    oturum.flush()


def _gecerli(oturum, sid, kod):
    return fiyat_servisi.gecerli_fiyatlar(oturum, sid, date(2026, 12, 1))[kod]


def _okunan_alimlar(satirlar):
    wb = load_workbook(BytesIO(_alimlar(satirlar)), data_only=True)
    r = cr.rapor_bul(wb)
    assert r is not None and r.tur == "alimlar_detay"
    return cr.alimlar_oku(r)


def _tum_veritabani_metni(oturum) -> str:
    oturum.flush()
    return "\n".join(oturum.connection().connection.driver_connection.iterdump())


# ---------------------------------------------------------------- Alımlar Detay okuyucu
def test_excel_seri_tarih():
    assert cr.tarih_cevir(46175) == date(2026, 6, 2)
    assert cr.tarih_cevir("02.06.2026") == date(2026, 6, 2) and cr.tarih_cevir(None) is None


def test_son_tarih_secilir_ayni_gun_ayni_para_agirlikli_ortalama():
    g = _okunan_alimlar([
        _alim(KAVANOZ, 46170, 1000, 5, "TL"),
        _alim(KAVANOZ, 46175, 300, 6, "TL"),           # son gün, iki satır: (300×6 + 100×7) / 400 = 6,25
        _alim(KAVANOZ, 46175, 100, 7, "TL"),
        _alim(KAVANOZ, 46160, 50, 99, "TL"),           # daha eski, sonra gelen satır: seçilmez
        _alim(TUZ, 46175, 10, "2,5", "TL"),            # metin sayı
    ])
    k = g["fiyatlar"][KAVANOZ]
    assert k["fiyat"] == D_("6.250000") and k["para"] == "TL" and k["belge_tarihi"] == date(2026, 6, 2)
    assert k["yontem"] == "agirlikli_ortalama" and k["satir_sayisi"] == 2
    assert g["fiyatlar"][TUZ]["fiyat"] == D_("2.5") and g["fiyatlar"][TUZ]["yontem"] == "tek"
    assert g["okunan"] == 5 and not g["sorunlu"]


def test_ayni_gun_farkli_para_en_buyuk_miktar_ve_uyari():
    g = _okunan_alimlar([_alim(ETIKET, 46175, 100, D_("0.12"), "USD"), _alim(ETIKET, 46175, 500, D_("0.11"), "EUR"),
                         _alim(KAPAK, 46175, 20, 1.5, "EUR")])
    e = g["fiyatlar"][ETIKET]
    assert (e["fiyat"], e["para"], e["yontem"]) == (D_("0.11"), "EUR", "en_buyuk_miktar")
    assert g["farkli_para"] == [ETIKET] and any(ETIKET in u and "EUR, USD" in u for u in g["uyarilar"])
    assert g["fiyatlar"][KAPAK]["para"] == "EUR"


def test_fatura_tipleri_sayilir_sifir_fiyat_atlanir_suzme_yok():
    g = _okunan_alimlar([
        _alim(KAVANOZ, 46170, 100, 5, "TL"),
        _alim(KAVANOZ, 46175, 100, 0, "TL", tip="MT1"),   # masraf faturası: fiyat 0 -> seçime katılmaz
        _alim(TUZ, 46175, 1, -3, "TL", tip="D1"),         # eksi fiyat -> atlanır
        _alim(TUZ, 46174, 10, 4, "TL", tip="A7"),
        _alim(KAPAK, 46175, 5, 2, "TL", tip="MT1"),       # MT1 süzülmez: fiyatı pozitifse alınır
    ])
    assert g["tipler"] == {"A1": 1, "MT1": 2, "D1": 1, "A7": 1}
    assert g["fiyatlar"][KAVANOZ]["fiyat"] == 5 and g["fiyatlar"][TUZ]["fiyat"] == 4 and g["fiyatlar"][KAPAK]["fiyat"] == 2
    assert g["sifir_fiyat"] == 2 and any("Fiyatı 0 ya da eksi olan 2 satır" in u for u in g["uyarilar"])
    tip_notu = next(n for n in g["notlar"] if n.startswith("Gelen Fatura Tipi"))
    assert "MT1 2" in tip_notu and "doğrulanmalı" in tip_notu and "A7, D1, MT1" in tip_notu
    assert cr.NOT_SON_ALIS in g["notlar"] and cr.NOT_MASRAF in g["notlar"]


def test_bozuk_satir_sorunlu_listelenir():
    g = _okunan_alimlar([_alim(KAVANOZ, "yarın", 1, 5, "TL"), _alim(TUZ, 46175, 1, "abc", "TL"), _alim(KAPAK, 46175, 1, 2, None)])
    assert [(x["satir"], x["kod"], x["alan"]) for x in g["sorunlu"]] == [
        (2, KAVANOZ, "Belge Tarihi"), (3, TUZ, "Satın Alma Fiyatı"), (4, KAPAK, "Satın Alma Para Birimi")]
    assert g["fiyatlar"] == {}


# ---------------------------------------------------------------- Fiyat listesi yükle (API)
def test_fiyat_listesi_canias_onizle_uygula_para_birimli(istemci, oturum):
    sid = _senaryo(istemci)
    _malzeme(istemci, oturum, sid, KAVANOZ, "5")
    _malzeme(istemci, oturum, sid, ETIKET, "0.10", para="USD")
    _malzeme(istemci, oturum, sid, KAPAK, "1.40", para="EUR")
    _malzeme(istemci, oturum, sid, TUZ, "3", kaynak="elle")
    icerik = _alimlar([
        _alim(KAVANOZ, 46170, 1000, 5.5, "TL"), _alim(KAVANOZ, 46175, 200, 6, "TL"),
        _alim(ETIKET, 46175, 10000, 0.105, "USD"),
        _alim(KAPAK, 46175, 100, 1.40, "EUR"),                       # aynı fiyat: değişmez
        _alim(TUZ, 46175, 10, 4, "TL"),                              # elle girilmiş: korunur
        _alim("PLT.00004", 46175, 2, 15, "TL"),                     # kartı yok: atlanır
        _alim(KAVANOZ, 46176, 1, 0, "TL", tip="MT1"),                # 0 fiyat: son tarih olsa da seçilmez
    ])
    r = _yolla(istemci, FL, icerik, senaryo=sid, gecerlilik_basi="2026-10-01")
    assert r.status_code == 200, r.text
    g = r.json()
    assert {d["kod"]: d["yeni"] for d in g["degisen"]} == {KAVANOZ: "6", ETIKET: "0.105"}
    assert g["ayni"] == 1 and [x["kod"] for x in g["elle"]] == [TUZ] and g["yeni"] == [{"kod": "PLT.00004", "yeni": "15"}]
    c = g["canias"]
    assert c["rapor"] == "Alımlar Detay" and c["fatura_tipleri"] == {"A1": 6, "MT1": 1} and c["sifir_fiyat_atlanan"] == 1
    kav = next(x for x in c["fiyatlar"] if x["kod"] == KAVANOZ)
    assert kav == {"kod": KAVANOZ, "fiyat": "6", "para": "TL", "belge_tarihi": "2026-06-02", "satir_sayisi": 1, "yontem": "tek"}
    uy = g["ozet"]["uyarilar"]
    assert any("son alış fiyatı" in u.lower() and "doğrulanmalı" in u for u in uy)
    assert any("Masraflar" in u and "dahil edilmedi" in u for u in uy)
    assert any("malzeme kartı yok" in u for u in uy)
    assert g["ozet"]["okunan"] == 7

    r = _yolla(istemci, FL + "/uygula", icerik, senaryo=sid, gecerlilik_basi="2026-10-01", neden="Ekim alışları")
    assert r.status_code == 200, r.text
    assert sorted(r.json()["kodlar"]) == sorted([KAVANOZ, ETIKET]) and r.json()["korunan_elle"] == 1
    kav = _gecerli(oturum, sid, KAVANOZ)
    assert kav.fiyat == D_(6) and kav.para_birimi == "TL"
    et = _gecerli(oturum, sid, ETIKET)
    assert et.fiyat == D_("0.105") and et.para_birimi == "USD"
    assert _gecerli(oturum, sid, TUZ).fiyat == D_(3)
    kayit = fiyat_servisi.gecmis(oturum, sid, KAVANOZ)[0]
    assert kayit.gecerlilik_basi == date(2026, 10, 1) and "Canias Alımlar Detay, son alış 02.06.2026" in kayit.neden
    assert kayit.olusturan == "esma"

    # Tedarikçi adı / numarası hiçbir tabloda yok (KVKK, veri en azı)
    metin = _tum_veritabani_metni(oturum)
    assert GIZLI_TEDARIKCI not in metin and GIZLI_TEDARIKCI_NO not in metin

    # Geri alma aynen çalışır
    assert istemci.post(f"{API}/{FL}/son-yuklemeyi-geri-al?senaryo={sid}", headers=H).status_code == 200
    assert _gecerli(oturum, sid, KAVANOZ).fiyat == D_(5) and _gecerli(oturum, sid, ETIKET).fiyat == D_("0.10")


def test_fiyat_listesi_canias_para_birimi_degisimi_yazilir_ve_uyarilir(istemci, oturum):
    sid = _senaryo(istemci)
    _malzeme(istemci, oturum, sid, ETIKET, "0.10", para="USD")
    icerik = _alimlar([_alim(ETIKET, 46175, 100, 0.10, "EUR")])   # aynı sayı, farklı para: değişiklik
    g = _yolla(istemci, FL, icerik, senaryo=sid, gecerlilik_basi="2026-10-01").json()
    assert [d["kod"] for d in g["degisen"]] == [ETIKET] and g["buyuk_degisim"] == []
    assert any("para birimi değişiyor (USD 0.10 → EUR 0.1)" in u for u in g["ozet"]["uyarilar"])
    assert _yolla(istemci, FL + "/uygula", icerik, senaryo=sid, gecerlilik_basi="2026-10-01", neden="x").status_code == 200
    assert _gecerli(oturum, sid, ETIKET).para_birimi == "EUR"


def test_fiyat_listesi_buyuk_degisim_uyarisi_canias(istemci, oturum):
    sid = _senaryo(istemci)
    _malzeme(istemci, oturum, sid, KAVANOZ, "5")
    g = _yolla(istemci, FL, _alimlar([_alim(KAVANOZ, 46175, 1, 10, "TL")]), senaryo=sid, gecerlilik_basi="2026-10-01").json()
    assert [b["kod"] for b in g["buyuk_degisim"]] == [KAVANOZ] and any("%100" in u for u in g["ozet"]["uyarilar"])


def test_fiyat_listesine_stok_raporu_ya_da_bos_rapor(istemci, oturum):
    sid = _senaryo(istemci)
    r = _yolla(istemci, FL, _stoklar([_stok(URUN_A, "D1", 1, 2)]), senaryo=sid)
    assert r.status_code == 422 and r.json()["kod"] == "yanlis_rapor"
    r = _yolla(istemci, FL + "/uygula", _alimlar([]), senaryo=sid, gecerlilik_basi="2026-10-01", neden="x")
    assert r.status_code == 422 and r.json()["kod"] == "bos_dosya"


def test_fiyat_listesi_canias_baslik_ust_satirlarda(istemci, oturum):
    """Başlık ilk 5 satırda aranır: üstte rapor başlığı satırı olsa da tanınır."""
    sid = _senaryo(istemci)
    _malzeme(istemci, oturum, sid, KAVANOZ, "5")
    icerik = _kitap("TBLDTLRESULT", ALIM_BASLIKLARI, [_alim(KAVANOZ, 46175, 1, 6, "TL")], ust=["Alımlar Detay"])
    g = _yolla(istemci, FL, icerik, senaryo=sid, gecerlilik_basi="2026-10-01").json()
    assert g["degisen"] == [{"kod": KAVANOZ, "eski": "5", "yeni": "6"}] and g["canias"]["rapor"] == "Alımlar Detay"


def test_fiyat_listesi_canias_sonrasi_maliyet_motorla_degisir(istemci, oturum):
    """_kur: TEST ürünü 1 adet KAV (5,9 TL, fire %2, enflasyon %25). Canias son alış 7 TL -> satır tutarı 7 × 1,25 / 0,98."""
    sid = _senaryo(istemci)
    _kur(istemci, sid, oturum)
    govde = {"senaryo_id": sid, "tarih": "2026-10-21"}
    once = istemci.post(f"{API}/urunler/TEST/hesapla", json=govde).json()
    assert abs(D_(once["satirlar"][0]["tutar"]) - D_("5.9") * D_("1.25") / D_("0.98")) < D_("1e-9")
    icerik = _alimlar([_alim("KAV", 46170, 100, 6.5, "TL"), _alim("KAV", 46175, 100, 7, "TL")])
    r = _yolla(istemci, FL + "/uygula", icerik, senaryo=sid, gecerlilik_basi="2026-10-01", neden="Canias son alış",
               elle_ustune_yaz="true")   # _kur fiyatı API ile (elle) girer
    assert r.status_code == 200 and r.json()["kodlar"] == ["KAV"], r.text
    sonra = istemci.post(f"{API}/urunler/TEST/hesapla", json=govde).json()
    assert abs(D_(sonra["satirlar"][0]["tutar"]) - D_(7) * D_("1.25") / D_("0.98")) < D_("1e-9")
    assert D_(sonra["toplamlar"]["maliyet_tl"]) > D_(once["toplamlar"]["maliyet_tl"])


# ---------------------------------------------------------------- Stokta kalan ← Stok Raporu Detay
def _urunler(c, *kodlar):
    for kod in kodlar:
        assert c.put(f"{API}/urunler/{kod}", json={"ad": f"Test {kod}", "ambalaj_hacmi": "370", "hat": "Niko",
                                                    "taze_tursu_sinifi": "Turşu/Turşu", "suzme_kg": "0.18"}, headers=H).status_code == 200


def test_stok_raporu_depo_toplami_ve_rapor_pb_agirlikli_ortalama(istemci, oturum):
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A, URUN_B)
    icerik = _stoklar([
        _stok(URUN_A, "D01", 1000, 17.73),
        _stok(URUN_A, "D02", 500, 20),                 # (1000×17,73 + 500×20) / 1500 = 18,486667
        _stok(URUN_A, "D03", -10, 25),                 # eksi depo satırı: adede dahil (1490), ortalamaya katılmaz
        _stok(URUN_B, "D01", 0, None),                 # stok yok
        _stok(TUZ, "D01", 300, 4, birim="KG"),         # ürün kartı yok (hammadde): atlanır
        _stok("PLT.00004", "D09", 10, 15),
    ])
    r = _yolla(istemci, SD + "/onizle", icerik, ad="Stok Raporu Detay.xlsx", senaryo=sid)
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["hatalar"] == [] and g["yeni"] == 1
    s = g["satirlar"][0]
    assert (s["urun_kodu"], s["adet"], s["birim_maliyet"], s["satir_no"]) == (URUN_A, "1490", "18.486667", 2)
    c = g["canias"]
    assert c == {"rapor": "Stok Raporu Detay", "notlar": c["notlar"], "kartsiz_kod": 2, "kartsiz_satir": 2, "eksi_depo_satiri": 1,
                 "depo_sayisi": 3}
    uy = g["ozet"]["uyarilar"]
    assert any("Rapor PB." in u and "doğrulanmalı" in u for u in uy)
    assert any("depo süzmesi yapılmadı" in u and "doğrulanmalı" in u for u in uy)
    assert any("1 depo/parti satırında Toplam Stok eksi" in u for u in uy)
    assert any("Ürün kartı olmayan 2 kod" in u for u in uy)
    assert any("Depolar toplamı 0 olan 1 ürün" in u for u in uy)
    assert g["sutunlar"]["urun_kodu"] == "Malzeme"

    r = _yolla(istemci, SD + "/uygula", icerik, ad="Stok Raporu Detay.xlsx", senaryo=sid, neden="Sezon başı stok")
    assert r.status_code == 200, r.text
    assert {k: v for k, v in r.json().items() if k != "mutabakat"} == {"eklenen": 1, "guncellenen": 0, "ayni": 0}
    k = oturum.scalar(select(m.StokDevri))
    assert (k.adet, k.birim_maliyet, k.olusturan) == (D_(1490), D_("18.486667"), "esma")
    assert istemci.post(f"{API}/{SD}/son-yuklemeyi-geri-al?senaryo={sid}", headers=H).status_code == 200
    assert oturum.scalar(select(m.StokDevri)) is None


def test_stok_raporu_eksi_toplam_urun_atlanir_digerleri_yazilir(istemci, oturum):
    """Depolar toplamı eksi çıkan ürün yüklemeyi durdurmaz: o ürün atlanır ve uyarıda listelenir."""
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A, URUN_B)
    icerik = _stoklar([_stok(URUN_A, "D01", 100, 10), _stok(URUN_B, "D01", 5, 10), _stok(URUN_B, "D02", -20, 10)])
    g = _yolla(istemci, SD + "/onizle", icerik, senaryo=sid).json()
    assert g["hatalar"] == []
    assert any("1 ürün atlandı" in u and "depolar toplamı eksi (-15)" in u for u in g["ozet"]["uyarilar"])
    r = _yolla(istemci, SD + "/uygula", icerik, senaryo=sid, neden="x")
    assert r.status_code == 200, r.text
    assert [k.adet for k in oturum.scalars(select(m.StokDevri))] == [D_(100)]


def test_stok_raporu_birim_ve_para_hatalari_rapor_pb_bos(istemci, oturum):
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A, URUN_B, URUN_C)
    icerik = _stoklar([_stok(URUN_A, "D01", 10, 5), _stok(URUN_A, "D02", 10, 5, birim="KG"),
                       _stok(URUN_B, "D01", 10, 5, para="USD"),
                       _stok(URUN_C, "D01", 10, None)])
    g = _yolla(istemci, SD + "/onizle", icerik, senaryo=sid).json()
    assert g["hatalar"] == []   # sorunlu ürünler yüklemeyi durdurmaz, atlanır
    u = next(x for x in g["ozet"]["uyarilar"] if "ürün atlandı" in x)
    assert "3 ürün atlandı" in u
    assert "birden çok stok birimi (AD, KG)" in u and "para birimi TL değil (USD)" in u and "'Rapor PB.' boş" in u


def test_stok_raporu_mevcut_enflasyon_ve_uretim_adedi_korunur(istemci, oturum):
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A)
    assert istemci.put(f"{API}/urunler/{URUN_A}/stok-devri?senaryo={sid}",
                       json={"adet": "100", "birim_maliyet": "10", "enflasyon": "0.3", "uretim_adedi": "5000", "neden": "elle"},
                       headers=H).status_code == 200
    icerik = _stoklar([_stok(URUN_A, "D01", 200, 12)])
    g = _yolla(istemci, SD + "/onizle", icerik, senaryo=sid).json()
    s = g["satirlar"][0]
    assert s["durum"] == "degisen" and (s["adet"], s["birim_maliyet"], s["enflasyon"], s["uretim_adedi"]) == ("200", "12", "0.3", "5000")
    assert _yolla(istemci, SD + "/uygula", icerik, senaryo=sid, neden="Canias").status_code == 200
    k = oturum.scalar(select(m.StokDevri))
    assert (k.adet, k.birim_maliyet, k.enflasyon, k.uretim_adedi) == (D_(200), D_(12), D_("0.3"), D_(5000))
    assert _yolla(istemci, SD + "/onizle", icerik, senaryo=sid).json()["ayni"] == 1


def test_stok_raporu_ozet_pivot_reddedilir(istemci, oturum):
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A)
    icerik = _kitap("Pivot", ["Malzeme", "Malzeme Açıklaması", "Stok Birimi", "Toplam Stok"], [[URUN_A, "UYDURMA", "AD", 100]],
                    ust=["Toplam Stok"])
    for uc in ("/onizle", "/uygula"):
        r = _yolla(istemci, SD + uc, icerik, senaryo=sid, neden="x")
        assert r.status_code == 422 and r.json()["kod"] == "canias_ozet_rapor", r.text
        assert "birim maliyet gerekir" in r.json()["mesaj"] and "Stok Raporu Detay" in r.json()["mesaj"]


def test_stokta_kalana_alimlar_detay_yuklenirse_anlasilir_hata(istemci, oturum):
    sid = _senaryo(istemci)
    r = _yolla(istemci, SD + "/onizle", _alimlar([_alim(KAVANOZ, 46175, 1, 5, "TL")]), senaryo=sid)
    assert r.status_code == 422 and r.json()["kod"] == "yanlis_rapor"


def test_stokta_kalan_sablonu_hala_calisir(istemci, oturum):
    sid = _senaryo(istemci)
    _urunler(istemci, URUN_A)
    icerik = _kitap("Stokta Kalan", ["urun_kodu", "stok_adet", "stok_birim_maliyet"], [[URUN_A, 10, 3]])
    g = _yolla(istemci, SD + "/onizle", icerik, senaryo=sid).json()
    assert g["yeni"] == 1 and g["canias"] is None
