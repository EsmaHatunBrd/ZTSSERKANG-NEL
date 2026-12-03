# Risksiz Yükleme — Plan 1: Onay Kapıları (Kural 3, 2, 1)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tahmine dayanan ya da eksik kalan hiçbir veri, kullanıcı açıkça onaylamadan veritabanına yazılmasın.

**Architecture:** Üç kural da **sunucuda** zorlanır, arayüz yalnız kullanıcıyı doğru onaya götürür. Kural 2 ve 3 mevcut "satır kaybı onayı" düzenini izler (onaysız istek 409 / 422, onayla yeniden gönderilir). Kural 1 ortak eşleştiricide (`excel_ortak.baslik_satirini_bul`) tek noktadan uygulanır: yazan isteklerde akıllı tahmin kapalıdır, yalnız adla ya da kayıtlı eşlemeyle okunur.

**Tech Stack:** FastAPI, SQLAlchemy, pytest · React, TypeScript, vitest, msw

**Spec:** `docs/12-03-2026-risksiz-yukleme-tasarim.md` (Kural 2 kararı 03.12.2026: **açık onay**). Kural 4 (mutabakat) ayrı plandır: Plan 2.

## Global Constraints

- Para tutarları asla float ile tutulmaz; Decimal ya da tam sayı kuruş.
- Hesap mantığına dokunulmaz; mevcut Excel parite testleri değişmeden geçmelidir.
- `veri/` klasörü ve kökteki Excel dosyaları açılmaz, değiştirilmez. `.xlsx`, `.db`, `docs/ozel`, `docs/aktarim`, `docs/briefler` commit'lenmez.
- Emin olunmayan muhasebe kuralı tahmin edilmez; "doğrulanmalı" diye işaretlenir.
- Yeni dosya adları `MM-DD-YYYY-aciklayici-ad` biçimindedir. Arayüz metinleri Türkçedir.
- Testler: backend `.venv\Scripts\python -m pytest <dosya> -q`; arayüz `frontend/` içinde `npx vitest run <dosya>` ve `npx tsc --noEmit -p .`. Tam backend koşusu ~22 dk sürer; yalnız planın sonunda bir kez, arka planda.
- `frontend/src/api/sema.d.ts` elle güncellenir (şemaya eklenen her alan için).
- Değişen arayüz dosyası `npx prettier --write --print-width 140 <dosya>` ile biçimlenir (yalnız değişen dosya).
- Her görev kendi commit'iyle biter; mesaj Türkçe, son satır `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Dosya haritası

| Dosya | Sorumluluk | Görev |
|---|---|---|
| `backend/servisler/recete_agaci_aktarim_servisi.py` | Eksik reçeteli ürünü yazmayı reddeder | 1 |
| `frontend/src/sayfalar/aktar/ReceteAgaciAktar.tsx` | Eksik reçeteli ürünün kutusu kapalı | 1 |
| `backend/servisler/excel_ortak.py` | `sorunlu_onayi_denetle`, tahmin yasağı bağlamı | 2, 3 |
| `backend/servisler/smm_veri_servisi.py`, `smm_recete_servisi.py`, `backend/api/smm.py` | `sorunlu_onay` alanı | 2 |
| `frontend/src/api/sorgular/smm.ts`, `frontend/src/sayfalar/smm/SmmDosyaYukle.tsx`, `SmmVeri.tsx`, `SmmReceteler.tsx` | "N satır okunamadı" durumu ve açık onay | 2 |
| `backend/api/bagimliliklar.py`, `backend/servisler/dosya_tanima.py`, `yukleme_guvenligi.py`, `backend/api/toplu_yukleme.py`, `semalar.py` | Yazan istekte tahmin kapalı; `tahminli` ve `okuyucu` alanları | 3 |
| `frontend/src/sayfalar/smm/SmmDosyaYukle.tsx`, `SutunEslemeDiyalogu.tsx` | "Onay gerekiyor" durumu, "Sütunları onayla" | 3 |

---

### Task 1: Eksik reçeteli ürün yüklenemez (Kural 3)

**Files:**
- Modify: `backend/servisler/recete_agaci_aktarim_servisi.py` (`agac_uygula`)
- Modify: `frontend/src/sayfalar/aktar/ReceteAgaciAktar.tsx`
- Test: `tests/backend/test_recete_agaci_aktarim.py`, `frontend/src/sayfalar/aktar/ReceteAgaciAktar.test.tsx`

**Interfaces:**
- Consumes: önizleme yanıtındaki `urunler[].eksik_satir: int` (03.12.2026'da eklendi).
- Produces: `agac_uygula` eksik reçeteli ürün seçilirse `DogrulamaHatasi(kod="eksik_recete")` (HTTP 422).

- [ ] **Step 1: Başarısız backend testini yaz** (`tests/backend/test_recete_agaci_aktarim.py` sonuna)

```python
def test_eksik_receteli_urun_secilse_de_yazilmaz(istemci, oturum):
    c = istemci; sid = _senaryo(c)
    bozuk = [list(r) for r in T_AGAC]
    bozuk[2][7] = "yok"   # 03.001 altında ETK-1 miktarı okunamıyor
    r = _post(c, "uygula", _t(satirlar=bozuk), sid, neden="deneme", urunler="03.001")
    assert r.status_code == 422 and r.json()["kod"] == "eksik_recete" and "03.001" in r.json()["mesaj"]
    assert _aktif(oturum, "03.001", sid) is None   # hiçbir şey yazılmadı
```

- [ ] **Step 2: Çalıştır, kaldığını gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_recete_agaci_aktarim.py::test_eksik_receteli_urun_secilse_de_yazilmaz -q`
Expected: FAIL (durum kodu 200).

- [ ] **Step 3: Uygula** — `agac_uygula` içinde `olmayan` denetiminden hemen sonra:

```python
    eksik = [x["kod"] for x in on["urunler"] if x["eksik_satir"] and x["kod"] in secilen]
    if eksik:
        raise DogrulamaHatasi(f"Şu ürünlerin reçetesi eksik (ağacındaki bazı satırlar okunamadı): {liste_metni(eksik[:ORNEK_KOD])}. "
                              "Eksik reçete yüklenmez; Canias dökümünü düzeltip yeniden yükleyin.", {"urunler": eksik}, kod="eksik_recete")
```

- [ ] **Step 4: Backend testlerini çalıştır**

Run: `.venv\Scripts\python -m pytest tests/backend/test_recete_agaci_aktarim.py -q`
Expected: hepsi PASS.

- [ ] **Step 5: Başarısız arayüz testini yaz** (`ReceteAgaciAktar.test.tsx`, mevcut `describe` içine). Dosyadaki `urun`, `onizleIsleyici`, `kur`, `onizle`, `kutu` yardımcıları kullanılır; `onizleIsleyici`'nin ürün listesini parametreyle alan biçimi dosyada nasıl tanımlıysa öyle çağrılır.

```tsx
  it("eksik reçeteli ürün seçilemez: kutusu kapalıdır, toplu seçim onu almaz, nedeni satırda yazar", async () => {
    const u = userEvent.setup();
    sunucu.use(sonYuklemeYok, onizleIsleyici({ urunler: [urun("03.001", "Yeni Turşu", "yeni_urun"), urun("03.009", "Eksik Turşu", "yeni_urun", { eksik_satir: 2, secili: false })] }));
    kur();
    const bolge = await onizle(u);
    expect(kutu("03.009", "Eksik Turşu")).toBeDisabled();
    expect(within(bolge).getByText(/Reçete eksik: 2 satır okunamadı/)).toBeInTheDocument();
    await u.click(within(within(bolge).getByRole("group", { name: "Toplu seçim" })).getByRole("button", { name: /Reçetesi olmayanları seç/ }));
    expect(kutu("03.009", "Eksik Turşu")).not.toBeChecked();
    expect(kutu("03.001", "Yeni Turşu")).toBeChecked();
  });
```

(Toplu seçim düğmesinin tam adı dosyadaki `topluSec("recetesiz")` düğmesinin metnidir; testte o metin kullanılır.)

- [ ] **Step 6: Uygula** — `ReceteAgaciAktar.tsx`: ürün satırındaki seçim kutusuna `disabled={ayni || u.eksik_satir > 0}` ekle; `varsayilanSecim` süzgecine `&& !u.eksik_satir` ekle; `topluSec("farkli")` süzgecine `&& !u.eksik_satir` ekle; "Reçete eksik" metninin sonundaki cümleyi "Bu ürün yüklenemez; Canias dökümünü düzeltip yeniden yükleyin." yap.

- [ ] **Step 7: Arayüz testleri ve tip denetimi**

Run (frontend/): `npx vitest run src/sayfalar/aktar/ReceteAgaciAktar.test.tsx` ve `npx tsc --noEmit -p .`
Expected: PASS, tip hatası yok.

- [ ] **Step 8: Commit** — `git add` ile yalnız bu görevin dört dosyası; mesaj: `Toplu reçete: eksik reçeteli ürün yüklenemez`.

---

### Task 2: Okunamayan satırda açık onay (Kural 2)

**Files:**
- Modify: `backend/servisler/excel_ortak.py`, `backend/servisler/smm_veri_servisi.py` (`kaynak_yukle`), `backend/servisler/smm_recete_servisi.py` (`yukle`), `backend/api/smm.py` (`veri_yukle`, `recete_yukle`)
- Modify: `frontend/src/api/sorgular/smm.ts`, `frontend/src/api/sema.d.ts`, `frontend/src/sayfalar/smm/SmmDosyaYukle.tsx`, `SmmVeri.tsx`, `SmmReceteler.tsx`
- Test: `tests/backend/test_sorunlu_satir_onayi.py` (yeni), `frontend/src/sayfalar/smm/SmmDosyaYukle.test.tsx`

**Kapsam notu:** Fiyat Çalışması yüklemeleri (satın alma, fiyat listesi, üretim adetleri, gider dağıtım, stokta kalan, satış geçmişi, liste fiyatları) tek hatalı satırda dosyanın tamamını zaten reddediyor (arayüzde `engelleyen`). Bu görev, satırı atlayıp kalanını yazan iki yolu kapatır: SMM aylık kaynakları ve SMM reçete dökümü. Step 1'deki ilk test Fiyat Çalışması tarafındaki bu varsayımı doğrular; tutmuyorsa o okuyucu da bu göreve eklenir.

**Interfaces:**
- Produces: `excel_ortak.sorunlu_onayi_denetle(sorunlu: list, onay: bool) -> None` — sorunlu satır varken onay yoksa `CatismaHatasi(kod="sorunlu_satir_onayi", alanlar={"sorunlu": n})` (HTTP 409).
- Produces: `kaynak_yukle(..., sorunlu_onay: bool = False)`, `smm_recete_servisi.yukle(..., sorunlu_onay: bool = False)`; uçlarda `sorunlu_onay: bool = Form(False)`.
- Produces (arayüz): `useSmmVeriYukle` ve `useSmmReceteYukle` çağrı nesnesi `sorunluOnay?: boolean` alır ve form alanı `sorunlu_onay` olarak gönderir.

- [ ] **Step 1: Başarısız backend testlerini yaz** — `tests/backend/test_sorunlu_satir_onayi.py`. SMM kaynak dosyası ve dönem kurulumu için `tests/backend/test_smm_veri.py` içindeki mevcut yardımcılar (dönem açan ve şablon dosyası üreten işlevler) içe aktarılır; reçete için `tests/backend/test_recete_agaci_aktarim.py` içindeki `_t` ve `T_AGAC`.

```python
"""Kural 2 (docs/12-03-2026-risksiz-yukleme-tasarim.md): okunamayan satırı olan dosya açık onay olmadan yazılmaz."""
import pytest

from backend.servisler import excel_ortak as eo
from backend.servisler.hatalar import CatismaHatasi
from tests.backend.test_api import istemci, oturum  # noqa: F401  (fixture)


def test_denetim_isleyisi():
    eo.sorunlu_onayi_denetle([], False)                     # sorunlu yok: geçer
    eo.sorunlu_onayi_denetle([{"satir": 3}], True)          # onaylı: geçer
    with pytest.raises(CatismaHatasi) as h:
        eo.sorunlu_onayi_denetle([{"satir": 3}, {"satir": 9}], False)
    assert h.value.kod == "sorunlu_satir_onayi" and h.value.alanlar == {"sorunlu": 2}


def test_smm_recete_sorunlu_satirla_onaysiz_yazilmaz_onayla_yazilir(istemci, oturum):  # noqa: F811
    from backend.depo import modeller as m
    from tests.backend.test_recete_agaci_aktarim import T_AGAC, _t
    bozuk = [list(r) for r in T_AGAC]
    bozuk[2][7] = "yok"
    dosya = {"dosya": ("agac.xlsx", _t(satirlar=bozuk))}
    r = istemci.post("/api/v1/smm/receteler/yukle", files=dosya, headers={"X-Kullanici": "deneme"})
    assert r.status_code == 409 and r.json()["kod"] == "sorunlu_satir_onayi" and r.json()["alanlar"]["sorunlu"] == 1
    assert oturum.query(m.SmmCaniasRecete).count() == 0
    r = istemci.post("/api/v1/smm/receteler/yukle", files=dosya, data={"sorunlu_onay": "true"}, headers={"X-Kullanici": "deneme"})
    assert r.status_code == 200 and oturum.query(m.SmmCaniasRecete).count() > 0
    kayit = oturum.query(m.DegisiklikKaydi).filter_by(tablo="smm_recete", islem="toplu_yukle").one()
    assert kayit.yeni["sorunlu"] == 1 and kayit.yeni["sorunlu_onay"] is True
```

Üçüncü test aynı kalıpla SMM aylık kaynak için yazılır (`/api/v1/smm/donemler/{id}/veri/sayim`, bir satırın miktarı metin): onaysız 409 ve dönem kalemi yazılmamış; `sorunlu_onay=true` ile 200. Dönem ve dosya kurulumu `test_smm_veri.py` yardımcılarıyla yapılır.

- [ ] **Step 2: Çalıştır, kaldığını gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_sorunlu_satir_onayi.py -q`
Expected: FAIL (`sorunlu_onayi_denetle` yok).

- [ ] **Step 3: Ortak denetimi yaz** — `excel_ortak.py`, `satir_kaybi_denetle`'nin altına:

```python
def sorunlu_onayi_denetle(sorunlu: list, onay: bool) -> None:
    """Okunamayan (atlanacak) satırı olan dosya açık onay olmadan yazılmaz: 409 `sorunlu_satir_onayi`. Arayüz satırları gösterip
    "Bu N satır olmadan yükle" diye sorar ve `sorunlu_onay=true` ile yeniden gönderir."""
    if sorunlu and not onay:
        n = len(sorunlu)
        raise CatismaHatasi(f"Dosyada {n} satır okunamadı. Yüklerseniz bu satırlar yazılmaz ve veri eksik girer. "
                            "Dosyayı düzeltin ya da bu satırlar olmadan yüklemeyi açıkça onaylayın.",
                            alanlar={"sorunlu": n}, kod="sorunlu_satir_onayi")
```

- [ ] **Step 4: İki yükleme işlevine bağla**
  - `smm_veri_servisi.kaynak_yukle`: imzaya `sorunlu_onay: bool = False`; `satir_kaybi_denetle(...)` satırından hemen önce `eo.sorunlu_onayi_denetle(ozet.sorunlu, sorunlu_onay)`. İşlevin yazdığı `DegisiklikKaydi`'nın `yeni` sözlüğüne, sorunlu satır varsa `"sorunlu": len(ozet.sorunlu), "sorunlu_onay": True` eklenir.
  - `smm_recete_servisi.yukle`: imzaya `sorunlu_onay: bool = False`; `satir_kaybi_denetle(...)` satırından hemen önce `eo.sorunlu_onayi_denetle(ozet.sorunlu, sorunlu_onay)`; günlük sözlüğündeki `**({"sorunlu": len(ozet.sorunlu)} if ozet.sorunlu else {})` ifadesi `**({"sorunlu": len(ozet.sorunlu), "sorunlu_onay": True} if ozet.sorunlu else {})` olur.
  - `backend/api/smm.py`: `veri_yukle` ve `recete_yukle` imzalarına `sorunlu_onay: bool = Form(False)`; servis çağrısına `sorunlu_onay=sorunlu_onay` geçirilir; docstring'lere 409 `sorunlu_satir_onayi` yazılır.

- [ ] **Step 5: Backend testleri**

Run: `.venv\Scripts\python -m pytest tests/backend/test_sorunlu_satir_onayi.py tests/backend/test_smm_veri.py tests/backend/test_smm_recete.py tests/backend/test_dosya_tanima.py -q`
Expected: yeni testler PASS. Sorunlu satırlı dosyayı onaysız yükleyip 200 bekleyen mevcut testler artık kalır: her birine `sorunlu_onay` eklenir (davranış değişikliği bilerek).

- [ ] **Step 6: Başarısız arayüz testini yaz** (`SmmDosyaYukle.test.tsx`, "SMM Dosya Yükle" `describe` içine). `alimOnizleme` fixture'ında bir sorunlu satır vardır.

```tsx
  it("okunamayan satırı olan dosya açık onay verilene kadar yüklenmez; onay sunucuya sorunlu_onay olarak gider", async () => {
    const k = kur([alim]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Alimlar.xlsx");
    const a = await satir("Alimlar.xlsx");
    expect(await within(a).findByText("1 satır okunamadı")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    await userEvent.click(within(a).getByRole("button", { name: "Bu 1 satır olmadan yükle" }));
    const onay = await screen.findByRole("dialog", { name: "1 satır yazılmayacak. Emin misiniz?" });
    await userEvent.click(within(onay).getByRole("button", { name: "Evet, bu satırlar olmadan yükle" }));
    expect(await within(a).findByText("1 satır atlanacak")).toBeInTheDocument();
    await hepsiniYukle(1);
    expect(await within(a).findByText(/Yüklendi:/)).toBeInTheDocument();
    expect(formlar.find((f) => "sorunlu_onay" in f)).toMatchObject({ sorunlu_onay: "true" });
    expect(k.istekler.filter((x) => x.startsWith("veri-yukle"))).toHaveLength(1);
  });
```

Bu değişiklikle, `alim` dosyasını onaysız yükleyen mevcut testler ("Hepsini yükle: iki dosyayı sırayla yükler…" gibi) sayaçta bir eksik görür: o testlerde `alimOnizleme` yerine sorunlu satırı olmayan bir kopya (`{ ...alimOnizleme, sorunlu: [] }`) kullanılır ya da onay adımı eklenir.

- [ ] **Step 7: Arayüzü uygula**
  - `api/sorgular/smm.ts`: `useSmmVeriYukle` ve `useSmmReceteYukle` çağrı nesnesine `sorunluOnay?: boolean`; doğruysa forma `sorunlu_onay=true` eklenir.
  - `SmmDosyaYukle.tsx`:
    - Kalıcı durum: `const [sorunluOnaylari, setSorunluOnaylari] = useKaliciDurum<Record<number, boolean>>("dosya-yukle:sorunlu-onay", {});` (dosya listeden çıkarılınca ve liste temizlenince o kayıt silinir).
    - `durum()` içinde `if (sorunlu > 0) return …` satırı şu olur:
      ```ts
      if (sorunlu > 0)
        return sorunluOnaylari[s.id]
          ? { etiket: `${sorunlu} satır atlanacak`, ton: "sari", hazir: true }
          : { etiket: `${sorunlu} satır okunamadı`, ton: "kirmizi", hazir: false };
      ```
    - Satırda, onay verilmemişse sorunlu satır listesinin altında `Bu ${sorunlu} satır olmadan yükle` düğmesi; `OnayDiyalogu` başlığı `${n} satır yazılmayacak. Emin misiniz?`, onay metni "Evet, bu satırlar olmadan yükle", gövdesinde "Bu satırlar yazılmaz; veri eksik girer. Onayınız günlüğe yazılır." ve mevcut `YuklemeOzetiKutusu` ile satır listesi.
    - `gonder()` içinde `veriYukle` ve `receteYukle` çağrılarına `sorunluOnay: sorunluOnaylari[s.id] === true`.
  - `SmmVeri.tsx` ve `SmmReceteler.tsx` (dosyanın kendi ekranı): yükleme hatası `kod === "sorunlu_satir_onayi"` ise mevcut satır kaybı onayıyla aynı düzende sorulur (başlık ve metinler yukarıdakiyle aynı); onaylanınca `sorunluOnay: true` ile yeniden gönderilir.
  - `sema.d.ts`: iki ucun form gövdesine `sorunlu_onay?: boolean`.

- [ ] **Step 8: Arayüz testleri ve tip denetimi**

Run (frontend/): `npx vitest run src/sayfalar/smm` ve `npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 9: Commit** — mesaj: `Okunamayan satırı olan dosya açık onay olmadan yüklenmez (SMM kaynakları ve reçete dökümü)`.

---

### Task 3: Tahminle tanınan dosyada onay (Kural 1)

**Files:**
- Modify: `backend/servisler/excel_ortak.py`, `backend/api/bagimliliklar.py`, `backend/servisler/yukleme_guvenligi.py`, `backend/servisler/dosya_tanima.py`, `backend/api/toplu_yukleme.py`, `backend/api/semalar.py`
- Modify: `frontend/src/api/sema.d.ts`, `frontend/src/sayfalar/smm/SmmDosyaYukle.tsx`, `frontend/src/sayfalar/smm/SutunEslemeDiyalogu.tsx`
- Test: `tests/backend/test_tahmin_onayi.py` (yeni), `frontend/src/sayfalar/smm/SmmDosyaYukle.test.tsx`

**Tasarımdan bilinçli sapma:** Tasarım belgesi "Sütunları onayla" düğmesinin her ekranda olmasını söylüyor. Bu planda düğme yalnız Dosya Yükle'dedir; dosyanın kendi ekranında (Veri Girişi, Veri Aktar, Reçeteler) tahminli dosya yüklenmek istenirse sunucu 422 `tahmin_onayi` döner ve mesaj kullanıcıyı Dosya Yükle'ye yönlendirir. Güvenlik aynıdır (yazılmaz); eşleme penceresi tek yerde kalır.

**Bilinen sonuç (kullanıcıya bildirildi):** Sütun eşlemesini yalnız Genel Direktör ve Muhasebe rolü kaydedebilir. Satın alma rolü tahminli bir dosyayı kendi başına onaylayamaz; muhasebeden bir kez onay gerekir.

**Interfaces:**
- Produces: `excel_ortak.tahmin_yasagi_ayarla(yasak: bool) -> None`; yasakken `baslik_satirini_bul(..., akilli=True)` akıllı tahmine düşerse `DogrulamaHatasi(kod="tahmin_onayi")`.
- Produces: `excel_ortak.akilli_tahmin_var_mi() -> bool` (okur ve sıfırlar): bu istekte akıllı tahmin kullanıldı mı.
- Produces: `YuklemeOzeti.tahminli: bool`, `TanimaSonucu.tahminli: bool`, `TanimaSonucu.okuyucu: str | None` (düz tablo adayının okuyucu kimliği; eşleme penceresi bununla açılır).

- [ ] **Step 1: Başarısız backend testlerini yaz** — `tests/backend/test_tahmin_onayi.py`

```python
"""Kural 1 (docs/12-03-2026-risksiz-yukleme-tasarim.md): tahminle tanınan sütun, kullanıcı onaylamadan yazan istekte kullanılmaz."""
import pytest

from backend.servisler import excel_ortak as eo
from backend.servisler.excel_ortak import Alan, KayitliEsleme
from backend.servisler.hatalar import DogrulamaHatasi

ALANLAR = [Alan("kod", ("Malzeme Kodu",)), Alan("miktar", ("Miktar",))]
TABLO = [["Stk No", "Miktar"], ["A-1", 10], ["A-2", 4], ["A-3", 7]]


@pytest.fixture(autouse=True)
def _temizle():
    yield
    eo.tahmin_yasagi_ayarla(False)
    eo.kayitli_eslemeleri_ayarla(None)
    eo.tahminleri_al()
    eo.akilli_tahmin_var_mi()


def test_onizlemede_tahmin_yapilir_ve_isaretlenir():
    e = eo.baslik_satirini_bul(TABLO, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun["kod"] == 0 and eo.akilli_tahmin_var_mi() is True and eo.akilli_tahmin_var_mi() is False


def test_yazan_istekte_tahmin_reddedilir():
    eo.tahmin_yasagi_ayarla(True)
    with pytest.raises(DogrulamaHatasi) as h:
        eo.baslik_satirini_bul(TABLO, ALANLAR, akilli=True, okuyucu="deneme")
    assert h.value.kod == "tahmin_onayi" and "Stk No" in h.value.mesaj


def test_kayitli_eslemeyle_yazan_istek_gecer_ve_tahminli_sayilmaz():
    eo.tahmin_yasagi_ayarla(True)
    eo.kayitli_eslemeleri_ayarla([KayitliEsleme("deneme", {"kod": "stkno"}, "esma")])
    e = eo.baslik_satirini_bul(TABLO, ALANLAR, akilli=True, okuyucu="deneme")
    assert e.sutun == {"kod": 0, "miktar": 1} and eo.akilli_tahmin_var_mi() is False


def test_adla_taninan_dosya_yasaktan_etkilenmez():
    eo.tahmin_yasagi_ayarla(True)
    assert eo.baslik_satirini_bul([["Malzeme Kodu", "Miktar"], ["A-1", 1]], ALANLAR, akilli=True).sutun == {"kod": 0, "miktar": 1}
```

Uçtan uca iki test daha eklenir (`istemci` fixture'ıyla, `tests/backend/test_dosya_eslemesi.py` içindeki `_kitap`, `_senaryo`, `_kaydet` yardımcıları kullanılarak): (a) başlığı kısaltılmış bir satın alma listesinde `/aktarim/satin-alma/onizle` 200 döner ve `ozet.tahminli` doğrudur, `/aktarim/satin-alma/uygula` 422 `tahmin_onayi` döner ve hiçbir fiyat yazılmaz; (b) eşleme kaydedildikten sonra aynı `uygula` 200 döner. Ayrıca `/toplu-yukleme/tani` yanıtında aynı dosya için `tahminli` doğru ve `okuyucu == "satin_alma"`.

- [ ] **Step 2: Çalıştır, kaldığını gör**

Run: `.venv\Scripts\python -m pytest tests/backend/test_tahmin_onayi.py -q`
Expected: FAIL (`tahmin_yasagi_ayarla` yok).

- [ ] **Step 3: Ortak eşleştiriciyi uygula** — `excel_ortak.py`:

```python
_TAHMIN_YASAK: contextvars.ContextVar = contextvars.ContextVar("excel_tahmin_yasak", default=False)
_AKILLI_KULLANILDI: contextvars.ContextVar = contextvars.ContextVar("excel_akilli_kullanildi", default=False)


def tahmin_yasagi_ayarla(yasak: bool) -> None:
    """Yazan isteklerde True: akıllı tahminle (ad benzerliği / içerik) tanınan sütun kullanılmaz; kullanıcı önce sütunları onaylar
    (onay kayıtlı eşleme olur). Önizleme ve tanıma isteklerinde False: tahmin yapılır ve `tahminli` diye işaretlenir."""
    _TAHMIN_YASAK.set(bool(yasak))


def akilli_tahmin_var_mi() -> bool:
    """Bu istekte akıllı tahmin kullanıldı mı; okununca sıfırlanır (önizleme özetindeki `tahminli`)."""
    v = _AKILLI_KULLANILDI.get()
    _AKILLI_KULLANILDI.set(False)
    return v
```

`baslik_satirini_bul` içinde, `akilli_eslestir` başarılı olduğu dalda (`if e is not None:` — ikinci olan) `_TAHMINLER.set(...)` satırından önce:

```python
                if _TAHMIN_YASAK.get():
                    raise DogrulamaHatasi("Bu dosyanın bazı sütunları tahminle tanındı: " + " ".join(e.tahminler) + " Yüklemeden önce "
                                          "Dosya Yükle ekranında 'Sütunları onayla' ile eşlemeyi onaylayın.", hata.alanlar, kod="tahmin_onayi")
                _AKILLI_KULLANILDI.set(True)
```

- [ ] **Step 4: Yasağı isteğe bağla** — `backend/api/bagimliliklar.py`, `kayitli_eslemeleri_bagla`:

```python
async def kayitli_eslemeleri_bagla(request: Request, s: OturumDep):
    from ..servisler import dosya_eslemesi, excel_ortak
    kutu = dosya_eslemesi.baglam_kur(s)
    # Yazan istekte (önizleme / tanıma gibi veri yazmayan POST'lar hariç) akıllı tahmin kapalıdır: bkz. excel_ortak.tahmin_yasagi_ayarla
    excel_ortak.tahmin_yasagi_ayarla(request.method in YAZMA_YONTEMLERI and not ks.salt_okunur_post_mu(request.method, request.url.path))
    try:
        yield
    finally:
        kutu[0] = None
        excel_ortak.tahmin_yasagi_ayarla(False)
```

`kimlik_servisi.py`'ye, `_SALT_OKUNUR_POST` tanımının altına `def salt_okunur_post_mu(yontem: str, yol: str) -> bool: return yontem == "POST" and bool(_SALT_OKUNUR_POST.search(yol.rstrip("/")))` eklenir; `yazabilir_mi` içindeki aynı ifade bu işlevi çağırır. (`YAZMA_YONTEMLERI` sabiti `bagimliliklar.py`'de dosyanın aşağısında tanımlıdır; `kayitli_eslemeleri_bagla`'nın üstüne taşınır.)

- [ ] **Step 5: `tahminli` ve `okuyucu` alanlarını ekle**
  - `yukleme_guvenligi.ozet()`: dönen sözlüğe `"tahminli": akilli_tahmin_var_mi()` (içe aktarım `tahminleri_al` ile aynı satırda).
  - `semalar.YuklemeOzeti`: `tahminli: bool = False`.
  - `dosya_tanima._sonuc`: yeni anahtar sözcük parametreleri `tahminli: bool = False, okuyucu: str | None = None`; sözlüğe eklenir. `_taninmadi` sözlüğüne `"tahminli": False, "okuyucu": None`.
  - `dosya_tanima._duz_tablo`: `uyan.append(...)` demetine yedinci öğe olarak aday döngüsündeki `okuyucu` eklenir; `kesin` açılırken alınır ve `_sonuc(..., tahminli=asama == "akilli", okuyucu=okuyucu)` çağrılır. Demet uzunluğu değiştiği için aynı işlevdeki `u[4]`, `u[5]` erişimleri ve iki açma satırı (`tur, ad, ekran, kaynak, tahminler, _ = kesin` ve `tur, ad, ekran, kaynak, _, _ = uyan[0]`) güncellenir.
  - `dosya_tanima.tani` ve `_duz_tablo` sonundaki `eo.tahminleri_al()` çağrılarının yanına `eo.akilli_tahmin_var_mi()` (bayrak sonraki işe sızmasın).
  - `toplu_yukleme.TanimaSonucu`: `tahminli: bool = False`, `okuyucu: str | None = None`.
  - SMM önizlemeleri `yukleme_guvenligi.ozet()` yerine `eo.Ozet` kullanıyorsa (bkz. `smm_excel_okuyucu.py:232`, `tahminleri_al()` çağrısı), o yanıt şemalarına da `tahminli: bool = False` eklenir ve aynı noktada `akilli_tahmin_var_mi()` ile doldurulur. Step 1'deki uçtan uca testlere SMM sayım önizlemesi için de bir `tahminli` doğrulaması eklenir.

- [ ] **Step 6: Backend testleri**

Run: `.venv\Scripts\python -m pytest tests/backend/test_tahmin_onayi.py tests/backend/test_akilli_esleme.py tests/backend/test_dosya_eslemesi.py tests/backend/test_dosya_tanima.py -q`
Expected: yeni testler PASS. Tahminli dosyayı doğrudan `uygula` / `yukle` ile yazıp 200 bekleyen mevcut testler kalır: her biri "önce eşleme kaydedilir, sonra yüklenir" biçimine çevrilir (davranış değişikliği bilerek).

- [ ] **Step 7: Başarısız arayüz testini yaz** (`SmmDosyaYukle.test.tsx`). Fixture: `const tahminli = { ...alim, dosya: "kisa.xlsx", bicim: "tablo", tahminli: true, okuyucu: "smm:sayim", notlar: ["'Stk' sütunu adının benzerliğinden tanındı → Malzeme Kodu. Önizlemeyi kontrol edin."] }`.

```tsx
  it("tahminle tanınan dosya 'Onay gerekiyor' olur, yüklemeye girmez; 'Sütunları onayla' eşleme penceresini açar", async () => {
    kur([tahminli]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("kisa.xlsx");
    const a = await satir("kisa.xlsx");
    expect(await within(a).findByText("Onay gerekiyor")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    await userEvent.click(within(a).getByRole("button", { name: "Sütunları onayla — kisa.xlsx" }));
    expect(await screen.findByRole("dialog", { name: /Sütunları eşle/ })).toBeInTheDocument();
  });
```

(Pencere açılınca `esleme/oner` ve `okuyucular` uçları çağrılır; dosyadaki mevcut eşleme testlerinin msw işleyicileri bu teste de eklenir.)

- [ ] **Step 8: Arayüzü uygula**
  - `sema.d.ts`: `TanimaSonucu`'na `tahminli: boolean` ve `okuyucu: string | null`; `YuklemeOzeti`'ne `tahminli: boolean`.
  - `SmmDosyaYukle.tsx`, `durum()`: `if (!s.t.yukleme) …` satırından hemen sonra
    ```ts
    if (s.t.tahminli) return { etiket: "Onay gerekiyor", ton: "sari", hazir: false };
    ```
    ve önizleme geldikten sonra (`if (o.hata) …` satırının altına) `if (o.fiyat?.ozet.tahminli || o.veri?.tahminli || o.recete?.tahminli) return { etiket: "Onay gerekiyor", ton: "sari", hazir: false };`
  - Satırda `t.eslenebilir` düğmesinin yanına: `s.t.tahminli` ise aynı düğme `Sütunları onayla` metni ve `aria-label={`Sütunları onayla — ${s.dosya.name}`}` ile; tıklanınca `setEslemeId(s.id)`. Altına kısa açıklama: "Bazı sütunlar tahminle tanındı. Bir kez onaylayın; aynı başlıklı dosyalar bir daha sorulmaz."
  - `SutunEslemeDiyalogu.tsx`: `Props`'a `okuyucu?: string | null`; verilirse "1. Bu dosya ne?" seçimi bu değerle başlar (kullanıcı değiştirebilir). `SmmDosyaYukle` pencereyi açarken `okuyucu={eslemeSatiri.t.okuyucu}` geçirir.
  - Kaydetme sonrası mevcut `onKaydedildi` akışı dosyayı yeniden tanıtır; dosya "kayıtlı eşlemeyle okundu" notuyla `tahminli: false` döner ve "Hazır" olur.

- [ ] **Step 9: Arayüz testleri ve tip denetimi**

Run (frontend/): `npx vitest run` ve `npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 10: Commit** — mesaj: `Tahminle tanınan dosya, sütunlar onaylanmadan yüklenmez`.

---

### Task 4: Uçtan uca doğrulama

**Files:**
- Modify: `frontend/e2e/12-03-2026-dosya-yukle-deneme-turu.cjs`, `frontend/e2e/12-03-2026-gercek-dosya-denemesi.cjs`

- [ ] **Step 1:** Tam backend koşusunu arka planda başlat: `.venv\Scripts\python -m pytest -q > test-dongusu/deneme/12-03-2026-tam-test-sonucu-4.txt 2>&1`. Expected: 0 kalan.
- [ ] **Step 2:** Arayüzü derle (`npm run build`), deneme sunucusunu (8051) durdur, `scripts/12-02-2026-e2e-hazirlik.py` ile geçici veritabanını sıfırla, sunucuyu yeniden başlat.
- [ ] **Step 3:** `12-03-2026-dosya-yukle-deneme-turu.cjs` turunu yeni davranışa göre güncelle: tahminli dosyalar "Onay gerekiyor" bekler ve tur onları eşleme penceresinden onaylar; sorunlu satırlı dosyada "Bu N satır olmadan yükle" adımı eklenir. Turu çalıştır. Expected: bütün adımlar GEÇTİ.
- [ ] **Step 4:** `12-03-2026-gercek-dosya-denemesi.cjs` betiğine stok raporu için "Bu 1 satır olmadan yükle" onayını ekle ve çalıştır. Expected: reçete ve alımlar doğrudan, stok raporu onaydan sonra yüklenir; sayılar 03.12.2026 denemesiyle aynıdır (1171 ürün, 32 alım kaydı, 247 sayım kaydı).
- [ ] **Step 5:** `kontrolcu` ajanına bağımsız kontrol yaptır: üç kuralın her biri için "onaysız istek yazıyor mu" sorusunu sunucuya doğrudan istek atarak denesin.
- [ ] **Step 6: Commit** — mesaj: `Tarayıcı turları onay kapılarına göre güncellendi`.
