"""Şablonlu yükleme ekranları (fiyat listeleri, üretim adetleri, stokta kalan, satış geçmişi, liste fiyatları, SMM kaynakları):
her şablonun örnek verisi 13 farklı Excel düzeninde okunur ve düz dosyayla aynı sayıda satır vermelidir.

Deneme düzeneği scripts/12-02-2026-excel-duzen-denemesi.py içindedir (elle de çalıştırılabilir; tabloyu ekrana basar)."""
import importlib.util
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]


def test_sablonlu_ekranlar_farkli_duzenleri_okur(capsys):
    spec = importlib.util.spec_from_file_location("duzen_denemesi", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
    dd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dd)
    sorunlu = dd.main()
    assert sorunlu == 0, capsys.readouterr().out
