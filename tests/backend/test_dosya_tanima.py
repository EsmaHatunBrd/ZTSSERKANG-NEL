"""Toplu yükleme tanıması: her örnek dosya YALNIZ kendi türü olarak tanınmalı; tanınmayan dosya hata değil, açıklamalı sonuç döner.

Örnekler kodla üretilir: şablonların örnek verili kitapları (kimlikli, kimliksiz, sayfa adı değişmiş), Canias rapor üreticileri,
ürün ağacı raporları, tüm kitapların sayfa iskeletleri."""
import importlib.util
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook

from backend.servisler import dosya_tanima as dt
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_canias_raporlari import EKIM, alim_detay, alim_ozet, satis_raporu, stok_detay, stok_ozet
from tests.backend.test_urun_agaci_bicim_cesitleri import _f, _t, kitap

KOK = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("duzen_denemesi", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
dd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dd)
AD = "dosya" + ".xlsx"

# şablon no -> (tür, ekran, SMM kaynağı)
SABLON_BEKLENEN = {
    "01": ("satin_alma", "veri_aktar_satin_alma", None), "02": ("fiyat_listesi", "malzeme_fiyatlari", None),
    "03": ("uretim_adetleri", "veri_aktar_uretim", None), "04": ("gider_dagitim", "veri_aktar_gider", None),
    "05": ("urun_recetesi", "veri_aktar_recete", None), "06": ("stokta_kalan", "veri_aktar_stok", None),
    "07": ("satis_gecmisi", "satis_gecmisi", None), "08": ("liste_fiyatlari", "liste_calismasi", None),
    "09": ("urun_agaci", "smm_receteler", None), "10": ("smm_kaynak", "smm_veri", "alim"), "11": ("smm_kaynak", "smm_veri", "iade"),
    "12": ("smm_kaynak", "smm_veri", "uretim"), "13": ("smm_kaynak", "smm_veri", "sayim"), "14": ("smm_kaynak", "smm_veri", "sahit"),
    "15": ("smm_kaynak", "smm_veri", "gider_mizan"), "16": ("smm_kaynak", "smm_veri", "stok_mizan"),
}


def _sablon(no: str, duzen=None) -> bytes:
    t = next(x for x in dd.uret.SABLONLAR if x.no == no)
    wb = dd.uret.kitap(t, dolu=True)
    if duzen:
        duzen(wb, wb.sheetnames[0])
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


@pytest.mark.parametrize("no", list(SABLON_BEKLENEN))
def test_kimlikli_sablon_kendi_turu_olarak_taninir(no):
    s = dt.tani(_sablon(no), AD)
    assert s["taninan"] and (s["tur"], s["ekran"], s["kaynak"]) == SABLON_BEKLENEN[no], s
    assert s["bicim"] == "sablon" and s["ekran_adi"]
    # tüm kitaplar ve ürün reçetesi dışındakiler bu sayfadan yüklenir (gider dağıtım dahil)
    assert (s["yukleme"] is not None) == (s["tur"] in dt.BURADAN)
    beklenen_gereken = ["donem"] if s["tur"] == "smm_kaynak" else list(dt.GEREKEN.get(s["tur"], ())) if s["yukleme"] else []
    assert s["gereken"] == beklenen_gereken
    if s["yukleme"] and s["tur"] not in ("urun_agaci", "smm_kaynak"):
        assert s["yukleme"] == {"tip": s["tur"], "kaynak": None}   # Fiyat Çalışması türlerinde yükleme tipi türün kendisidir


# kimlik sayfası olmayan düz tablolar: 02, 04, 05 kendi başına ayırt edilemez (02 = 01 ile aynı sütunlar; 04 / 05 sabit hücre düzeni)
DUZ = [n for n in SABLON_BEKLENEN if n not in ("02", "04", "05")]


@pytest.mark.parametrize("no", DUZ)
def test_kimliksiz_dosya_basliklarindan_taninir(no):
    s = dt.tani(_sablon(no, dd.p_sade), AD)
    assert s["taninan"] and (s["tur"], s["ekran"], s["kaynak"]) == SABLON_BEKLENEN[no], s


@pytest.mark.parametrize("no", DUZ)
def test_kimliksiz_ve_sayfa_adi_degismis_dosya_yanlis_ture_yuklenmez(no):
    """Sayfa adı da yoksa yalnız başlıklar kalır. Ya doğru tür bulunur ya da dosya kendiliğinden yüklenmez (kullanıcı seçer)."""
    s = dt.tani(_sablon(no, dd.p_sade_ad), AD)
    assert s["taninan"], s
    dogru = (s["tur"], s["kaynak"]) == (SABLON_BEKLENEN[no][0], SABLON_BEKLENEN[no][2])
    assert dogru or s["yukleme"] is None, s


CANIAS = {
    "alim_detay": (lambda: alim_detay([("A1", EKIM, "HM-1", 50, "KG", 14, 700, 5.5, 10)]), "alim"),
    "alim_ozet": (lambda: alim_ozet([("HM-1", 100, "KG", 0.8333, "USD", 39.93, 0.41)]), "alim"),
    "satis": (lambda: satis_raporu([("TA", EKIM, "HM-1", 5)]), "satis"),
    "stok_detay": (lambda: stok_detay([("002", "HM-1", "P1", 20)]), "sayim"),
    "stok_ozet": (lambda: stok_ozet([("HM-1", "KG", 30)]), "sayim"),
}


@pytest.mark.parametrize("bicim", list(CANIAS))
def test_canias_raporu_taninir(bicim):
    uret, kaynak = CANIAS[bicim]
    s = dt.tani(uret(), AD)
    assert s["taninan"] and (s["tur"], s["bicim"], s["kaynak"], s["ekran"]) == ("smm_kaynak", bicim, kaynak, "smm_veri"), s
    assert s["yukleme"] == {"tip": "smm_kaynak", "kaynak": kaynak} and s["gereken"] == ["donem"]


def test_canias_raporlarinin_diger_hedefleri_secenek_olarak_doner():
    assert [x["ekran"] for x in dt.tani(CANIAS["satis"][0](), AD)["secenekler"]] == ["satis_gecmisi"]
    assert [x["ekran"] for x in dt.tani(CANIAS["stok_detay"][0](), AD)["secenekler"]] == ["veri_aktar_stok"]
    assert [x["ekran"] for x in dt.tani(CANIAS["alim_detay"][0](), AD)["secenekler"]] == ["malzeme_fiyatlari"]
    assert dt.tani(CANIAS["stok_ozet"][0](), AD)["secenekler"] == []


def test_urun_agaci_iki_bicimde_taninir():
    f = dt.tani(_f(), AD)
    assert (f["tur"], f["bicim"], f["ekran"], f["yukleme"]) == ("urun_agaci", "finallist", "smm_receteler", {"tip": "smm_recete", "kaynak": None})
    assert f["notlar"] == []   # kısmi yükleme bilgisi önizlemede gösterilir
    t = dt.tani(_t(), AD)
    assert (t["tur"], t["bicim"], t["ekran"]) == ("urun_agaci", "tablo", "smm_receteler") and t["yukleme"]["tip"] == "smm_recete"


def test_tum_kitaplar_kendi_ekranina_yonlendirilir():
    smm = dt.tani(kitap([(a, [["x"]]) for a in ("DBS", "HM-YM ALIŞ SATIŞ", "DSS", "TABLO", "ÜRETİM")]), AD)
    assert (smm["tur"], smm["ekran"], smm["yukleme"]) == ("smm_kitabi", "smm_donemler", None)
    fiyat = dt.tani(kitap([(a, [["x"]]) for a in ("S.ALMA BF", "Gider Dağıtım", "Üretim Adetleri", "001")]), AD)
    assert (fiyat["tur"], fiyat["ekran"], fiyat["yukleme"]) == ("fiyat_kitabi", "veri_aktar_kitap", None)


def test_taninmayan_dosya_aciklamali_doner():
    s = dt.tani(kitap([("Sayfa1", [["Ad", "Soyad", "Şehir"], ["a", "b", "c"], ["d", "e", "f"]])]), AD)
    assert s["taninan"] is False and s["yukleme"] is None and "anlaşılamadı" in s["neden"]
    assert s["sayfalar"] == ["Sayfa1"] and s["basliklar"] == ["Ad", "Soyad", "Şehir"]


@pytest.mark.parametrize("icerik, ad, parca", [(b"", AD, "boş"), (b"bu excel degil", "not.txt", "Yalnız"), (b"PK bozuk", AD, "geçerli")])
def test_okunamayan_dosya_hata_firlatmaz(icerik, ad, parca):
    s = dt.tani(icerik, ad)
    assert s["taninan"] is False and parca in s["neden"]


def test_kisaltilmis_baslikli_dosya_akilli_eslemeyle_taninir_ve_not_duser():
    s = dt.tani(_sablon("06", lambda wb, ad: (dd.p_sade_ad(wb, ad), dd.ZOR_DUZEN["kisaltma"](wb, wb.sheetnames[0]))), AD)
    assert s["taninan"] and s["tur"] == "stokta_kalan" and any("tanındı" in n for n in s["notlar"]), s


def test_uc_birden_cok_dosyayi_sirasiyla_tanir(istemci):  # noqa: F811
    r = istemci.post("/api/v1/toplu-yukleme/tani", files=[("dosyalar", ("a" + ".xlsx", _f())), ("dosyalar", ("b" + ".xlsx", CANIAS["alim_detay"][0]())),
                                                           ("dosyalar", ("c" + ".xlsx", kitap([("S", [["Ad", "Soyad"], ["a", "b"]])])))])
    assert r.status_code == 200, r.text
    d = r.json()["dosyalar"]
    assert [x["dosya"][0] for x in d] == ["a", "b", "c"] and [x["taninan"] for x in d] == [True, True, False]
    assert d[0]["yukleme"] == {"tip": "smm_recete", "kaynak": None} and d[1]["yukleme"] == {"tip": "smm_kaynak", "kaynak": "alim"}


def test_uc_her_sablonu_yanit_semasina_sigdirir(istemci):  # noqa: F811
    """Servisin döndürdüğü her yükleme tipi uç şemasında da tanımlı olmalı (03.12.2026: gider dağıtım buradan yüklenir yapılınca uç 500 verdi)."""
    for no in SABLON_BEKLENEN:
        r = istemci.post("/api/v1/toplu-yukleme/tani", files=[("dosyalar", ("s" + no + ".xlsx", _sablon(no)))])
        assert r.status_code == 200, (no, r.text)
        d = r.json()["dosyalar"][0]
        assert d["tur"] == SABLON_BEKLENEN[no][0] and (d["yukleme"] is not None) == (d["tur"] in dt.BURADAN), (no, d)
    gider = istemci.post("/api/v1/toplu-yukleme/tani", files=[("dosyalar", ("g" + ".xlsx", _sablon("04")))]).json()["dosyalar"][0]
    assert gider["yukleme"] == {"tip": "gider_dagitim", "kaynak": None} and gider["gereken"] == ["calisma", "neden"]


def test_uc_hicbir_sey_yazmaz_ve_salt_okunur_sayilir(istemci):  # noqa: F811
    from backend.servisler import kimlik_servisi as ks
    assert ks.yazabilir_mi("satis", "POST", "/api/v1/toplu-yukleme/tani") is True
    istemci.post("/api/v1/toplu-yukleme/tani", files=[("dosyalar", ("a" + ".xlsx", _t()))])
    assert istemci.get("/api/v1/smm/receteler").json()["kayitlar"] == []


def test_adindan_taninan_aday_icerikten_taninana_ustundur():
    """Yazım hatalı başlıklı SMM üretim dosyası: başlıklar adından üretime benzer; sayım / şahit numune yalnız içerikten uyar.
    Dosya belirsiz sayılmaz, üretim olarak tanınır ve bu sayfadan yüklenebilir (03.12.2026 deneme turunda görüldü)."""
    s = dt.tani(_sablon("12", lambda wb, ad: (dd.p_sade_ad(wb, ad), dd.ZOR_DUZEN["yazim_hatasi"](wb, wb.sheetnames[0]))), AD)
    assert s["taninan"] and (s["tur"], s["kaynak"]) == ("smm_kaynak", "uretim"), s
    assert s["yukleme"] == {"tip": "smm_kaynak", "kaynak": "uretim"} and s["secenekler"] == []
    assert s["notlar"] and all("adının benzerliğinden" in n for n in s["notlar"])


def test_grafik_sayfali_ve_ic_yapisi_bozuk_dosya_tanimayi_dusurmez(monkeypatch):
    # 03.12.2026: grafik sayfası (chartsheet) olan kitap AttributeError ile 500 veriyor, birlikte bırakılan dosyalar da tanınmıyordu
    from openpyxl.chart import BarChart, Reference
    wb = Workbook()
    wb.active.append(["Ad", "Soyad"]); wb.active.append(["a", "b"])
    grafik = BarChart(); grafik.add_data(Reference(wb.active, min_col=1, min_row=1, max_row=2))
    wb.create_chartsheet("Grafik", 0).add_chart(grafik)
    b = BytesIO(); wb.save(b)
    s = dt.tani(b.getvalue(), AD)
    assert s["taninan"] is False and s["sayfalar"] == ["Sheet"], s   # grafik sayfası veri sayfası sayılmaz, dosya okunur
    # tanıyıcılardan biri beklenmeyen bir istisna verirse: o dosya 'okunamadı' döner, istisna dışarı çıkmaz
    monkeypatch.setattr(dt, "_tani", lambda *a: (_ for _ in ()).throw(KeyError("beklenmeyen")))
    s = dt.tani(b.getvalue(), AD)
    assert s["taninan"] is False and "okunamadı" in s["neden"]
