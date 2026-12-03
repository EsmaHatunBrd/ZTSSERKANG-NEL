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
