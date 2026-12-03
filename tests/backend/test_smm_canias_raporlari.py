"""SMM › Veri Girişi: Canias raporları OLDUĞU GİBİ (Alımlar Özet / Detay, Satış Raporu, Stok Raporu Özet / Detay).

Raporlar bellekte üretilen UYDURMA küçük dosyalardır; başlıklar Canias'taki adlarıyla aynıdır (tuzaklar dahil: Özet'te aynı adlı iki
'Satın Alma Fiyatı (TL)' sütunu, Pivot'un üstündeki tek hücrelik 'Toplam Stok' satırı, depo / parti satırlarının toplanması, eksi depo
stoku, Excel seri tarih, D1 / MT1 fatura tipi). Gerçek şirket dosyası okunmaz. Dönem: Ekim 2026 (test_smm_veri._ekim, Eylül'den devir)."""
from datetime import date
from decimal import Decimal as D_
from io import BytesIO

from openpyxl import Workbook

from backend.depo import modeller as m
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_asama import _excel
from tests.backend.test_smm_veri import _ekim
from tests.backend.test_yukleme_guvenligi_smm import _alim as _birlesik_alim, _sayim as _sablon_sayim

A = "/api/v1"
H = {"X-Kullanici": "esma"}
TEDARIKCI = "Uydurma Tedarik A.Ş."
MUSTERI = "Uydurma Müşteri Ltd."


def _seri(t: date) -> int:
    """Excel seri gün sayısı (Canias tarihleri böyle gelir)."""
    return (t - date(1899, 12, 30)).days


EKIM, EYLUL = _seri(date(2026, 10, 15)), _seri(date(2026, 9, 30))


def _kitap(sayfa: str, satirlar: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for r in satirlar:
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


OZET_BASLIK = ["Malzeme", "Malzeme Açıklaması", "Miktar", "Miktar Br.", "Satın Alma Fiyatı (TL)", "P. Br.", "Satın Alma Fiyatı (TL)",
               "Toplam Masraf (TL)"]
DETAY_BASLIK = ["Gelen Fatura Tipi", "Satınalma Fatura No", "Satınalma Fatura Kalemi", "Tedarikçi Num.", "Tedarikçi Adı", "Belge Tarihi",
                "Malzeme", "Malzeme Açıklaması", "Miktar", "Miktar Br.", "Satın Alma Fiyatı", "Satın Alma Para Birimi", "Satın Alma Fiyatı(TL)",
                "Toplam Net(TL)", "Toplam Masraf(TL)", "Diğer Masraflar(TL)", "Satınalma Sip. Tipi", "Sipariş Miktarı", "Satınalma Sip. No",
                "Satınalma Sip. Kalemi", "Sipariş Fiyatı", "Sipariş Para Birimi", "Sipariş Fiyatı(TL)", "Harici Fatura Tip/Seri",
                "Harici Fatura No", "Gönderim Tarihi", "Ödeme Koşulu"]
SATIS_BASLIK = ["Satış Belge Tipi", "Satış Belge No", "Müşteri", "Müşteri Adı", "Başlangıç Tarihi", "Malzeme", "Malzeme Açıklaması", "Miktar",
                "Miktar Br.", "Satış Fiyatı", "Fiyat Faktörü", "P. Br.", "Genel Toplam"]
STOK_DETAY_BASLIK = ["Tesis", "Depo", "St.Yeri", "Ö.St.Tipi", "Malzeme", "Malzeme Açıklaması", "Parti No", "Toplam Stok", "Stok Birimi",
                     "2.Toplam Stok", "Sanal rezervasyon", "2.Miktar Br.", "Malzeme Tipi", "Mlz.Grb.", "Seçenek Açıklaması", "Rapor PB.",
                     "Para Birimi"]


def alim_ozet(satirlar) -> bytes:
    """satirlar: (kod, miktar, birim, P. Br. fiyatı, P. Br., TL fiyatı, masraf)."""
    return _kitap("TBLSMRRESULT", [OZET_BASLIK] + [[k, f"{k} açıklama", mk, br, f1, pb, f2, ms] for k, mk, br, f1, pb, f2, ms in satirlar])


def alim_detay(satirlar) -> bytes:
    """satirlar: (tip, tarih seri, kod, miktar, birim, TL fiyat, Toplam Net(TL), Toplam Masraf(TL), Diğer Masraflar(TL))."""
    out = [DETAY_BASLIK]
    for i, (tip, t, kod, mk, br, fiyat, net, ms, dg) in enumerate(satirlar, start=1):
        out.append([tip, f"F{i:04d}", 10, "T-001", TEDARIKCI, t, kod, f"{kod} açıklama", mk, br, fiyat, "TL", fiyat, net, ms, dg, "NB", mk,
                    "S-1", 10, fiyat, "TL", fiyat, "A", "E-1", t, "30 gün"])
    return _kitap("TBLDTLRESULT", out)


def satis_raporu(satirlar) -> bytes:
    """satirlar: (belge tipi, tarih seri, kod, miktar)."""
    return _kitap("IASSALHEADLIST", [SATIS_BASLIK] + [[bt, f"S{i}", "M-01", MUSTERI, t, kod, "x", mk, "AD", 10, 1, "TL", 10 * (mk or 0)]
                                                        for i, (bt, t, kod, mk) in enumerate(satirlar, start=1)])


def stok_ozet(satirlar, genel_toplam=None) -> bytes:
    rows = [["Toplam Stok"], ["Malzeme", "Malzeme Açıklaması", "Stok Birimi", "Toplam Stok"]]
    rows += [[k, "x", br, mk] for k, br, mk in satirlar]
    if genel_toplam is not None:
        rows.append(["Genel Toplam", None, None, genel_toplam])
    return _kitap("Pivot", rows)


def stok_detay(satirlar) -> bytes:
    """satirlar: (depo, kod, parti, miktar)."""
    return _kitap("IASINVITEMLIST", [STOK_DETAY_BASLIK] + [["01", d, "A", "N", k, "x", p, mk, "KG", None, 0, None, "HM", "G1", None, "TL", "TL"]
                                                            for d, k, p, mk in satirlar])


def _onizle(c, did, kaynak, icerik, masraf=None):
    data = {} if masraf is None else {"masraf_dahil": str(masraf).lower()}
    return c.post(f"{A}/smm/donemler/{did}/veri/{kaynak}/onizle", files={"dosya": (f"{kaynak}.xlsx", icerik)}, data=data)


def _yukle(c, did, kaynak, icerik, masraf=None, onay=False, sorunlu_onay=False):
    data = {"onay": str(onay).lower(), "sorunlu_onay": str(sorunlu_onay).lower(),
            **({} if masraf is None else {"masraf_dahil": str(masraf).lower()})}
    return c.post(f"{A}/smm/donemler/{did}/veri/{kaynak}", files={"dosya": (f"{kaynak}.xlsx", icerik)}, data=data, headers=H)


def _stok(c, did):
    r = c.get(f"{A}/smm/donemler/{did}/stok", params={"yalniz_hareketli": False})
    assert r.status_code == 200, r.text
    return {x["kod"]: x for x in r.json()["kayitlar"]}


def _kaynak(c, did, kaynak):
    return next(x for x in c.get(f"{A}/smm/donemler/{did}/veri").json()["kaynaklar"] if x["kaynak"] == kaynak)


def _ozet(c, did):
    r = c.get(f"{A}/smm/donemler/{did}/ozet")
    assert r.status_code == 200, r.text
    return r.json()


def _satir(o, hesap, bas):
    b = next(b for b in o["tablo"] if b["hesap"] == hesap)
    return D_(next(x for x in b["satirlar"] if x["ad"].startswith(bas))["tutar"])


def _tur(c, did, kod, tur):
    r = c.patch(f"{A}/smm/donemler/{did}/stok/{kod}", json={"tur": tur, "neden": "test"}, headers=H)
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- Alımlar Özet
def test_alimlar_ozet_iki_fiyat_sutunu_ve_masraf_secimi(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = alim_ozet([("HM-1", 100, "KG", 0.8333, "USD", 39.93, 0.41),          # tutar TL fiyattan: 100 × 39,93 = 3.993,00 (USD fiyat değil)
                       ("AMB-1", 3, "AD", 1.115, "TL", 1.115, 0),                 # 3 × 1,115 = 3,345 -> 3,35 (kuruşa, yarım yukarı)
                       ("20.30.000.000.0000", 2, "KG", 0.5, "EUR", 25, 105)])     # metin kod korunur; yeni kart
    o = _onizle(istemci, did, "alim", dosya)
    assert o.status_code == 200, o.text
    o = o.json()
    assert o["bicim"] == "alim_ozet" and o["bicim_ad"] == "Canias Alımlar Özet"
    assert o["masraf_secimi_gerekli"] is True and o["masraf_dahil_secilebilir"] is True
    assert (o["okunan"], o["dosyadaki"], o["yeni_kalem"], o["sorunlu"]) == (3, 3, 1, [])
    assert any("'Toplam Masraf (TL)' birim başına TL kabul edildi" in u and "doğrulanmalı" in u for u in o["uyarilar"])
    assert any("EUR 1, TL 1, USD 1" in u for u in o["uyarilar"])
    # seçim verilmezse masraf DAHİL (varsayılan, en olası kural): tutar = Miktar × (TL fiyat + birim masraf)
    r = _yukle(istemci, did, "alim", dosya)
    assert r.status_code == 200, r.text
    assert r.json()["yukleme"]["masraf_dahil"] is True
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["alim_tutar"]) == D_("4034.00")        # 3.993,00 + 100 × 0,41
    assert D_(st["AMB-1"]["alim_tutar"]) == D_("3.35")
    assert D_(st["20.30.000.000.0000"]["alim_tutar"]) == 260     # 2 × 25 + 2 × 105
    r = _yukle(istemci, did, "alim", dosya, masraf=False)
    assert r.status_code == 200, r.text
    assert r.json()["yukleme"]["bicim"] == "alim_ozet" and r.json()["yukleme"]["masraf_dahil"] is False
    st = _stok(istemci, did)
    assert (D_(st["HM-1"]["alim_miktar"]), D_(st["HM-1"]["alim_tutar"])) == (100, D_("3993.00"))
    assert (D_(st["AMB-1"]["alim_miktar"]), D_(st["AMB-1"]["alim_tutar"])) == (3, D_("3.35"))
    yeni = st["20.30.000.000.0000"]
    assert (D_(yeni["alim_miktar"]), D_(yeni["alim_tutar"]), yeni["birim"]) == (2, 50, "KG")
    assert _kaynak(istemci, did, "alim")["son"]["dosya"] == "alim.xlsx"


def test_alimlar_ozet_tek_fiyat_sutunu_anlasilir_hata(istemci):  # noqa: F811
    did = _ekim(istemci)
    baslik = OZET_BASLIK[:6] + ["Toplam Masraf (TL)"]   # TL karşılığı (ikinci) sütun yok
    r = _onizle(istemci, did, "alim", _kitap("TBLSMRRESULT", [baslik, ["HM-1", "x", 1, "KG", 2, "TL", 0]]))
    assert r.status_code == 422 and r.json()["kod"] == "eksik_sutun" and "ikinci, TL karşılığı" in r.json()["mesaj"]


# ---------------------------------------------------------------- Alımlar Detay
DETAY = [("A1", EKIM, "HM-1", 50, "KG", 14, 700, None, 10),          # net = miktar × fiyat
         ("MT1", EKIM, "HM-1", 5, "KG", 14, "70,50", 2, None),        # net (70,50) miktar × fiyattan (70) farklı: net kullanılır
         ("D1", EYLUL, "AMB-1", 10, "AD", 6, 60, None, None),         # dönem dışı belge tarihi: atlanır (aylık SMM), uyarılır
         ("A7", EKIM, "ETK-1", 100, "AD", 0.2, 20, 0.5, 0.25)]


def test_alimlar_detay_masraf_dahil_haric_fatura_tipi_ve_kvkk(istemci, oturum):  # noqa: F811
    did = _ekim(istemci)
    dosya = alim_detay(DETAY)
    o = _onizle(istemci, did, "alim", dosya).json()
    assert o["bicim"] == "alim_detay" and o["masraf_secimi_gerekli"] is True and o["masraf_dahil_secilebilir"] is True
    assert D_(o["masraf_tutari"]) == D_("12.75") and o["masraf_dahil"] is True   # varsayılan: dahil
    u = " | ".join(o["uyarilar"])
    assert "Gelen Fatura Tipi (satır sayısı): A1 1, A7 1, MT1 1." in u
    assert "A1 dışındaki fatura tipleri (A7, MT1) iade / masraf faturası olabilir — doğrulanmalı" in u
    assert "1 satırın Belge Tarihi Ekim 2026 dışında; bu satırlar atlandı" in u and "Toplam Net(TL)" in u
    assert "Masraflar alım tutarına DAHİL edildi" in u and "doğrulanmalı" in u
    r = _yukle(istemci, did, "alim", dosya)   # seçim yok: dahil
    assert r.status_code == 200 and r.json()["yukleme"]["masraf_dahil"] is True, r.text
    # hariç
    r = _yukle(istemci, did, "alim", dosya, masraf=False)
    assert r.status_code == 200, r.text
    st = _stok(istemci, did)
    assert (D_(st["HM-1"]["alim_miktar"]), D_(st["HM-1"]["alim_tutar"])) == (55, D_("770.50"))
    assert (D_(st["AMB-1"]["alim_miktar"]), D_(st["AMB-1"]["alim_tutar"])) == (0, 0)   # yalnız eylül faturası vardı: atlandı
    assert (D_(st["ETK-1"]["alim_miktar"]), D_(st["ETK-1"]["alim_tutar"])) == (100, 20)
    # dahil: + Toplam Masraf + Diğer Masraflar
    o = _onizle(istemci, did, "alim", dosya, masraf=True).json()
    assert o["degisen"] == 2 and any("DAHİL edildi: +12,75 TL" in x for x in o["uyarilar"])
    r = _yukle(istemci, did, "alim", dosya, masraf=True)
    assert r.status_code == 200, r.text
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["alim_tutar"]) == D_("782.50") and D_(st["ETK-1"]["alim_tutar"]) == D_("20.75") and D_(st["AMB-1"]["alim_tutar"]) == 0
    # seçim günlükte, yedekte ve kaynağın son yüklemesinde
    k = oturum.query(m.DegisiklikKaydi).filter_by(tablo="smm_donem", islem="veri_yukle").order_by(m.DegisiklikKaydi.id.desc()).first()
    assert k.yeni["masraf_dahil"] is True and k.yeni["bicim"] == "Canias Alımlar Detay"
    y = oturum.query(m.YuklemeYedegi).filter_by(alan="smm_kaynak:alim").order_by(m.YuklemeYedegi.id.desc()).first()
    assert y.veri["masraf_dahil"] is True and "masraf dahil" in y.ozet
    son = istemci.get(f"{A}/smm/donemler/{did}/veri/alim/son-yukleme").json()["son"]
    assert "Canias Alımlar Detay, masraf dahil" in son["ozet"]
    # KVKK: tedarikçi adı hiçbir yerde saklanmaz
    for kayit in oturum.query(m.DegisiklikKaydi).all():
        assert TEDARIKCI not in str(kayit.yeni) and TEDARIKCI not in str(kayit.eski)
    for yd in oturum.query(m.YuklemeYedegi).all():
        assert TEDARIKCI not in str(yd.veri)
    # geri al: hariç yüklemesine döner
    assert istemci.post(f"{A}/smm/donemler/{did}/veri/alim/son-yuklemeyi-geri-al", headers=H).status_code == 200
    assert D_(_stok(istemci, did)["HM-1"]["alim_tutar"]) == D_("770.50")


def test_alimlar_detay_bozuk_hucre_sorunlu_satir(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, None, None), ("A1", EKIM, "AMB-1", "abc", "AD", 1, 1, None, None),
                        ("A1", EKIM, "ETK-1", 1, "AD", 1, None, None, None), ("A1", EKIM, None, 1, "AD", 1, 1, None, None)])
    o = _onizle(istemci, did, "alim", dosya).json()
    assert (o["okunan"], o["atlanan"], o["dosyadaki"]) == (4, 3, 1)
    neden = {(x["kod"], x["alan"]) for x in o["sorunlu"]}
    assert neden == {("AMB-1", "Miktar"), ("ETK-1", "Toplam Net(TL)"), (None, "Malzeme")}


# ---------------------------------------------------------------- Satış Raporu
def test_satis_raporu_yalniz_hm_ym_donem_ici(istemci, oturum):  # noqa: F811
    did = _ekim(istemci)
    _tur(istemci, did, "03-1", "0003-Mamul")   # mamul: satışı SMM'de 620'den bulunur, bu kaynaktan alınmaz
    dosya = satis_raporu([("F01", EKIM, "HM-1", 5), ("F21", EKIM, "HM-1", 2), ("F05", EKIM, "01-1", 3), ("F01", EKIM, "03-1", 7),
                          ("F01", EKIM, "ZZZ-9", 1), ("F01", EYLUL, "HM-1", 4), ("F01", EKIM, "AMB-1", -1), ("F01", EKIM, "03-2", 1)])
    o = _onizle(istemci, did, "satis", dosya)
    assert o.status_code == 200, o.text
    o = o.json()
    assert o["bicim"] == "satis" and o["ad"].startswith("Satışlar") and o["masraf_secimi_gerekli"] is False
    assert (o["okunan"], o["dosyadaki"], o["yeni"], o["yeni_kalem"]) == (8, 2, 2, 0)
    assert [(x["kod"], x["alan"]) for x in o["sorunlu"]] == [("AMB-1", "Miktar")] and "eksi" in o["sorunlu"][0]["neden"]
    u = " | ".join(o["uyarilar"])
    assert "2 kalem, 3 satır" in u
    assert "1 satırın tarihi (Başlangıç Tarihi) Ekim 2026 dışında; bu satırlar atlandı" in u
    assert "1 kod mamul / ticari mal grubunda" in u and "03-1" in u
    assert "1 kodun dönemde kalemi yok" in u and "ZZZ-9" in u
    assert "1 kalemin türü / mizan kodu boş" in u and "03-2" in u
    assert "F05 belge tipindeki 1 satırın satış sayılıp sayılmayacağı doğrulanmalı" in u
    assert _yukle(istemci, did, "satis", dosya).json()["kod"] == "sorunlu_satir_onayi"   # okunamayan satır: açık onay gerekir
    r = _yukle(istemci, did, "satis", dosya, sorunlu_onay=True)
    assert r.status_code == 200, r.text
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["satis_miktar"]) == 7 and D_(st["01-1"]["satis_miktar"]) == 3 and D_(st["03-1"]["satis_miktar"]) == 0
    assert "ZZZ-9" not in st
    k = oturum.query(m.DegisiklikKaydi).filter_by(tablo="smm_donem", islem="veri_yukle").order_by(m.DegisiklikKaydi.id.desc()).first()
    assert k.yeni["donem_disi_atlanan"] == 1 and k.yeni["bicim"] == "Canias Satış Raporu" and MUSTERI not in str(k.yeni)
    # SMM özeti: satış 150 / 151 bloklarından düşülür, mamul (152) bloğunda satılan yok; 150 bloğu kendi içinde tutarlı
    o = _ozet(istemci, did)
    # elle: HM-1 açılışı 40 KG / 480 TL, alım yok -> envanter fiyatı 12; satış 7 × 12 = 84. 01-1'in (151) Ekim'de üretimi yok: fiyat 0
    assert _satir(o, "150", "Dönem içi satılan") == 84 and _satir(o, "151", "Dönem içi satılan") == 0
    assert _satir(o, "152", "Dönem içi satılan") == 0
    assert D_(o["satilan_hm_ym"]) == _satir(o, "150", "Dönem içi satılan") + _satir(o, "151", "Dönem içi satılan")
    ilk = sum((_satir(o, "150", a) for a in ("Dönem başı", "Dönem içi alım")), D_(0)) - sum(
        (_satir(o, "150", a) for a in ("Alım iadesi", "Dönem içi satılan", "Şahit", "Dönem sonu")), D_(0))
    assert ilk == D_(o["ilk_madde"])


def test_satis_kaynagi_yalniz_canias_satis_raporu(istemci):  # noqa: F811
    did = _ekim(istemci)
    r = _onizle(istemci, did, "satis", _birlesik_alim([("HM-1", "Biber", "KG", 1, 1, None, "Alış")]))
    assert r.status_code == 422 and r.json()["kod"] == "bicim_taninmadi" and "Alımlar satırından" in r.json()["mesaj"]
    r = _onizle(istemci, did, "satis", alim_detay(DETAY))
    assert r.status_code == 422 and r.json()["kod"] == "yanlis_kaynak" and r.json()["alanlar"]["gelen_kaynak"] == "alim"
    r = _onizle(istemci, did, "alim", satis_raporu([("F01", EKIM, "HM-1", 1)]))
    assert r.status_code == 422 and r.json()["kod"] == "yanlis_kaynak" and "Canias Satış Raporu" in r.json()["mesaj"]
    r = _onizle(istemci, did, "sayim", alim_ozet([("HM-1", 1, "KG", 1, "TL", 1, 0)]))
    assert r.status_code == 422 and r.json()["kod"] == "yanlis_kaynak"
    r = _onizle(istemci, did, "uretim", stok_ozet([("HM-1", "KG", 1)]))
    assert r.status_code == 422 and r.json()["kod"] == "yanlis_kaynak" and r.json()["alanlar"]["gelen_kaynak"] == "sayim"


# ---------------------------------------------------------------- alım ve satış birbirini silmez
def test_alim_ve_satis_ayri_yuklenir_birbirini_silmez(istemci):  # noqa: F811
    did = _ekim(istemci)
    satis = satis_raporu([("F01", EKIM, "HM-1", 7), ("F01", EKIM, "01-1", 3)])
    assert _yukle(istemci, did, "satis", satis).status_code == 200
    assert _yukle(istemci, did, "alim", alim_detay(DETAY), masraf=False).status_code == 200
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["satis_miktar"]) == 7 and D_(st["HM-1"]["alim_tutar"]) == D_("770.50")   # alım satışı silmedi
    assert _kaynak(istemci, did, "satis")["son"]["dosya"] == "satis.xlsx"
    # satış yeniden (daha az kalem: onay) -> alım değişmez
    r = _yukle(istemci, did, "satis", satis_raporu([("F01", EKIM, "HM-1", 1)]))
    assert r.status_code == 200, r.text
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["satis_miktar"]) == 1 and D_(st["01-1"]["satis_miktar"]) == 0 and D_(st["HM-1"]["alim_tutar"]) == D_("770.50")
    # satış geri al -> önceki satış; alım yine değişmez
    assert istemci.post(f"{A}/smm/donemler/{did}/veri/satis/son-yuklemeyi-geri-al", headers=H).status_code == 200
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["satis_miktar"]) == 7 and D_(st["01-1"]["satis_miktar"]) == 3 and D_(st["HM-1"]["alim_miktar"]) == 55
    # alım geri al -> alım boşalır, satış korunur
    assert istemci.post(f"{A}/smm/donemler/{did}/veri/alim/son-yuklemeyi-geri-al", headers=H).status_code == 200
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["alim_miktar"]) == 0 and D_(st["HM-1"]["satis_miktar"]) == 7


def test_eski_birlesik_alim_dosyasi_ikisini_yazar_ayri_satisi_geri_alda_korur(istemci):  # noqa: F811
    did = _ekim(istemci)
    birlesik = _birlesik_alim([("HM-1", "Biber", "KG", 50, 700, None, "Alış"), ("HM-1", "Biber", "KG", None, None, 5, "Satış")])
    o = _onizle(istemci, did, "alim", birlesik).json()
    assert o["bicim"] == "birlesik" and o["masraf_secimi_gerekli"] is False and any("birlikte yazılır" in u for u in o["uyarilar"])
    assert _yukle(istemci, did, "alim", birlesik).status_code == 200   # masraf seçimi gerekmez
    st = _stok(istemci, did)
    assert (D_(st["HM-1"]["alim_miktar"]), D_(st["HM-1"]["satis_miktar"])) == (50, 5)
    sk = _kaynak(istemci, did, "satis")
    assert sk["yuklendi"] and sk["son"]["dosya"] == "alim.xlsx"
    # sonra Satış Raporu ayrıca yüklenir; birleşik alım geri alınınca ayrı yüklenen satış korunur
    assert _yukle(istemci, did, "satis", satis_raporu([("F01", EKIM, "HM-1", 9)])).status_code == 200
    assert istemci.post(f"{A}/smm/donemler/{did}/veri/alim/son-yuklemeyi-geri-al", headers=H).status_code == 200
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["alim_miktar"]) == 0 and D_(st["HM-1"]["satis_miktar"]) == 9
    assert _kaynak(istemci, did, "satis")["son"]["dosya"] == "satis.xlsx"
    # birleşik dosya tek başına geri alınınca satışı da geri yazar
    did2 = istemci.post(f"{A}/smm/donemler", json={"yil": 2026, "ay": 11}).json()["id"]
    assert _yukle(istemci, did2, "alim", birlesik).status_code == 200
    assert istemci.post(f"{A}/smm/donemler/{did2}/veri/alim/son-yuklemeyi-geri-al", headers=H).status_code == 200
    assert D_(_stok(istemci, did2).get("HM-1", {}).get("satis_miktar") or 0) == 0
    assert _kaynak(istemci, did2, "satis")["son"] is None


# ---------------------------------------------------------------- Stok Raporu (sayım)
def test_stok_raporu_ozet_pivot(istemci):  # noqa: F811
    did = _ekim(istemci)
    assert _yukle(istemci, did, "sayim", _sablon_sayim([("HM-1", 1), ("ETK-1", 5)])).status_code == 200
    dosya = stok_ozet([("HM-1", "KG", 30), ("AMB-1", "AD", "1.234,5"), ("YENI-7", "KG", 2), ("SIFIR-1", "KG", 0), ("EKSI-1", "KG", -3)],
                      genel_toplam=1263.5)
    o = _onizle(istemci, did, "sayim", dosya)
    assert o.status_code == 200, o.text
    o = o.json()
    assert o["bicim"] == "stok_ozet" and o["okunan"] == 5 and o["sorunlu"] == []
    u = " | ".join(o["uyarilar"])
    assert "Canias kayıt stoku yüklendi; fiziki sayımla aynı olduğu doğrulanmalı." in u
    assert "1 toplam satırı" in u and "1 kodun stoku 0 ve dönemde kalemi yok; kart açılmadı" in u
    assert "1 malzemenin toplam stoku eksi çıktı" in u and "EKSI-1" in u
    r = _yukle(istemci, did, "sayim", dosya)
    assert r.status_code == 200, r.text
    st = _stok(istemci, did)
    assert D_(st["HM-1"]["sayim_miktar"]) == 30 and D_(st["AMB-1"]["sayim_miktar"]) == D_("1234.5")
    assert D_(st["ETK-1"]["sayim_miktar"]) == 0   # listede yok: 0 (bugünkü sayım kuralı)
    assert D_(st["YENI-7"]["sayim_miktar"]) == 2 and st["YENI-7"]["birim"] == "KG" and "SIFIR-1" not in st


def test_stok_raporu_detay_depo_parti_toplanir(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = stok_detay([("002", "HM-1", "P1", 20), ("003", "HM-1", "P2", 15.5), ("016", "HM-1", "P3", -5.5),
                        ("002", "AMB-1", "P1", 10), ("004", "AMB-1", "P1", -12),
                        ("008", "ETK-1", "P9", 7)])
    o = _onizle(istemci, did, "sayim", dosya).json()
    assert o["bicim"] == "stok_detay" and o["okunan"] == 6 and o["dosyadaki"] == 3
    u = " | ".join(o["uyarilar"])
    assert "Tüm depolar toplandı (depo süzmesi yok: 002, 003, 004, 008, 016) — doğrulanmalı." in u
    assert "2 satırda Toplam Stok eksi (depo bazında eksi stok)" in u and "1 malzemenin toplam stoku eksi çıktı" in u and "AMB-1" in u
    assert "fiziki sayımla aynı olduğu doğrulanmalı" in u
    assert _yukle(istemci, did, "sayim", dosya).status_code == 200
    st = _stok(istemci, did)
    assert (D_(st["HM-1"]["sayim_miktar"]), D_(st["AMB-1"]["sayim_miktar"]), D_(st["ETK-1"]["sayim_miktar"])) == (30, -2, 7)
    # SMM özeti: dönem sonu stok satırı = Σ sayım × fiyat (kuruşa yukarı); stok tablosunun dss_tutar'ı ile aynı fiyatlar
    o = _ozet(istemci, did)
    # elle: HM-1 fiyatı 12 (açılış 480 / 40, alım yok) -> 30 × 12 = 360; AMB-1 / ETK-1'in açılışı ve alımı yok -> fiyat 0
    assert _satir(o, "150", "Dönem sonu") == 360 and D_(o["donem_sonu_stok"]) == 360


# ---------------------------------------------------------------- kilitli dönem; büyük SMM Excel'i aynen
def test_kilitli_donemde_canias_yuklemesi_reddedilir(istemci):  # noqa: F811
    did = _ekim(istemci)
    r = istemci.put(f"{A}/smm/donemler/{did}/kilit", json={"kilitli": True, "zorla": True}, headers=H)
    assert r.status_code == 200, r.text
    for kaynak, dosya, masraf in (("alim", alim_detay(DETAY), False), ("satis", satis_raporu([("F01", EKIM, "HM-1", 1)]), None),
                                  ("sayim", stok_ozet([("HM-1", "KG", 1)]), None)):
        assert _onizle(istemci, did, kaynak, dosya).status_code == 409, kaynak
        r = _yukle(istemci, did, kaynak, dosya, masraf=masraf)
        assert r.status_code == 409 and r.json()["kod"] == "donem_kilitli", (kaynak, r.text)


def test_smm_excel_yuklemesi_satis_kaynagini_da_isaretler(istemci):  # noqa: F811
    r = istemci.post(f"{A}/smm/donemler/yukle", files={"dosya": ("09-2026 SMM.xlsx", _excel())})
    did = r.json()["id"]
    k = _kaynak(istemci, did, "satis")
    assert k["son"]["excel"] is True and k["zorunlu"] is False


def test_alimlarda_hizmet_kodu_atlanir_ve_satista_hm_yoksa_anlasilir_mesaj(istemci):  # noqa: F811
    """Gerçek raporda H.… hizmet kodları (nakliye, bakım) Özet'te anlamsız ortalama fiyatla gelir: stoklu malzeme değil, alınmaz."""
    did = _ekim(istemci)
    dosya = alim_ozet([("HM-1", 100, "KG", 10, "TL", 10, 0), ("H.21003", 1176234, "AD", 31783.7, "TL", 33818.03, 0)])
    o = _onizle(istemci, did, "alim", dosya).json()
    assert o["dosyadaki"] == 1 and any("Hizmet kodları (H.…)" in u and "H.21003" in u for u in o["uyarilar"])
    r = _yukle(istemci, did, "alim", dosya, onay=True)
    assert r.status_code == 200, r.text
    st = _stok(istemci, did)
    assert "H.21003" not in st and D_(st["HM-1"]["alim_tutar"]) == 1000
    # Satış raporunda dönemin hammadde / yarı mamul satışı yoksa (yalnız mamul satırları): anlaşılır mesaj, veri değişmez
    r = _yukle(istemci, did, "satis", satis_raporu([("F21", EKIM, "03-1", 10)]))
    assert r.status_code == 422 and r.json()["kod"] == "bos_dosya" and "satış kaynağı zorunlu değil" in r.json()["mesaj"]
