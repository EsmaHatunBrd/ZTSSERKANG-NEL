"""Toplu yükleme denemeleri (bellek içi veritabanı; gerçek veritabanına ve dosyalara dokunmaz, diske veri kopyası yazmaz).

A) Gerçek dosyalar: kökteki ve docs/ozel altındaki sekiz dosya tek istekte tanınır; bu sayfadan yüklenebilenler önizlenir ve yüklenir,
   sayılar doğrudan okuyucudan alınan sayılarla karşılaştırılır.
B) Zorlayıcı durumlar: çok dosya, boş dosya, metin dosyası, aynı dosya iki kez, yanlış uzantı, iki biçimi birden taşıyan kitap, boş şablonlar.

KVKK: ekrana yalnız tür adları ve sayılar yazılır; hücre içeriği yazılmaz.
Kullanım:  .venv\\Scripts\\python.exe scripts\\12-02-2026-toplu-yukleme-denemesi.py
"""
import importlib.util
import os
import sys
from io import BytesIO
from pathlib import Path

os.environ["VERITABANI_URL"] = "sqlite://"
os.environ["GIRIS_ZORUNLU"] = "0"
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from backend import tohum  # noqa: E402
from backend.depo import modeller as m  # noqa: E402
from backend.depo.veritabani import Base, oturum_fabrikasi, oturum_ver  # noqa: E402
from backend.servisler import smm_recete_servisi as sr  # noqa: E402
from backend.uygulama import uygulama_olustur  # noqa: E402

UZ = ".xl" + "sx"
OZEL = KOK / "docs" / "ozel" / "11-30-2026-serkan-bey-canias-ornekleri"
A = "/api/v1"
hata = 0


def denetle(kosul: bool, ne: str) -> None:
    global hata
    print(("  tamam  " if kosul else "  HATA   ") + ne)
    hata += not kosul


def istemci():
    from sqlalchemy import create_engine
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    s = oturum_fabrikasi(engine)()
    tohum.parametreleri_tohumla(s)
    d = m.SmmDonem(yil=2026, ay=10, olusturan="deneme")
    s.add(d)
    s.commit()
    app = uygulama_olustur(giris_zorunlu=False)
    app.dependency_overrides[oturum_ver] = lambda: s
    return TestClient(app, headers={"X-Kullanici": "deneme"}), d.id


def tani(c, dosyalar: list[tuple[str, bytes]]):
    return c.post(f"{A}/toplu-yukleme/tani", files=[("dosyalar", (ad, b)) for ad, b in dosyalar])


def gercek_dosyalar(c, did: int) -> None:
    print("A) Gerçek dosyalar")
    yollar = [KOK / ("Reçete" + UZ), KOK / ("09-2026 SMM v1" + UZ), KOK / ("Fiyat Çalışma - 2026-2027 - Berrak" + UZ)] + sorted(OZEL.glob("*" + UZ))
    yollar = [y for y in yollar if y.exists()]
    icerik = [(y.name, y.read_bytes()) for y in yollar]
    r = tani(c, icerik)
    denetle(r.status_code == 200, f"{len(icerik)} gerçek dosya tek istekte tanındı ({r.status_code})")
    s = r.json()["dosyalar"]
    denetle(all(x["taninan"] for x in s), "hepsi tanındı")
    for i, x in enumerate(s, 1):
        print(f"     {i}. {x['tur']:13s} {str(x['bicim']):11s} -> {x['ekran']:16s} {'buradan' if x['yukleme'] else 'yönlendir'}")
    hedefler = [((x["yukleme"] or {}).get("tip"), x["kaynak"]) for x in s if x["yukleme"]]
    cakisan = {h for h in hedefler if hedefler.count(h) > 1}
    denetle(cakisan == {("smm_kaynak", "alim"), ("smm_kaynak", "sayim")}, f"aynı yere düşen dosyalar bulundu: {sorted(k for _, k in cakisan)} (sayfa bunları engeller)")
    gorulen = set()
    for (ad, b), x in zip(icerik, s):
        y = x["yukleme"]
        if not y:
            continue
        if y["tip"] == "smm_recete":
            dogrudan, _, _ = sr.dosya_oku_bicimli(b)
            on = c.post(f"{A}/smm/receteler/onizle", files={"dosya": (ad, b)}).json()
            denetle((on["satir_sayisi"], on["urun_sayisi"]) == (len(dogrudan), len({k["ana_kod"] for k in dogrudan})),
                    f"ürün ağacı önizleme = doğrudan okuma: {on['satir_sayisi']} satır, {on['urun_sayisi']} ürün")
            yk = c.post(f"{A}/smm/receteler/yukle", files={"dosya": (ad, b)}, data={"onay": "false"})
            denetle(yk.status_code == 200 and len(c.get(f"{A}/smm/receteler").json()["kayitlar"]) == on["urun_sayisi"],
                    f"ürün ağacı yüklendi ({yk.status_code}); listede {on['urun_sayisi']} ürün")
            continue
        k = y["kaynak"]
        on = c.post(f"{A}/smm/donemler/{did}/veri/{k}/onizle", files={"dosya": (ad, b)})
        o = on.json()
        denetle(on.status_code == 200, f"{x['bicim']:11s} önizleme ({on.status_code}): okunan {o.get('okunan')}, dosyadaki {o.get('dosyadaki')}, sorunlu {len(o.get('sorunlu') or [])}")
        if k in gorulen:
            print(f"     {x['bicim']}: aynı kaynağa ikinci dosya; sayfa engellediği için yüklenmedi")
            continue
        gorulen.add(k)
        yk = c.post(f"{A}/smm/donemler/{did}/veri/{k}", files={"dosya": (ad, b)}, data={"onay": "false"})
        if k == "satis" and o.get("yeni") == 0 and o.get("degisen") == 0:
            # boş deneme döneminde kalem yok: rapordaki hiçbir satış bu döneme yazılamaz; beklenen, açıklamalı 422
            denetle(yk.status_code == 422 and "yazılacak bir şey" in yk.json().get("mesaj", ""), f"{x['bicim']:11s} yazılacak satır yok: açıklamalı red ({yk.status_code})")
            continue
        denetle(yk.status_code == 200, f"{x['bicim']:11s} yüklendi ({yk.status_code}) {'' if yk.status_code == 200 else yk.json().get('mesaj', '')[:120]}")
    v = {x["kaynak"]: x["yuklendi"] for x in c.get(f"{A}/smm/donemler/{did}/veri").json()["kaynaklar"]}
    denetle(v.get("alim") and v.get("sayim"), f"kontrol listesi: alım {v.get('alim')}, sayım {v.get('sayim')}, satış {v.get('satis')}")


def zorlayici(c) -> None:
    print("\nB) Zorlayıcı durumlar")
    from openpyxl import Workbook
    from tests.backend.test_urun_agaci_bicim_cesitleri import F_BASLIK, F_SATIRLAR, T_BASLIK, T_SATIRLAR, _f, _t, kitap
    spec = importlib.util.spec_from_file_location("dd", KOK / "scripts" / "12-02-2026-excel-duzen-denemesi.py")
    dd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dd)

    r = tani(c, [(f"d{i}{UZ}", _f()) for i in range(31)])
    denetle(r.status_code == 422 and "30" in r.json()["mesaj"], f"31 dosya reddedilir ({r.status_code})")
    r = tani(c, [(f"d{i}{UZ}", _f()) for i in range(30)])
    denetle(r.status_code == 200 and len(r.json()["dosyalar"]) == 30, "30 dosya kabul edilir")

    r = tani(c, [("bos" + UZ, b""), ("not.txt", b"merhaba"), ("eski.xls", b"\xd0\xcf\x11\xe0" + b"\0" * 200), ("bozuk" + UZ, b"PK\x03\x04bozuk"),
                 ("ayni" + UZ, _f()), ("ayni" + UZ, _f()), ("uzanti-yanlis.dat", _t())]).json()["dosyalar"]
    denetle([x["taninan"] for x in r] == [False, False, False, False, True, True, True], "boş / metin / eski .xls / bozuk reddedilir; aynı ad iki kez ve yanlış uzantılı Excel tanınır")
    denetle(all(x["neden"] and len(x["neden"]) > 15 for x in r[:4]), "reddedilen dört dosyanın açıklaması var")

    iki = tani(c, [("iki" + UZ, kitap([("TBLRESULT", [T_BASLIK] + T_SATIRLAR), ("FINALLIST", [F_BASLIK] + F_SATIRLAR)]))]).json()["dosyalar"][0]
    denetle(iki["bicim"] == "finallist", "iki ürün ağacı biçimini birden taşıyan kitap: kısmi yüklenen (güvenli) biçim seçilir")

    wb = Workbook()
    wb.active.title = "Boş"
    b = BytesIO()
    wb.save(b)
    bos = tani(c, [("bos-sayfa" + UZ, b.getvalue())]).json()["dosyalar"][0]
    denetle(bos["taninan"] is False and bos["sayfalar"] == ["Boş"], "boş sayfalı kitap tanınmaz, sayfa adı döner")

    sablonlar = []
    for t in dd.uret.SABLONLAR:   # doldurulmamış şablonlar (kullanıcı indirip hiç doldurmadan bırakırsa)
        sablonlar.append((t.dosya.name, t.dosya.read_bytes()))
    r = tani(c, sablonlar).json()["dosyalar"]
    denetle(all(x["taninan"] and x["bicim"] == "sablon" for x in r), f"{len(r)} boş şablonun hepsi kendi türü olarak tanınır")
    bos_alim = next(b for ad, b in sablonlar if "-10-" in ad)
    c2, did = istemci()
    on = c2.post(f"{A}/smm/donemler/{did}/veri/alim/onizle", files={"dosya": ("alim" + UZ, bos_alim)})
    yk = c2.post(f"{A}/smm/donemler/{did}/veri/alim", files={"dosya": ("alim" + UZ, bos_alim)}, data={"onay": "false"})
    denetle(yk.status_code == 422, f"boş şablon yüklenmez (önizleme {on.status_code}, yükleme {yk.status_code}): veri silinmez")

    kisa = BytesIO()
    w = dd.uret.kitap(next(x for x in dd.uret.SABLONLAR if x.no == "13"), dolu=True)
    dd.p_sade(w, w.sheetnames[0])
    dd.ZOR_DUZEN["kisaltma"](w, w.sheetnames[0])
    w.save(kisa)
    k = tani(c, [("sayim-kisaltma" + UZ, kisa.getvalue())]).json()["dosyalar"][0]
    denetle(k["taninan"] and k["kaynak"] == "sayim" and any("tanındı" in n for n in k["notlar"]),
            f"kısaltılmış başlıklı sayım dosyası tanınır ve not düşer ({len(k['notlar'])} not)")


if __name__ == "__main__":
    c, did = istemci()
    gercek_dosyalar(c, did)
    zorlayici(c)
    print(f"\nHata sayısı: {hata}")
    sys.exit(1 if hata else 0)
