"""Canias BOMT05 ürün ağacı raporu ('FINALLIST'): tanıma ve düz reçete satırlarına çevirme."""
from decimal import Decimal as D
from io import BytesIO
from openpyxl import Workbook, load_workbook
from backend.servisler import urun_agaci_finallist as fl

BASLIK = ["Ü.Ağacı Sev", "Ürün  Ağacı Tipi", "Malzeme", "Açıklama", "Alternatif Numarası", "Miktar", "Miktar Br.", "Seçenek Açıklaması", "Statu"]


def finallist(ekstra_satirlar: list[list] | None = None, bos_ust_satir: int = 0) -> bytes:
    """Gerçek raporun yapısında küçük bir ağaç: 03-1 (mamul) -> 02-1 (yarı mamul) -> 16-1 (turşu, miktar 0,2) -> HM-1."""
    wb = Workbook()
    ws = wb.active
    ws.title = "FINALLIST"
    for _ in range(bos_ust_satir):
        ws.append([None])
    ws.append(BASLIK)
    ws.append(["03-1", "0 - 10.000.000", "03-1", "Biber 370 etiketli", "00", 1, "AD", None, 1])
    ws.append(["0", "20-1", "02-1", "Biber 370", "00", 1, "AD", None, 1])
    ws.append(["0*", "50-2", "ETK-1", "Etiket", "00", 1, "AD", None, 1])
    ws.append(["02-1", "0 - 10.000.000", "02-1", "Biber 370", "00", 1, "AD", None, 1])
    ws.append(["1", "10-1", "16-1", "Biber turşu", "00", 0.2, "KG", None, 1])
    ws.append(["1*", "20-2", "AMB-1", "Kavanoz", "00", 1, "AD", None, 1])
    ws.append(["16-1", "0 - 10.000.000", "16-1", "Biber turşu", "00", 0.2, "KG", None, 1])
    ws.append(["2*", "10-8", "HM-1", "Taze biber", "00", 0.19, "KG", None, 1])
    for r in ekstra_satirlar or []:
        ws.append(r)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _wb(icerik: bytes):
    return load_workbook(BytesIO(icerik), read_only=True, data_only=True)


def test_taniyor():
    assert fl.taniyor_mu(_wb(finallist())) is True
    assert fl.taniyor_mu(_wb(finallist(bos_ust_satir=3))) is True   # başlık ilk satırda olmak zorunda değil


def test_tblresult_dosyasini_tanimaz():
    wb = Workbook()
    wb.active.title = "TBLRESULT"
    wb.active.append(["Alternatif Numarası", "Malzeme Kodu", "Tüketim Malzeme Kodu", "Tüketim Miktarı", "Fire Oranı"])
    b = BytesIO()
    wb.save(b)
    assert fl.taniyor_mu(_wb(b.getvalue())) is False


def test_okur_ve_ana_urun_basina_miktara_cevirir():
    satirlar, ozet = fl.oku(_wb(finallist()))
    assert [(x["ana_kod"], x["malzeme_kod"]) for x in satirlar] == [
        ("03-1", "02-1"), ("03-1", "ETK-1"), ("02-1", "16-1"), ("02-1", "AMB-1"), ("16-1", "HM-1")]
    assert ozet.okunan == 5 and ozet.atlanan == 0 and ozet.sorunlu == []
    ilk = satirlar[0]
    assert ilk == {"ana_kod": "03-1", "ana_ad": "Biber 370 etiketli", "alternatif": "00", "satir_no": 20, "kalem_tipi": 1,
                   "malzeme_kod": "02-1", "malzeme_ad": "Biber 370", "miktar": D("1"), "birim": "AD", "fire_orani": D("0")}
    # 16-1 bloğunun başlık miktarı 0,2: HM-1 = 0,19 / 0,2 = 0,95 (1 kg turşu başına)
    assert satirlar[4]["miktar"] == D("0.95")
    assert fl.FIRE_UYARISI in ozet.uyarilar


def test_ayni_blok_ikinci_kez_gelirse_atlanir():
    tekrar = [["16-1", "0 - 10.000.000", "16-1", "Biber turşu", "00", 0.4, "KG", None, 1],
              ["2*", "10-8", "HM-1", "Taze biber", "00", 0.38, "KG", None, 1]]
    satirlar, ozet = fl.oku(_wb(finallist(ekstra_satirlar=tekrar)))
    assert len([x for x in satirlar if x["ana_kod"] == "16-1"]) == 1
    assert ozet.okunan == 5


def test_sayiya_cevrilemeyen_miktar_sorunlu_listelenir():
    bozuk = [["04-1", "0 - 10.000.000", "04-1", "Yeni ürün", "00", 1, "AD", None, 1],
             ["0*", "10-2", "ETK-1", "Etiket", "00", "yok", "AD", None, 1],
             ["0*", "20-2", "AMB-1", "Kavanoz", "00", 1, "AD", None, 1]]
    satirlar, ozet = fl.oku(_wb(finallist(ekstra_satirlar=bozuk)))
    assert [(x["ana_kod"], x["malzeme_kod"]) for x in satirlar][-1] == ("04-1", "AMB-1")
    assert ozet.atlanan == 1 and len(ozet.sorunlu) == 1 and ozet.sorunlu[0]["kod"] == "04-1 / ETK-1"


def test_blok_basligi_miktari_sifirsa_blok_atlanir():
    sifir = [["05-1", "0 - 10.000.000", "05-1", "Sıfır ürün", "00", 0, "AD", None, 1],
             ["0*", "10-2", "ETK-1", "Etiket", "00", 1, "AD", None, 1]]
    satirlar, ozet = fl.oku(_wb(finallist(ekstra_satirlar=sifir)))
    assert not [x for x in satirlar if x["ana_kod"] == "05-1"]
    assert ozet.atlanan == 1 and ozet.sorunlu[0]["kod"] == "05-1"


def test_alternatif_sayi_olarak_gelirse_iki_haneye_cevrilir():
    alt = [["06-1", "0 - 10.000.000", "06-1", "Alt ürün", 1, 1, "AD", None, 1],
           ["0*", "10-2", "ETK-1", "Etiket", 1, 1, "AD", None, 1]]
    satirlar, _ = fl.oku(_wb(finallist(ekstra_satirlar=alt)))
    assert satirlar[-1]["alternatif"] == "01"
