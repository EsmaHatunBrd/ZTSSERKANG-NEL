"""Uygulama içinden güncelleme: yalnız oturum açmış Genel Direktör; betik gerçek süreç olarak HİÇ başlatılmaz (başlatıcı taklit edilir)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.depo import modeller as m
from backend.servisler import guncelleme_servisi as gs
from backend.servisler import kimlik_servisi as ks
from backend.uygulama import uygulama_olustur
from tests.backend.test_kimlik import API, _istemci, uygulama  # noqa: F401  (fixture)

YENI = {"kurulu": "aaa1111", "kurulu_tarih": "15.12.2026", "son": "bbb2222", "guncel": False, "yenilik_sayisi": 1,
        "yenilikler": [{"tarih": "21.12.2026", "baslik": "Yeni sürüm"}], "engel": None}


@pytest.fixture
def baslatilan(monkeypatch, tmp_path):
    """Gerçek süreç başlatılmaz; komutlar listede toplanır. Günlük klasörü geçici dizinde açılır."""
    komutlar = []
    monkeypatch.setattr(gs, "_surec_baslat", komutlar.append)
    monkeypatch.setattr(gs, "_son_baslatma", None)
    monkeypatch.setattr(gs, "PROJE_KOKU", tmp_path)
    return komutlar


def test_surum_herkese_acik_guncelleme_giris_kapaliyken_kapali(oturum, baslatilan, monkeypatch):
    monkeypatch.setattr(gs, "durum", lambda: dict(YENI))
    from backend.depo.veritabani import oturum_ver
    app = uygulama_olustur(giris_zorunlu=False)
    app.dependency_overrides[oturum_ver] = lambda: oturum
    c = TestClient(app)
    r = c.get(f"{API}/sistem/surum")
    assert r.status_code == 200 and set(r.json()) == {"surum", "tarih"}
    assert c.get(f"{API}/sistem/guncelleme").status_code == 403    # giriş kapalı kurulumda kod çalıştıran uç kapalıdır
    assert c.post(f"{API}/sistem/guncelleme").status_code == 403
    assert baslatilan == []


def test_guncelleme_yalniz_genel_direktore_acik(uygulama, oturum, baslatilan, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gs, "durum", lambda: dict(YENI))
    ks.kullanici_olustur(oturum, "muhasebeci", "Muhasebe", "muhasebe", "gecici-sifre", sifre_degismeli=False)
    oturum.commit()
    c = _istemci(uygulama, "muhasebeci")
    assert c.get(f"{API}/sistem/surum").status_code == 200
    assert c.get(f"{API}/sistem/guncelleme").status_code == 403
    assert c.post(f"{API}/sistem/guncelleme").status_code == 403
    assert baslatilan == []
    assert _istemci(uygulama).post(f"{API}/sistem/guncelleme").status_code == 401   # girişsiz


def test_genel_direktor_durumu_gorur_baslatir_ve_gunluge_yazilir(uygulama, oturum, baslatilan, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gs, "durum", lambda: dict(YENI))
    c = _istemci(uygulama, "genel")
    d = c.get(f"{API}/sistem/guncelleme").json()
    assert (d["kurulu"], d["son"], d["guncel"], d["yenilikler"][0]["baslik"]) == ("aaa1111", "bbb2222", False, "Yeni sürüm")
    r = c.post(f"{API}/sistem/guncelleme")
    assert r.status_code == 202 and r.json()["baslatildi"] is True and r.json()["son"] == "bbb2222", r.text
    assert len(baslatilan) == 1
    komut = baslatilan[0]
    assert komut[:3] == ["cmd", "/c", "start"] and gs.BETIK in komut and "-GunlukDosyasi" in komut   # bağımsız pencere, sabit betik
    assert komut[-1].startswith("veri\\gunluk\\") and komut[-1].endswith("-guncelleme.txt")
    kayit = oturum.scalar(select(m.DegisiklikKaydi).where(m.DegisiklikKaydi.tablo == "sistem"))
    assert (kayit.islem, kayit.kullanici, kayit.eski, kayit.yeni["surum"]) == ("guncelle", "genel", {"surum": "aaa1111"}, "bbb2222")
    r = c.post(f"{API}/sistem/guncelleme")   # çift tıklama: ikinci kez başlatılmaz
    assert r.status_code == 409 and r.json()["kod"] == "guncelleme_suruyor" and len(baslatilan) == 1


@pytest.mark.parametrize("durum, kod", [({**YENI, "guncel": True, "yenilikler": [], "yenilik_sayisi": 0}, "zaten_guncel"),
                                        ({**YENI, "guncel": None, "engel": "GitHub'a ulaşılamadı."}, "guncelleme_engeli")])
def test_yeni_surum_yoksa_ya_da_engel_varsa_baslatilmaz(uygulama, baslatilan, monkeypatch, durum, kod):  # noqa: F811
    monkeypatch.setattr(gs, "durum", lambda: dict(durum))
    r = _istemci(uygulama, "genel").post(f"{API}/sistem/guncelleme")
    assert r.status_code == 409 and r.json()["kod"] == kod, r.text
    assert baslatilan == []


def _sahte_git(yanitlar: dict):
    """Komutun ilk kelimesine göre (kod, satırlar) döner; listede yoksa (0, [])."""
    def git(*arg, zaman_asimi=30):
        return yanitlar.get(arg[0], (0, []))
    return git


def test_durum_engelleri_ve_yenilik_listesi(monkeypatch, tmp_path):
    monkeypatch.setattr(gs, "PROJE_KOKU", tmp_path)
    monkeypatch.setattr(gs, "_git", _sahte_git({}))
    assert "betiği bu kurulumda yok" in gs.durum()["engel"]
    (tmp_path / "kurulum").mkdir()
    (tmp_path / gs.BETIK).write_text("x", encoding="utf-8")
    monkeypatch.setattr(gs, "_git", _sahte_git({"rev-parse": (128, [])}))
    assert "git deposu değil" in gs.durum()["engel"]
    monkeypatch.setattr(gs, "_git", _sahte_git({"status": (0, [" M README.md", " M a.py"])}))
    assert "elle değiştirilmiş 2 dosya" in gs.durum()["engel"]
    monkeypatch.setattr(gs, "_git", _sahte_git({"fetch": (1, [])}))
    assert "GitHub'a ulaşılamadı" in gs.durum()["engel"]

    def git(*arg, zaman_asimi=30):
        if arg[0] == "rev-parse":
            return 0, (["true"] if "--is-inside-work-tree" in arg else ["bbb2222" if arg[-1] == "origin/main" else "aaa1111"])
        if arg[0] == "merge-base":
            return 0, []
        if arg[0] == "log":
            return 0, ["21.12.2026|Tek tıkla güncelleme", "15.12.2026|Plan 2f-2g | düzeltmeler"]
        return 0, []
    monkeypatch.setattr(gs, "_git", git)
    d = gs.durum()
    assert (d["engel"], d["guncel"], d["son"], d["yenilik_sayisi"]) == (None, False, "bbb2222", 2)
    assert d["yenilikler"][1] == {"tarih": "15.12.2026", "baslik": "Plan 2f-2g | düzeltmeler"}   # başlıktaki '|' korunur
    monkeypatch.setattr(gs, "_git", lambda *arg, zaman_asimi=30: (0, ["true"] if "--is-inside-work-tree" in arg else
                                                                  (["ccc3333"] if arg[0] == "rev-parse" else [])))
    assert gs.durum()["guncel"] is True   # HEAD ile origin/main aynı commit
