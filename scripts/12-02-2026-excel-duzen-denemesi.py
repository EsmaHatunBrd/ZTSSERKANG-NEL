"""Şablonlu yükleme ekranları için Excel düzeni çeşitleri denemesi (keşif aracı).

Her şablonun örnek verisiyle doldurulmuş kitabı on farklı düzene sokulur (başlık aşağıda, sütunlar ters, fazladan sütun, başka sayfa
adı, metin sayılar, kimlik sayfası yok, büyük harfli başlık ...) ve uygulamanın kendi okuyucusundan geçirilir. Sonuç tablosu: ok = düz
dosyayla aynı sayıda satır okundu, FARK = okundu ama satır sayısı farklı, RED = dosya reddedildi.

Bellek içi veritabanı kullanır; gerçek veritabanına ve şirket dosyalarına dokunmaz. Ara dosyalar sablonlar/_dogrulama/ altına yazılıp silinir.
Kullanım (proje kökünden):  .venv\\Scripts\\python.exe scripts\\12-02-2026-excel-duzen-denemesi.py
"""
import importlib.util
import os
import shutil
import sys
from decimal import Decimal
from pathlib import Path

os.environ["VERITABANI_URL"] = "sqlite://"   # güvenlik: varsayılan veritabanına hiçbir koşulda bağlanılmasın
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "sablonlar"))
_spec = importlib.util.spec_from_file_location("dogrula", KOK / "sablonlar" / "11-16-2026-dogrula.py")
dg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dg)

import uret  # noqa: E402
from backend import tohum  # noqa: E402
from backend.depo import modeller as m  # noqa: E402
from backend.depo.veritabani import Base, motor_olustur, oturum_fabrikasi  # noqa: E402
from backend.servisler import hesap_servisi as hs, import_servisi as imp  # noqa: E402

ARA = dg.ARA


def satirlar(ws) -> list[list]:
    return [list(r) for r in ws.iter_rows(values_only=True)]


def yaz(wb, ad: str, rows: list[list], yeni_ad: str | None = None) -> None:
    i = wb.sheetnames.index(ad)
    del wb[ad]
    ws = wb.create_sheet(yeni_ad or ad, i)
    for r in rows:
        ws.append(r)


def genis(rows: list[list]) -> list[list]:
    n = max((len(r) for r in rows), default=0)
    return [r + [None] * (n - len(r)) for r in rows]


def p_ust(n: int):
    def f(wb, ad):
        yaz(wb, ad, [["Rapor"]] * n + satirlar(wb[ad]))
    return f


def p_ters(wb, ad):
    yaz(wb, ad, [r[::-1] for r in genis(satirlar(wb[ad]))])


def p_ek(wb, ad):
    yaz(wb, ad, [[None] + r + [None] for r in genis(satirlar(wb[ad]))])


def p_ad(wb, ad):
    yaz(wb, ad, satirlar(wb[ad]), "Sheet1")


def p_metin(wb, ad):
    yaz(wb, ad, [[(str(v).replace(".", ",") if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for v in r]
                 for r in satirlar(wb[ad])])


def p_sade(wb, ad):
    for x in list(wb.sheetnames):
        if x != ad:
            del wb[x]


def p_sade_ad(wb, ad):
    p_sade(wb, ad)
    p_ad(wb, ad)


def p_buyuk(wb, ad):
    rows = satirlar(wb[ad])
    i = max(range(min(6, len(rows))), key=lambda k: sum(isinstance(v, str) for v in rows[k]))
    rows[i] = [v.upper() if isinstance(v, str) else v for v in rows[i]]
    yaz(wb, ad, rows)


def p_sonda(wb, ad):
    yaz(wb, ad, satirlar(wb[ad]) + [[None]] * 3)


def _baslik_no(rows: list[list]) -> int:
    return max(range(min(6, len(rows))), key=lambda k: sum(isinstance(v, str) for v in rows[k]))


def p_ara_baslik(wb, ad):
    """Çok sayfalı dökümlerdeki gibi başlık satırı verinin arasına yeniden girer."""
    rows = satirlar(wb[ad])
    yaz(wb, ad, rows[:-1] + [rows[_baslik_no(rows)]] + rows[-1:])


def p_tl(wb, ad):
    yaz(wb, ad, [[(str(v).replace(".", ",") + " TL" if isinstance(v, float) else v) for v in r] for r in satirlar(wb[ad])])


def p_sifir_nokta(wb, ad):
    """Birden küçük ondalıklar noktalı metin olarak ('0.195'): binlik sanılmamalı."""
    yaz(wb, ad, [[(f"{v:.3f}" if isinstance(v, float) and v < 1 else v) for v in r] for r in satirlar(wb[ad])])


DUZEN = {"ust_3": p_ust(3), "ust_10": p_ust(10), "ters": p_ters, "ek_sutun": p_ek, "sayfa_adi": p_ad, "metin_sayi": p_metin,
         "sade": p_sade, "sade_ad": p_sade_ad, "BUYUK": p_buyuk, "sonda_bos": p_sonda, "ara_baslik": p_ara_baslik, "TL_ekli": p_tl,
         "sifir_nokta": p_sifir_nokta}
def _basliklari_degistir(f):
    def p(wb, ad):
        rows = satirlar(wb[ad])
        i = _baslik_no(rows)
        rows[i] = [f(v) if isinstance(v, str) else v for v in rows[i]]
        yaz(wb, ad, rows)
    return p


_UNLU = set("aeıioöuüAEIİOÖUÜ")


def _kisalt(b: str) -> str:
    """'Malzeme Kodu' -> 'Mlzm Kd.' : her sözcükte ilk harften sonraki ünlüler atılır."""
    return " ".join((w[0] + "".join(c for c in w[1:] if c not in _UNLU) + ".") if len(w) > 3 else w for w in b.split())


def _yazim_hatasi(b: str) -> str:
    """'Malzeme Kodu' -> 'Malzme Kodu' : dört harften uzun her sözcüğün ortasından bir harf düşer."""
    return " ".join((w[:len(w) // 2] + w[len(w) // 2 + 1:]) if len(w) > 4 else w for w in b.split())


_sayac = iter(range(1, 10_000))
# Başlık adı eşlemesini zorlayan düzenler: sütun, adının benzerliğinden ve içeriğinden tanınmalı.
ZOR_DUZEN = {"kisaltma": _basliklari_degistir(_kisalt), "yazim_hatasi": _basliklari_degistir(_yazim_hatasi),
             "adsiz": _basliklari_degistir(lambda b: f"Sütun {next(_sayac)}")}

ATLA = {"04", "05", "09"}   # 04 / 05 sabit hücre düzeni (düzen değişikliği anlamı bozar); 09 ayrı testlerde denendi


def main(duzen: dict | None = None) -> int:
    duzen = DUZEN if duzen is None else duzen
    ARA.mkdir(exist_ok=True)
    engine = motor_olustur("sqlite://")
    Base.metadata.create_all(engine)
    s = oturum_fabrikasi(engine)()
    tohum.parametreleri_tohumla(s)
    sz = imp.sezon_getir_veya_olustur(s, "2026-2027")
    sen = m.Senaryo(sezon_id=sz.id, tur="fiyat_calismasi", ad="düzen denemesi", olusturan="deneme")
    s.add(sen)
    s.flush()
    c = {"sid": sen.id, "sen": sen}
    print(f"{'şablon':46s} " + " ".join(f"{k:>12s}" for k in duzen))
    ayrinti, kotu = [], 0
    try:
        for t in uret.SABLONLAR:
            f, beklenen = dg.DOGRULAYICI[t.no]
            if t.no == "06":
                for kod, ad, hacim in ((uret.URUN2[0], uret.URUN2[1], 720), (uret.URUN3[0], uret.URUN3[1], 370)):
                    hs.urun_kaydet(s, kod, ad, Decimal(hacim), "Kavanoz Hattı", "Turşu/Turşu", Decimal("0.3"))
                s.flush()
            if t.no == "10":
                d = m.SmmDonem(yil=2026, ay=11, olusturan="deneme")
                s.add(d)
                s.flush()
                c["donem"] = d.id
            hucre = []
            if t.no not in ATLA:
                for dad, pf in duzen.items():
                    wb = uret.kitap(t, dolu=True)
                    ad = wb.sheetnames[0]
                    try:
                        pf(wb, ad)
                        yol = ARA / f"{t.no}-{dad}.xlsx"
                        wb.save(yol)
                        sp = s.begin_nested()
                        ok, n, bilgi = dg.calistir(f, s, c, yol, False)
                        sp.rollback()
                    except Exception as e:   # deneme düzeneği hatası
                        ok, n, bilgi = False, None, f"DENEME HATASI {type(e).__name__}: {e}"
                    iyi = ok and n == beklenen
                    kotu += not iyi
                    hucre.append("ok" if iyi else ("FARK" if ok else "RED"))
                    if not iyi:
                        ayrinti.append(f"  {t.no} {dad}: okunan={n} beklenen={beklenen} · {bilgi[:260]}")
            print(f"{t.no} {t.baslik[:43]:43s} " + " ".join(f"{h:>12s}" for h in hucre))
            ok, n, bilgi = dg.calistir(f, s, c, dg.dolu(t), True)   # sonraki şablonların ihtiyaç duyduğu veriyi kur
            if not (ok and n == beklenen):
                print("   !! taban kurulamadı:", n, bilgi[:200])
    finally:
        s.close()
        shutil.rmtree(ARA, ignore_errors=True)
    print("\n".join(ayrinti))
    print(f"\nSorunlu hücre: {kotu}")
    return kotu


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
