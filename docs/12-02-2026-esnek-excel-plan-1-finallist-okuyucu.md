# Esnek Excel girişi, Plan 1: `FINALLIST` (BOMT05) ürün ağacı okuyucusu

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** SMM › Reçeteler ekranı, Canias'ın `BOMT05` ürün ağacı raporunu (sayfa `FINALLIST`) da olduğu gibi kabul eder; 01.12.2026 tarihli "şu sütunlar bulunamadı" hatası kapanır.

**Architecture:** Yeni, bağımsız bir okuyucu modülü `FINALLIST` dosyasını tanır ve mevcut `TBLRESULT` okuyucusunun ürettiği satır biçimine çevirir. `smm_recete_servisi` dosyayı önce bu okuyucuya sorar, tanımazsa bugünkü yola devam eder. `FINALLIST` dosyaları "kısmi" yüklenir: yalnız dosyadaki ürünlerin reçetesi değişir, diğerlerine dokunulmaz.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy, openpyxl, pytest. Arayüz: React + TypeScript, vitest.

**Spec:** `docs/12-02-2026-esnek-excel-girisi-tasarim.md` ("`FINALLIST` (BOMT05) okuyucusu" bölümü). Bu plan spec'in 1. fazının ilk parçasıdır; "Dosya Yükle" ekranı Plan 2'dedir.

## Global Constraints

- Sayılar Decimal ile tutulur; float ile hesap yapılmaz.
- `veri/` klasörü ve kökteki Excel dosyaları açılmaz, değiştirilmez. Testler dosyayı kodla üretir; şirket dosyası repoya girmez.
- Mevcut `TBLRESULT` yüklemesinin davranışı değişmez; `tests/backend/test_smm_recete.py` içindeki mevcut testler değişmeden geçer.
- Emin olunmayan muhasebe kuralı tahmin edilmez; kullanıcıya uyarı olarak gösterilir ("doğrulanmalı").
- Yeni dosya adları `MM-DD-YYYY-aciklayici-ad` biçimindedir (Python modülleri ve testler mevcut adlandırmayı izler).
- Commit yalnız kullanıcı isterse yapılır; plandaki commit adımları kullanıcı onayına bağlıdır. `.xlsx`, `.db`, `veri/` commit'lenmez.
- Testler: `.venv\Scripts\python -m pytest`. Arayüz: `cd frontend; npx vitest run; npx tsc --noEmit -p .; npm run lint`.

## Dosya yapısı

| Dosya | İş |
|---|---|
| `backend/servisler/urun_agaci_finallist.py` (yeni) | `FINALLIST` dosyasını tanır ve düz reçete satırlarına çevirir. Veritabanına dokunmaz. |
| `backend/servisler/smm_recete_servisi.py` (değişir) | Dosyayı okuyucuya yönlendirir; kısmi yükleme kapsamını uygular. |
| `backend/api/semalar.py` (değişir) | `SmmAnaReceteOnizleme` şemasına `bicim` ve `kapsam` alanları. |
| `tests/backend/test_urun_agaci_finallist.py` (yeni) | Okuyucu birim testleri. |
| `tests/backend/test_smm_recete.py` (değişir) | Uçtan uca: `FINALLIST` önizleme, kısmi yükleme, geri alma. |
| `frontend/src/sayfalar/smm/SmmReceteler.tsx` (değişir) | Açıklama metni ve kısmi yükleme bilgisi. |
| `frontend/src/api/sema.d.ts` (yeniden üretilir) | API tipleri. |

`FINALLIST` dosya yapısı (gerçek rapordan):

```
Ü.Ağacı Sev          | Ürün  Ağacı Tipi | Malzeme              | Açıklama       | Alternatif Numarası | Miktar  | Miktar Br. | Seçenek Açıklaması | Statu
03.004.001.002.00010 | 0 - 10.000.000   | 03.004.001.002.00010 | Biberiye 370   | 00                  | 1       | AD         |                    | 1      <- blok başlığı
0                    | 20-1             | 02.004.001.002.00001 | Biberiye 370   | 00                  | 1       | AD         |                    | 1      <- alt satır
0*                   | 30-2             | 20.40.450.000.0000   | Levha          | 00                  | 0.08333 | AD         |                    | 1      <- alt satır (yaprak)
02.004.001.002.00001 | 0 - 10.000.000   | 02.004.001.002.00001 | Biberiye 370   | 00                  | 1       | AD         |                    | 1      <- sonraki blok
1                    | 10-1             | 16.002.005.00266     | Sarı Biberiye  | 00                  | 0.19531 | KG         |                    | 1
16.002.005.00266     | 0 - 10.000.000   | 16.002.005.00266     | Sarı Biberiye  | 00                  | 0.19531 | KG         |                    | 1      <- blok başlığı, miktar 1 değil
2*                   | 10-8             | 10.002.005.00112     | Taze           | 00                  | 0.19013 | KG         |                    | 1
```

- Blok başlığı: ilk sütun ile `Malzeme` sütunu aynı kodu taşır.
- Alt satır: ilk sütun seviye numarasıdır (`0`, `1*`, `2`). `Ürün Ağacı Tipi` `satır no-kalem tipi` biçimindedir (`30-2` → satır 30, kalem tipi 2).
- Miktarlar en üst mamulün bir birimi başınadır (varsayım, doğrulanmalı). Ana ürün başına miktar = alt satır miktarı ÷ blok başlığı miktarı.
- Aynı alt ürünün bloğu dosyada birden çok kez geçebilir (çok ürünlü dosya); ilki alınır.

---

### Task 1: `FINALLIST` okuyucusu

**Files:**
- Create: `backend/servisler/urun_agaci_finallist.py`
- Test: `tests/backend/test_urun_agaci_finallist.py`

**Interfaces:**
- Consumes: `excel_ortak.baslik_anahtari`, `excel_ortak.sayi_cevir`, `smm_excel_okuyucu.Ozet`, `smm_excel_okuyucu.kod_metni`.
- Produces:
  - `taniyor_mu(wb) -> bool`
  - `oku(wb) -> tuple[list[dict], Ozet]`. Her satır sözlüğünün anahtarları: `ana_kod`, `ana_ad`, `alternatif`, `satir_no`, `kalem_tipi`, `malzeme_kod`, `malzeme_ad`, `miktar` (Decimal), `birim`, `fire_orani` (Decimal 0). `asama` anahtarı YOKTUR; Task 2'de servis ekler.
  - `BICIM = "finallist"`, `FIRE_UYARISI: str`

- [ ] **Step 1: Başarısız testi yaz**

`tests/backend/test_urun_agaci_finallist.py`:

```python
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
```

- [ ] **Step 2: Testin başarısız olduğunu gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_urun_agaci_finallist.py -q`
Expected: FAIL, `ImportError: cannot import name 'urun_agaci_finallist'`

- [ ] **Step 3: Okuyucuyu yaz**

`backend/servisler/urun_agaci_finallist.py`:

```python
"""Canias BOMT05 ürün ağacı raporu (sayfa 'FINALLIST'): seviyeli ağaç dökümünü düz reçete satırlarına çevirir.

Dosya blok blok ilerler. Blok başlığı: ilk sütun ile 'Malzeme' sütunu aynı kodu taşır (üst kalem). Altındaki satırlar o kalemin
tüketim satırlarıdır; ilk sütunda seviye numarası vardır ('0', '1*', '2'; '*' = alt ağacı yok, varsayım). Alt seviyedeki yarı mamul ve
salamuralar dosyanın devamında kendi bloklarıyla açılır.

Miktarlar en üst mamulün bir birimi başına verilir (varsayım, doğrulanmalı): ana ürün başına miktar = alt satır miktarı / blok başlığı
miktarı. Raporda fire sütunu yoktur: fire 0 alınır ve önizlemede uyarı gösterilir (doğrulanmalı).

Bu modül yalnız okur; veritabanına dokunmaz. Çıktı, smm_recete_servisi.dosya_oku'nun satır biçimidir ('asama' hariç; servis ekler)."""
from __future__ import annotations

import re
from decimal import Decimal

from .excel_ortak import baslik_anahtari, sayi_cevir
from .smm_excel_okuyucu import Ozet, kod_metni

BICIM = "finallist"
BASLIK_ARAMA = 30
HASSASIYET = Decimal("0.0000000001")
FIRE_UYARISI = ("Bu rapor (BOMT05 / FINALLIST) fire oranı içermiyor: fire 0 alındı. Miktarların fire dahil olup olmadığı "
                "muhasebeyle doğrulanmalı.")
MIKTAR_UYARISI = ("Miktarlar üst kalemin bir birimi başına çevrildi (alt satır miktarı ÷ üst kalem miktarı); "
                  "raporun en üst mamul başına miktar verdiği varsayıldı, doğrulanmalı.")

_SUTUNLAR = {"seviye": "Ü.Ağacı Sev", "tip": "Ürün Ağacı Tipi", "kod": "Malzeme", "ad": "Açıklama",
             "alternatif": "Alternatif Numarası", "miktar": "Miktar", "birim": "Miktar Br."}
_ZORUNLU = ("seviye", "tip", "kod", "miktar")
_SEVIYE = re.compile(r"^\d+\*?$")
_TIP = re.compile(r"^(\d+)\s*-\s*(\d+)$")


def _basligi_bul(ws) -> tuple[int, dict[str, int]] | None:
    """(başlık satırı (1 tabanlı), alan -> sütun sırası) ya da None."""
    for no, hucreler in enumerate(ws.iter_rows(max_row=BASLIK_ARAMA, values_only=True), start=1):
        anahtarlar = [baslik_anahtari(h) for h in hucreler or ()]
        sutun = {}
        for alan, ad in _SUTUNLAR.items():
            k = baslik_anahtari(ad)
            i = next((j for j, a in enumerate(anahtarlar) if a == k), None)
            if i is not None:
                sutun[alan] = i
        if all(a in sutun for a in _ZORUNLU):
            return no, sutun
    return None


def _sayfa(wb):
    for ws in wb.worksheets:
        b = _basligi_bul(ws)
        if b is not None:
            return ws, b[0], b[1]
    return None


def taniyor_mu(wb) -> bool:
    return _sayfa(wb) is not None


def _metin(v) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


def _alternatif(v) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer():
        return f"{int(v):02d}"   # Excel '00'ı sayı 0 yaptıysa: 0 -> '00', 1 -> '01'
    return kod_metni(v) or "00"


def oku(wb) -> tuple[list[dict], Ozet]:
    bulunan = _sayfa(wb)
    if bulunan is None:
        raise ValueError("FINALLIST başlığı bulunamadı; önce taniyor_mu ile denetleyin.")
    ws, baslik_satiri, sutun = bulunan

    def h(r: tuple, alan: str):
        i = sutun.get(alan)
        return r[i] if i is not None and i < len(r) else None

    ozet = Ozet(uyarilar=[FIRE_UYARISI, MIKTAR_UYARISI])
    out: list[dict] = []
    gorulen: set[tuple[str, str]] = set()
    ana: dict | None = None      # geçerli blok; None ise alt satırlar atlanır
    for no, r in enumerate(ws.iter_rows(min_row=baslik_satiri + 1, values_only=True), start=baslik_satiri + 1):
        r = tuple(r or ())
        if not any(x not in (None, "") for x in r):
            continue
        ilk, kod = _metin(h(r, "seviye")), kod_metni(h(r, "kod"))
        if not kod:
            continue
        if ilk == kod:   # blok başlığı
            alt = _alternatif(h(r, "alternatif"))
            miktar, hata = sayi_cevir(h(r, "miktar"), "Miktar")
            if (kod, alt) in gorulen:
                ana = None   # aynı kalemin ikinci açılımı: ilki alındı
                continue
            gorulen.add((kod, alt))
            if hata or miktar is None or miktar <= 0:
                ozet.sorun(no, kod, "Miktar", h(r, "miktar"), (hata or "Üst kalem miktarı boş ya da sıfır") + "; bu kalemin reçetesi yazılmadı")
                ozet.atlanan += 1
                ana = None
                continue
            ana = {"kod": kod, "ad": _metin(h(r, "ad")), "alternatif": alt, "miktar": miktar}
            continue
        if ana is None or not ilk or not _SEVIYE.match(ilk):
            continue
        ozet.okunan += 1
        miktar, hata = sayi_cevir(h(r, "miktar"), "Miktar")
        if miktar is None and hata is None:
            hata = "Miktar boş"
        if hata:
            ozet.sorun(no, f"{ana['kod']} / {kod}", "Miktar", h(r, "miktar"), hata + "; satır yazılmadı")
            ozet.atlanan += 1
            continue
        tip = _TIP.match(_metin(h(r, "tip")) or "")
        birim_miktar = miktar if ana["miktar"] == 1 else (miktar / ana["miktar"]).quantize(HASSASIYET).normalize()
        out.append({"ana_kod": ana["kod"], "ana_ad": ana["ad"], "alternatif": ana["alternatif"],
                    "satir_no": int(tip.group(1)) if tip else 0, "kalem_tipi": int(tip.group(2)) if tip else None,
                    "malzeme_kod": kod, "malzeme_ad": _metin(h(r, "ad")), "miktar": birim_miktar,
                    "birim": _metin(h(r, "birim")), "fire_orani": Decimal(0)})
    return out, ozet
```

- [ ] **Step 4: Testlerin geçtiğini gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_urun_agaci_finallist.py -q`
Expected: 7 passed.

`test_okur_ve_ana_urun_basina_miktara_cevirir` içindeki `D("0.95")` eşitliği tutmazsa (`sayi_cevir` float'tan uzun kuyruklu Decimal üretiyorsa) okuyucuda değil testte düzeltme yapılmaz: `sayi_cevir`'in float girdide ne döndürdüğü `backend/servisler/satis_okuyucu.py` içindeki `_sayi` işlevinden okunur ve bölme öncesi `miktar` ile `ana["miktar"]` aynı yolla elde edildiği için oran `quantize` sonrası `0.95` çıkmalıdır. Çıkmıyorsa dur ve bildir.

- [ ] **Step 5: Commit (kullanıcı onayıyla)**

```bash
git add backend/servisler/urun_agaci_finallist.py tests/backend/test_urun_agaci_finallist.py
git commit -m "Canias BOMT05 (FINALLIST) ürün ağacı okuyucusu"
```

---

### Task 2: Reçete servisinde biçim seçimi ve kısmi yükleme

**Files:**
- Modify: `backend/servisler/smm_recete_servisi.py` (`dosya_oku`, `_standart_ozet`, `onizle`, `_onizle`, `yukle`)
- Modify: `backend/api/semalar.py` (`SmmAnaReceteOnizleme`)
- Test: `tests/backend/test_smm_recete.py`

**Interfaces:**
- Consumes: Task 1'den `urun_agaci_finallist.taniyor_mu(wb) -> bool`, `urun_agaci_finallist.oku(wb) -> tuple[list[dict], Ozet]`, `urun_agaci_finallist.BICIM`.
- Produces:
  - `smm_recete_servisi.dosya_oku(icerik: bytes) -> tuple[list[dict], eo.Ozet]` (imza aynı kalır; iki biçimi de okur).
  - `smm_recete_servisi.dosya_oku_bicimli(icerik: bytes) -> tuple[list[dict], eo.Ozet, str]`; üçüncü değer `"tblresult"` ya da `"finallist"`.
  - Önizleme ve yükleme yanıtında iki yeni alan: `bicim: "tblresult" | "finallist"`, `kapsam: "tam" | "kismi"`.

Kural: `bicim == "finallist"` ise `kapsam == "kismi"`. Kısmi kapsamda yalnız dosyadaki (ürün, alternatif) çiftlerinin reçetesi silinip yeniden yazılır; dosyada olmayan ürünlere ve aynı ürünün dosyada olmayan alternatiflerine dokunulmaz, `kalkacak_urun` 0'dır, satır kaybı onayı istenmez. `TBLRESULT` için kapsam `"tam"`dır ve bugünkü davranış aynen sürer.

- [ ] **Step 1: Başarısız testleri yaz**

`tests/backend/test_smm_recete.py` dosyasının sonuna ekle:

```python
from tests.backend.test_urun_agaci_finallist import finallist  # noqa: E402


def test_finallist_onizle_ve_kismi_yukle(istemci):  # noqa: F811
    # önce TBLRESULT dökümü: 4 ürün (01-1, 02-1, 03-1, 03-2)
    assert istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("Reçete.xlsx", _canias())}).status_code == 200
    r = istemci.post(f"{A}/smm/receteler/onizle", files={"dosya": ("BOMT05_FINALLIST.xlsx", finallist())})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["bicim"] == "finallist" and o["kapsam"] == "kismi"
    assert o["urun_sayisi"] == 3                       # 03-1, 02-1, 16-1
    assert o["eklenecek_urun"] == 1                    # 16-1 yeni
    assert o["degisecek_urun"] == 2                    # 03-1 ve 02-1 içerik olarak farklı
    assert o["kalkacak_urun"] == 0                     # 01-1 ve 03-2 dosyada yok ama kalkmaz
    assert any("fire" in u.lower() for u in o["uyarilar"])
    assert any("yalnız dosyadaki" in u for u in o["uyarilar"])
    # yükleme: onay istemez (3 ürün < 4 ürünün yarısı değil ama kısmi kapsamda denetim yok), diğer ürünler durur
    r = istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("BOMT05_FINALLIST.xlsx", finallist())})
    assert r.status_code == 200, r.text
    kodlar = {x["ana_kod"] for x in istemci.get(f"{A}/smm/receteler").json()["kayitlar"]}
    assert kodlar == {"01-1", "02-1", "03-1", "03-2", "16-1"}
    d = istemci.get(f"{A}/smm/receteler/16-1").json()
    assert D_(d["alternatifler"][0]["satirlar"][0]["miktar"]) == D_("0.95")
    # dosyada yalnız '00' alternatifi var: 03-1'in '01' alternatifi korunur
    u = next(x for x in istemci.get(f"{A}/smm/receteler").json()["kayitlar"] if x["ana_kod"] == "03-1")
    assert u["alternatifler"] == ["00", "01"]


def test_finallist_tek_urun_dosyasi_digerlerini_silmez(istemci):  # noqa: F811
    assert istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("Reçete.xlsx", _canias(ekstra=True))}).status_code == 200
    once = {x["ana_kod"] for x in istemci.get(f"{A}/smm/receteler").json()["kayitlar"]}
    assert len(once) == 5
    r = istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("BOMT05_FINALLIST.xlsx", finallist())})
    assert r.status_code == 200, r.text                # 409 satir_kaybi_onayi DEĞİL
    sonra = {x["ana_kod"] for x in istemci.get(f"{A}/smm/receteler").json()["kayitlar"]}
    assert once <= sonra


def test_finallist_yuklemesi_geri_alinir(istemci):  # noqa: F811
    istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("Reçete.xlsx", _canias())})
    istemci.post(f"{A}/smm/receteler/yukle", files={"dosya": ("BOMT05_FINALLIST.xlsx", finallist())})
    assert istemci.post(f"{A}/smm/receteler/son-yuklemeyi-geri-al").status_code == 200
    v = istemci.get(f"{A}/smm/receteler").json()
    assert {x["ana_kod"] for x in v["kayitlar"]} == {"01-1", "02-1", "03-1", "03-2"}
    assert next(x for x in v["kayitlar"] if x["ana_kod"] == "03-1")["alternatifler"] == ["00", "01"]


def test_tblresult_yanitinda_bicim_ve_kapsam(istemci):  # noqa: F811
    o = istemci.post(f"{A}/smm/receteler/onizle", files={"dosya": ("Reçete.xlsx", _canias())}).json()
    assert o["bicim"] == "tblresult" and o["kapsam"] == "tam"
```

- [ ] **Step 2: Testlerin başarısız olduğunu gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_smm_recete.py -q`
Expected: 4 yeni test FAIL (ilk üçü 422 `eksik_sutun`, sonuncusu `KeyError: 'bicim'`); mevcut testler PASS.

- [ ] **Step 3: Şemaya alanları ekle**

`backend/api/semalar.py`, `class SmmAnaReceteOnizleme` içinde `ornek` satırından hemen sonra:

```python
    bicim: Literal["tblresult", "finallist"] = "tblresult"   # dosya biçimi: Canias düz döküm ya da BOMT05 seviyeli ağaç
    kapsam: Literal["tam", "kismi"] = "tam"                  # kismi: yalnız dosyadaki ürünler değişir, diğerlerine dokunulmaz
```

(`Literal` bu dosyada zaten içe aktarılmıştır; `SmmReceteKaynagiGiris` kullanıyor.)

- [ ] **Step 4: Servisi değiştir**

`backend/servisler/smm_recete_servisi.py`:

1. İçe aktarmalara ekle (`from . import yukleme_yedegi as yy` satırının altına):

```python
from . import urun_agaci_finallist as fl
```

2. `dosya_oku` işlevini şu iki işlevle değiştir (gövdesi aynen `_tblresult_oku` adına taşınır):

```python
BICIM_TBLRESULT = "tblresult"
KISMI_UYARISI = "Bu dosya ürün ağacı raporu (BOMT05): yalnız dosyadaki ürünlerin reçetesi değişir, diğer ürünlere dokunulmaz."


def dosya_oku_bicimli(icerik: bytes) -> tuple[list[dict], eo.Ozet, str]:
    """Dosyayı biçimine göre okur: BOMT05 seviyeli ağaç ('FINALLIST') ya da Canias düz döküm ('TBLRESULT'). Satır biçimi ikisinde aynıdır."""
    wb = eo.calisma_kitabi(icerik, MAKS_BAYT)
    try:
        if fl.taniyor_mu(wb):
            satirlar, ozet = fl.oku(wb)
            for x in satirlar:
                x["asama"] = asama_bul(x["ana_kod"])
            ozet.uyarilar.insert(0, KISMI_UYARISI)
            return satirlar, ozet, fl.BICIM
        satirlar, ozet = _tblresult_oku(wb)
        return satirlar, ozet, BICIM_TBLRESULT
    finally:
        wb.close()


def dosya_oku(icerik: bytes) -> tuple[list[dict], eo.Ozet]:
    satirlar, ozet, _ = dosya_oku_bicimli(icerik)
    return satirlar, ozet


def _tblresult_oku(wb) -> tuple[list[dict], eo.Ozet]:
    """Döküm satırları ve özet (okunan, atlanan, sorunlu). Sayıya çevrilemeyen / boş miktar ya da fire: satır sorunlu, yazılmaz."""
    o = eo.oku(wb, TANIM, [])
    ozet = eo.Ozet(uyarilar=list(o.uyarilar))
    out = []
    # ... eski dosya_oku gövdesindeki `for satir_no, r in o.satirlar:` döngüsü DEĞİŞMEDEN buraya gelir ...
    return out, ozet
```

Not: eski `dosya_oku` gövdesindeki `wb = eo.calisma_kitabi(...)`, `try:` ve `finally: wb.close()` satırları kaldırılır; `for` döngüsü ve `out.append({...})` satırları harfi harfine korunur.

3. `_onizle` imzasını ve gövdesini kapsam alacak şekilde değiştir. İmza:

```python
def _onizle(s: Session, yeni: list[dict], kismi: bool = False) -> dict:
```

Gövdede `eski = [...]` satırını şununla değiştir:

```python
    dosyadaki = {(x["ana_kod"], x["alternatif"]) for x in yeni}
    eski = [r for r in s.scalars(select(m.SmmAnaRecete))
            if r.ana_kod not in elle and (not kismi or (r.ana_kod, r.alternatif) in dosyadaki)]
    tum_eski_urun = s.scalar(select(func.count(func.distinct(m.SmmAnaRecete.ana_kod))).where(m.SmmAnaRecete.ana_kod.not_in(elle))) if elle \
        else s.scalar(select(func.count(func.distinct(m.SmmAnaRecete.ana_kod))))
```

Dönüş sözlüğünde `"mevcut_urun": len(eski_urun) + len(elle)` satırını şununla değiştir:

```python
            "mevcut_urun": (tum_eski_urun or 0) + len(elle),
```

(Kısmi kapsamda `eski_urun` yalnız dosyadaki ürünleri içerdiği için `kalkacak_urun` kendiliğinden 0 çıkar.)

4. `_standart_ozet` imzasını değiştir ve satır kaybı uyarılarını kısmi kapsamda bastır:

```python
def _standart_ozet(sonuc: dict, ozet: eo.Ozet, bicim: str = BICIM_TBLRESULT) -> dict:
    """Ürün bazında standart özet: yeni / değişen / aynı / silinecek ürün (elle korunanlar hariç)."""
    kismi = bicim == fl.BICIM
    ozet.yeni, ozet.degisen, ozet.silinecek = sonuc["eklenecek_urun"], sonuc["degisecek_urun"], sonuc["kalkacak_urun"]
    ozet.ayni = sonuc["_ortak_urun"] - sonuc["degisecek_urun"]
    if not sonuc["satir_sayisi"]:
        ozet.uyarilar.insert(0, "Dosyada okunabilen reçete satırı yok; bu dosya yüklenemez (mevcut reçeteler değişmez).")
    elif not kismi and sonuc["_eski_urun"] and sonuc["_yeni_urun"] < sonuc["_eski_urun"] / 2:
        ozet.uyarilar.insert(0, f"Dosyada {sonuc['_yeni_urun']} ürün var, mevcut reçetelerde {sonuc['_eski_urun']}; yüklemek için ayrıca onay istenecek.")
    if sonuc["kalkacak_urun"]:
        ozet.uyarilar.append(f"{sonuc['kalkacak_urun']} ürünün reçetesi dosyada yok; yüklenirse kalkar.")
    return {**{k: v for k, v in sonuc.items() if not k.startswith("_")}, **ozet.sozluk(), "bicim": bicim, "kapsam": "kismi" if kismi else "tam"}
```

5. `onizle`:

```python
def onizle(s: Session, icerik: bytes) -> dict:
    yeni, ozet, bicim = dosya_oku_bicimli(icerik)
    return decimal_str(_standart_ozet(_onizle(s, yeni, kismi=bicim == fl.BICIM), ozet, bicim))
```

6. `yukle` içinde ilk üç satırı ve silme / ekleme satırlarını değiştir:

```python
    yeni, ozet, bicim = dosya_oku_bicimli(icerik)
    kismi = bicim == fl.BICIM
    sonuc = _onizle(s, yeni, kismi=kismi)
    # satır yoksa 0 (red); yalnız elle korunan ürünler varsa 1 sayılır (red değil, kayıp onayı). Kısmi kapsamda kayıp olmaz: mevcut 0 sayılır.
    satir_kaybi_denetle(0 if kismi else sonuc["_eski_urun"], max(sonuc["_yeni_urun"], 1) if yeni else 0, onay, "ürün")
```

`yedek = yy.yedek_kaydet(...)` çağrısı DEĞİŞMEZ (tüm Canias kopyasını ve tüm elle olmayan reçeteleri yedekler; geri alma tam durumu geri yazar, kısmi yüklemede de doğrudur). Yalnız `ozet=` metni biçimi belirtir:

```python
        ozet=f"{'Ürün ağacı raporu (kısmi)' if kismi else 'Canias ürün ağacı'}: {sonuc['urun_sayisi']} ürün, {sonuc['satir_sayisi']} satır",
```

Dört silme / ekleme satırını şununla değiştir:

```python
    if kismi:
        for kod, alt in sorted({(x["ana_kod"], x["alternatif"]) for x in yeni}):
            s.execute(delete(m.SmmCaniasRecete).where(m.SmmCaniasRecete.ana_kod == kod, m.SmmCaniasRecete.alternatif == alt))
            if kod not in elle:
                s.execute(delete(m.SmmAnaRecete).where(m.SmmAnaRecete.ana_kod == kod, m.SmmAnaRecete.alternatif == alt))
    else:
        s.execute(delete(m.SmmCaniasRecete))
        s.execute(delete(m.SmmAnaRecete).where(m.SmmAnaRecete.ana_kod.not_in(elle)) if elle else delete(m.SmmAnaRecete))
    s.add_all(m.SmmCaniasRecete(olusturan=kullanici, **x) for x in yeni)
    s.add_all(m.SmmAnaRecete(olusturan=kullanici, **x) for x in yeni if x["ana_kod"] not in elle)
```

`DegisiklikKaydi`'nin `yeni=` sözlüğüne `"bicim": bicim` eklenir. Son satır:

```python
    return decimal_str(_standart_ozet(sonuc, ozet, bicim))
```

- [ ] **Step 5: Testlerin geçtiğini gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_smm_recete.py tests/backend/test_urun_agaci_finallist.py tests/backend/test_yukleme_guvenligi_smm.py tests/backend/test_musavir_excel_smm.py -q`
Expected: hepsi PASS (4 yeni test dahil).

`test_yanlis_dosya_reddedilir` hâlâ 422 ve mesajında "Canias" geçmelidir: SMM dönem Excel'i `FINALLIST` olarak tanınmamalıdır. Tanınıyorsa `_ZORUNLU` imzası gevşektir; dur ve bildir.

- [ ] **Step 6: Tüm backend testleri**

Run: `.venv\Scripts\python -m pytest -q`
Expected: hepsi PASS (01.12.2026 itibarıyla 781 test + bu plandaki 11 yeni test).

- [ ] **Step 7: Commit (kullanıcı onayıyla)**

```bash
git add backend/servisler/smm_recete_servisi.py backend/api/semalar.py tests/backend/test_smm_recete.py
git commit -m "SMM reçeteleri: BOMT05 (FINALLIST) raporu kısmi kapsamla yüklenir"
```

---

### Task 3: Ekran metni ve API tipleri

**Files:**
- Modify: `frontend/src/sayfalar/smm/SmmReceteler.tsx:91` (açıklama metni) ve önizleme bölümü
- Regenerate: `frontend/src/api/sema.d.ts`
- Test: `frontend/src/sayfalar/smm/SmmYukleme.test.tsx` (mevcut "Reçeteler: önizlemede sorunlu satırlar…" testinin altına)

**Interfaces:**
- Consumes: Task 2'den önizleme yanıtındaki `bicim` ve `kapsam` alanları.
- Produces: kullanıcıya görünen metinler; başka görev bunlara dayanmaz.

- [ ] **Step 1: API tiplerini yeniden üret**

Uygulama 8000 portunda çalışırken (yeni backend koduyla yeniden başlatılmış olmalı):

Run: `cd frontend; npm run api:tipler`
Expected: `src/api/sema.d.ts` içinde `SmmAnaReceteOnizleme` altında `bicim` ve `kapsam` alanları görünür (`git diff --stat` yalnız bu dosyayı ve yalnız bu alanları göstermelidir; başka fark çıkarsa dur ve bildir).

- [ ] **Step 2: Başarısız testi yaz**

`frontend/src/sayfalar/smm/SmmYukleme.test.tsx` dosyasında, son `describe` bloğunun içine ("Reçeteler: önizlemede sorunlu satırlar…" testinden sonra) ekle:

```tsx
  it("Reçeteler: ürün ağacı raporunda (BOMT05) yalnız dosyadaki ürünlerin güncelleneceğini söyler", async () => {
    const recete = {
      satir_sayisi: 5,
      urun_sayisi: 3,
      asama: { "20": 1, "40": 1, "50": 1 },
      alternatifli_urun: 0,
      mevcut_urun: 4,
      eklenecek_urun: 1,
      kalkacak_urun: 0,
      degisecek_urun: 2,
      korunan: [],
      ornek: [],
      bicim: "finallist",
      kapsam: "kismi",
      ...{ okunan: 5, yeni: 1, degisen: 2, ayni: 0, silinecek: 0, atlanan: 0, sorunlu: [] },
      uyarilar: ["Bu rapor (BOMT05 / FINALLIST) fire oranı içermiyor: fire 0 alındı."],
    };
    sunucu.use(
      http.get(`${T}/smm/donemler`, () => HttpResponse.json({ kayitlar: [] })),
      http.get(`${T}/smm/receteler`, () =>
        HttpResponse.json({ son_yukleme: null, asama_sayilari: {}, alternatifli_urun: 0, kayitlar: [] }),
      ),
      http.get(`${T}/smm/receteler/son-yukleme`, () => HttpResponse.json({ son: null })),
      http.post(`${T}/smm/receteler/onizle`, () => HttpResponse.json(recete)),
    );
    kurSayfa(<SmmReceteler />);
    await userEvent.upload(await screen.findByLabelText("Reçete dosyası"), new File(["x"], "BOMT05_FINALLIST.xlsx"));
    await userEvent.click(screen.getByRole("button", { name: "Önizle" }));
    const on = await screen.findByRole("region", { name: "Önizleme" });
    expect(within(on).getByText("Yalnız dosyadaki 3 ürün güncellenecek; diğer reçetelere dokunulmaz.")).toBeInTheDocument();
    expect(within(on).getByLabelText("Yükleme özeti")).toHaveTextContent("Silinecek:0");
  });
```

- [ ] **Step 3: Testin başarısız olduğunu gör**

Run: `cd frontend; npx vitest run src/sayfalar/smm/SmmYukleme.test.tsx`
Expected: yeni test FAIL ("Unable to find an element with the text: Yalnız dosyadaki 3 ürün güncellenecek…").

- [ ] **Step 4: Ekranı değiştir**

`frontend/src/sayfalar/smm/SmmReceteler.tsx`:

1. 91. satırdaki açıklama metnini değiştir:

```tsx
            Canias'tan alınan reçete dökümü (TBLRESULT) ya da ürün ağacı raporu (BOMT05 / FINALLIST). Dökümde tüm reçeteler dosyadakilerle
            değiştirilir; ürün ağacı raporunda yalnız dosyadaki ürünler güncellenir. Ürünlerde seçtiğiniz alternatif korunur.
```

2. Önizleme bölümünde (`role="region" aria-label="Önizleme"`), `<OnizlemeOzeti o={o} />` ile `<YuklemeOzetiKutusu` arasına ekle (`o` önizleme yanıtıdır):

```tsx
          {o.kapsam === "kismi" && (
            <p className="rounded-md border border-dashed px-3 py-2 text-sm">
              Yalnız dosyadaki {o.urun_sayisi} ürün güncellenecek; diğer reçetelere dokunulmaz.
            </p>
          )}
```

- [ ] **Step 5: Testler, tip denetimi, lint**

Run: `cd frontend; npx vitest run src/sayfalar/smm; npx tsc --noEmit -p .; npm run lint`
Expected: hepsi temiz. Biçimlendirme: yalnız değişen dosyaya `npx prettier --write --print-width 140 src/sayfalar/smm/SmmReceteler.tsx`.

- [ ] **Step 6: Gerçek dosyayla elle deneme**

Arayüz derlenir (`cd frontend; npm run build`), uygulama yeniden başlatılır. SMM › Reçeteler ekranında Serkan Bey'in gönderdiği `BOMT05_FINALLIST.xlsx` dosyası seçilir ve Önizle'ye basılır.
Expected: hata yok; önizleme 5 ürün (03.004…, 02.004…, 16.002…, 01.004…, 15.012…) ve 18 satır gösterir; fire ve "yalnız dosyadaki ürünler" uyarıları görünür. Yükle'den sonra bu ürünler listede görünür, diğer reçeteler durur; "Son yüklemeyi geri al" önceki duruma döndürür.

Aynı ürün `Reçete.xlsx` (TBLRESULT) dökümünde de varsa iki kaynağın miktarları karşılaştırılır ve sonuç spec'teki "Doğrulanmalı" maddesine not edilir. Miktarlar tutmuyorsa (bölme varsayımı yanlışsa) yükleme yapılmaz; dur ve bildir.

- [ ] **Step 7: Commit (kullanıcı onayıyla)**

```bash
git add frontend/src/sayfalar/smm/SmmReceteler.tsx frontend/src/sayfalar/smm/SmmYukleme.test.tsx frontend/src/api/sema.d.ts
git commit -m "SMM Reçeteler: ürün ağacı raporu (BOMT05) için kısmi yükleme bilgisi"
```

---

## Sonraki planlar (bu planın kapsamı dışında)

- **Plan 2:** "Dosya Yükle" ekranı ve tanıma ucu. Sunucu dosyayı tanır ve hedefini söyler; sayfa her dosya için mevcut önizleme ve yükleme uçlarını çağırır (yeni bir "uygula" ucu gerekmez). Spec bu ayrıntıyla güncellenir.
- **Plan 3:** Tanınmayan dosya için eşleme ekranı ve eşlemenin hatırlanması.
- **Plan 4:** Fiyat Çalışması'na ürün ağacından toplu reçete.
