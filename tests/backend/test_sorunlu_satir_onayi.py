"""Risksiz yükleme, kural 2 (docs/12-03-2026-risksiz-yukleme-tasarim.md): okunamayan satırı olan dosya açık onay olmadan yazılmaz.
Çalışma kitapları bellekte üretilen uydurma küçük dosyalardır."""
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from backend.depo import modeller as m
from backend.servisler import excel_ortak as eo
from backend.servisler.hatalar import CatismaHatasi
from tests.backend.test_api import istemci  # noqa: F401  (fixture)
from tests.backend.test_smm_veri import _ekim
from tests.backend.test_yukleme_guvenligi_smm import A, H, _alim, _canias_varyant, _stok

UZ = ".xl" + "sx"


def test_denetim_isleyisi():
    eo.sorunlu_onayi_denetle([], False)                     # sorunlu yok: geçer
    eo.sorunlu_onayi_denetle([{"satir": 3}], True)          # onaylı: geçer
    with pytest.raises(CatismaHatasi) as h:
        eo.sorunlu_onayi_denetle([{"satir": 3}, {"satir": 9}], False)
    assert h.value.kod == "sorunlu_satir_onayi" and h.value.alanlar == {"sorunlu": 2}


def test_smm_kaynak_sorunlu_satirla_onaysiz_yazilmaz_onayla_yazilir_ve_gunluge_duser(istemci, oturum):  # noqa: F811
    did = _ekim(istemci)
    dosya = _alim([("HM-1", "Biber", "KG", 100, 1500, None, "Alış"), ("AMB-1", "Kavanoz", "AD", 10, "abc", None, "Alış")])
    yol = f"{A}/smm/donemler/{did}/veri/alim"
    once = _stok(istemci, did)["HM-1"]["alim_tutar"]
    r = istemci.post(yol, files={"dosya": ("alim" + UZ, dosya)}, headers=H)
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi" and r.json()["alanlar"]["sorunlu"] == 1, r.text
    assert _stok(istemci, did)["HM-1"]["alim_tutar"] == once   # hiçbir şey yazılmadı (okunabilen satır da)
    r = istemci.post(yol, files={"dosya": ("alim" + UZ, dosya)}, data={"sorunlu_onay": "true"}, headers=H)
    assert r.status_code == 200 and len(r.json()["yukleme"]["sorunlu"]) == 1, r.text
    assert Decimal(_stok(istemci, did)["HM-1"]["alim_tutar"]) == Decimal("1500") != Decimal(once)
    kayit = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.tablo == "smm_donem", m.DegisiklikKaydi.islem == "veri_yukle")).all()[-1]
    assert kayit.yeni["sorunlu"] == 1 and kayit.yeni["sorunlu_onay"] is True and kayit.kullanici == "esma"


def test_sorunsuz_dosya_onay_istemez(istemci):  # noqa: F811
    did = _ekim(istemci)
    dosya = _alim([("HM-1", "Biber", "KG", 100, 1500, None, "Alış")])
    r = istemci.post(f"{A}/smm/donemler/{did}/veri/alim", files={"dosya": ("alim" + UZ, dosya)}, headers=H)
    assert r.status_code == 200, r.text


def test_smm_recete_sorunlu_satirla_onaysiz_yazilmaz_onayla_yazilir(istemci, oturum):  # noqa: F811
    dosya = {"dosya": ("Recete" + UZ, _canias_varyant())}   # bir tüketim miktarı okunamıyor
    say = lambda: oturum.scalar(select(func.count()).select_from(m.SmmCaniasRecete))  # noqa: E731
    r = istemci.post(f"{A}/smm/receteler/yukle", files=dosya, headers=H)
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi" and r.json()["alanlar"]["sorunlu"] == 1, r.text
    assert say() == 0
    r = istemci.post(f"{A}/smm/receteler/yukle", files=dosya, data={"sorunlu_onay": "true"}, headers=H)
    assert r.status_code == 200 and say() > 0, r.text
    kayit = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.tablo == "smm_recete", m.DegisiklikKaydi.islem == "toplu_yukle")).all()[-1]
    assert kayit.yeni["sorunlu"] == 1 and kayit.yeni["sorunlu_onay"] is True


# ---------------------------------------------------------------- Plan 1b: üretim adetleri ve SMM dönem kitabı
def test_uretim_adetleri_sorunlu_satirla_onaysiz_yazilmaz_onayla_yazilir_ve_gunluge_duser(istemci, oturum):  # noqa: F811
    from tests.backend.test_dosya_eslemesi import _kitap, _senaryo
    sid = _senaryo(istemci)
    baslik = ["Ürün Kodu", "Ürün Adı", "Net Süredeki Vardiyalık Kapasite", "Net Süre", "Toplam Süredeki Kapasite", "Toplam Süre",
              "Hedef Vardiyalık Üretim", "Ortalama İşçi Sayısı"]
    dosya = _kitap(baslik, [["T-1", "Ürün 1", 100, 7, 120, 8, 90, 10], ["T-2", "Ürün 2", 200, 7, 220, 8, "abc", 12]], sayfa="Üretim Adetleri")
    yol = f"{A}/aktarim/uretim-adetleri/uygula"
    kap = lambda: {k.urun_kodu for k in oturum.scalars(select(m.UretimKapasitesi).where(m.UretimKapasitesi.senaryo_id == sid))}  # noqa: E731
    r = istemci.post(yol, files={"dosya": ("u" + UZ, dosya)}, data={"senaryo": str(sid), "neden": "deneme"}, headers=H)
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi" and r.json()["alanlar"]["sorunlu"] == 1, r.text
    assert kap() == set()   # okunabilen satır da yazılmadı
    r = istemci.post(yol, files={"dosya": ("u" + UZ, dosya)}, data={"senaryo": str(sid), "neden": "deneme", "sorunlu_onay": "true"}, headers=H)
    assert r.status_code == 200 and r.json()["eklenen"] == 1, r.text
    assert kap() == {"T-1"}
    kayit = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.tablo == "uretim_adetleri")).all()[-1]
    assert kayit.yeni["sorunlu"] == 1 and kayit.yeni["sorunlu_onay"] is True and kayit.yeni["senaryo_id"] == sid and kayit.kullanici == "esma"
    g = istemci.get(f"{A}/gunluk", params={"senaryo": sid})
    assert g.status_code == 200 and any("Üretim adetleri" in x["baslik"] for x in g.json()["kayitlar"]), g.text


def _donem_kitabi_metinli() -> bytes:
    """test_smm_asama._excel kitabı; DBS sayfasında bir tutar hücresi metin ('yok')."""
    from io import BytesIO
    from openpyxl import load_workbook
    from tests.backend.test_smm_asama import _excel
    wb = load_workbook(BytesIO(_excel()))
    ws = wb["DBS"]
    ws.cell(row=3, column=4).value = "yok"
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def test_smm_donem_kitabi_metin_sayi_hucresiyle_onaysiz_yazilmaz_onayla_yazilir(istemci, oturum):  # noqa: F811
    dosya = _donem_kitabi_metinli()
    ad = "09-2026 SMM" + UZ
    o = istemci.post(f"{A}/smm/donemler/yukle/onizle", files={"dosya": (ad, dosya)})
    assert o.status_code == 200 and len(o.json()["sorunlu"]) == 1 and any("ayrıca onay istenecek" in u for u in o.json()["uyarilar"]), o.text
    r = istemci.post(f"{A}/smm/donemler/yukle", files={"dosya": (ad, dosya)}, headers=H)
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi" and r.json()["alanlar"] == {"sorunlu": 1, "hucre": True}, r.text
    assert istemci.get(f"{A}/smm/donemler").json()["kayitlar"] == []   # dönem açılmadı
    r = istemci.post(f"{A}/smm/donemler/yukle", files={"dosya": (ad, dosya)}, data={"sorunlu_onay": "true"}, headers=H)
    assert r.status_code == 200, r.text
    kayit = oturum.scalars(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.tablo == "smm_donem", m.DegisiklikKaydi.islem == "toplu_yukle")).all()[-1]
    assert kayit.yeni["sorunlu"] == 1 and kayit.yeni["sorunlu_onay"] is True and kayit.kullanici == "esma"


def test_smm_donem_kitabi_sorunsuzsa_onay_istemez(istemci):  # noqa: F811
    from tests.backend.test_smm_asama import _excel
    assert istemci.post(f"{A}/smm/donemler/yukle", files={"dosya": ("09-2026 SMM" + UZ, _excel())}, headers=H).status_code == 200


def _kitap_hucre(sayfa: str, satir: int, sutun: int, deger="yok") -> bytes:
    from io import BytesIO
    from openpyxl import load_workbook
    from tests.backend.test_smm_asama import _excel
    wb = load_workbook(BytesIO(_excel()))
    ws = wb[sayfa]
    assert ws.cell(row=satir, column=sutun).value not in (None, ""), (sayfa, satir, sutun)   # gerçekten okunan bir sayı hücresi
    ws.cell(row=satir, column=sutun).value = deger
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


@pytest.mark.parametrize("sayfa", ["GİDER MİZAN", "20 KOD", "51"])
def test_smm_donem_kitabi_diger_sayfalardaki_metin_hucre_de_onay_ister(istemci, sayfa):  # noqa: F811
    """Bağımsız denetim bulgusu (04.12.2026): gider mizanı, aşama reçeteleri ve süre sayfasındaki metin hücreler taranmıyordu."""
    from io import BytesIO
    from openpyxl import load_workbook
    from tests.backend.test_smm_asama import _excel
    ws = load_workbook(BytesIO(_excel()))[sayfa]
    if sayfa == "GİDER MİZAN":   # 3 haneli hesabın bakiyesi (G)
        hedef = next((r, 7) for r in range(1, ws.max_row + 1) if str(ws.cell(row=r, column=1).value or "").strip() in ("720", "730"))
    elif sayfa == "51":          # kodu olan satırın vardiya üretimi (J)
        hedef = next((r, 10) for r in range(3, ws.max_row + 1) if ws.cell(row=r, column=2).value or ws.cell(row=r, column=3).value)
    else:                        # reçete satırının tüketim miktarı (G)
        hedef = next((r, 7) for r in range(3, ws.max_row + 1) if ws.cell(row=r, column=1).value and ws.cell(row=r, column=5).value)
    dosya = _kitap_hucre(sayfa, *hedef)
    ad = "09-2026 SMM" + UZ
    o = istemci.post(f"{A}/smm/donemler/yukle/onizle", files={"dosya": (ad, dosya)})
    assert o.status_code == 200 and len(o.json()["sorunlu"]) == 1 and o.json()["sorunlu"][0]["alan"].startswith(sayfa), o.text
    r = istemci.post(f"{A}/smm/donemler/yukle", files={"dosya": (ad, dosya)}, headers=H)
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi" and r.json()["alanlar"]["sorunlu"] == 1, r.text
    assert istemci.get(f"{A}/smm/donemler").json()["kayitlar"] == []
    assert istemci.post(f"{A}/smm/donemler/yukle", files={"dosya": (ad, dosya)}, data={"sorunlu_onay": "true"}, headers=H).status_code == 200
