import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { GirisKullanicisi, Rol } from "@/api/sorgular/kimlik";
import { OturumSaglayici } from "@/bilesenler/GirisKapisi";
import { sunucu } from "@/test/msw/sunucu";
import { kurSayfa } from "@/test/kur-ayarlar";
import SmmDosyaYukle from "./SmmDosyaYukle";

// Dosya Yükle › "Sütunları eşle": tanınmayan dosyada okuyucu + sütun seçimi, kaydet → yalnız o dosya yeniden tanınır; kayıtlı eşlemeler.

// jsdom + msw çok parçalı gövdeyi okuyamıyor: `oner` isteğinin form alanları formVerisi çağrısından yakalanır.
const formlar = vi.hoisted(() => [] as Record<string, unknown>[]);
vi.mock("@/api/sorgular/aktar", async (asil) => {
  const m = await asil<typeof import("@/api/sorgular/aktar")>();
  return {
    ...m,
    formVerisi: (a: Parameters<typeof m.formVerisi>[0]) => {
      formlar.push(a);
      return m.formVerisi(a);
    },
  };
});

beforeAll(() => sunucu.listen());
afterEach(() => {
  sunucu.resetHandlers();
  formlar.length = 0;
  vi.restoreAllMocks();
});
afterAll(() => sunucu.close());

const T = "*/api/v1";
const bos = { tur: null, ad: null, bicim: null, alan: null, ekran: null, ekran_adi: null, kaynak: null, yukleme: null };
const liste = { gereken: [], notlar: [], secenekler: [], sayfalar: ["Sayfa1"] };
const NEDEN = "Bu dosyanın hangi veri olduğu anlaşılamadı. Başlık satırındaki sütun adları bilinen hiçbir düzene uymuyor.";
const eslenebilir = {
  ...bos,
  ...liste,
  ...{ dosya: "Bilinmeyen.xlsx", taninan: false, neden: NEDEN, basliklar: ["Stok No", "Tarih", "B.Fyt", "Cari"], eslenebilir: true },
};
const eslenemez = {
  ...bos,
  ...liste,
  ...{ dosya: "Notlar.xlsx", taninan: false, neden: "Bu dosya biçimi henüz tanınmıyor.", basliklar: [], eslenebilir: false },
};
const KAYITLI_NOT = "'B.Fyt' sütunu kayıtlı eşlemeyle okundu → Fiyat (kaydeden: Test Kullanıcı, 02.12.2026).";
const taninmis = {
  ...bos,
  ...liste,
  ...{ dosya: "Bilinmeyen.xlsx", taninan: true, tur: "satis_gecmisi", ad: "Satış geçmişi", bicim: "tablo", alan: "fiyat" },
  ...{ ekran: "satis_gecmisi", ekran_adi: "Fiyat Çalışması › Satış Geçmişi", yukleme: { tip: "satis_gecmisi", kaynak: null } },
  ...{ sayfalar: [], basliklar: [], neden: null, eslenebilir: false, notlar: [KAYITLI_NOT] },
};

const alan = (ad: string, gorunen: string, zorunlu: boolean, tur: string) => ({ ad, gorunen, zorunlu, tur });
const satisAlanlari = [
  alan("urun_kodu", "Ürün Kodu", true, "kod"),
  alan("tarih", "Tarih", true, "tarih"),
  alan("fiyat", "Fiyat", true, "para"),
  alan("musteri", "Müşteri", false, "metin"),
];
const okuyucular = [
  {
    ...{ kimlik: "satis_gecmisi", ad: "Satış geçmişi", ekran: "satis_gecmisi", ekran_adi: "Fiyat Çalışması › Satış Geçmişi" },
    alanlar: satisAlanlari,
  },
  {
    ...{ kimlik: "smm:sayim", ad: "Sayım", ekran: "smm_veri", ekran_adi: "Maliyet Muhasebesi › Veri Girişi › Sayım" },
    alanlar: [alan("kod", "Malzeme Kodu", true, "kod")],
  },
];
const sutun = (sira: number, baslik: string, ornekler: string[], tur_tahmini: string | null) => ({
  ...{ sira, baslik, anahtar: baslik.toLowerCase(), ornekler, tur_tahmini },
});
const oneri = {
  ...{ okuyucu: "satis_gecmisi", okuyucu_adi: "Satış geçmişi", sayfa: "Sayfa1", baslik_satiri: 2 },
  sutunlar: [
    sutun(0, "Stok No", ["U-1", "U-2"], "kod"),
    sutun(1, "Tarih", ["01.10.2026"], "tarih"),
    sutun(2, "B.Fyt", ["12,50", "13,00"], "para"),
    sutun(3, "Cari", ["Müşteri A"], "metin"),
  ],
  alanlar: [
    { ...satisAlanlari[0], onerilen_sira: 0, oneri_nedeni: "benzer_ad" },
    { ...satisAlanlari[1], onerilen_sira: 1, oneri_nedeni: "tam" },
    { ...satisAlanlari[2], onerilen_sira: null, oneri_nedeni: null },
    { ...satisAlanlari[3], onerilen_sira: 3, oneri_nedeni: "icerik" },
  ],
};
const kayit = {
  ...{ kimlik: 4, okuyucu: "satin_alma", okuyucu_adi: "Satın alma fiyat listesi" },
  ...{ ekran_adi: "Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi" },
  ...{ basliklar: { fiyat: "B.Fyt" }, gorunen: { fiyat: "Bütçe Birim Fiyatları" }, olusturan: "Deneme Kullanıcı" },
  tarih: "2026-12-01T09:30:00Z",
};

interface Secenek {
  /** Eşleme kaydı 422 döner. */
  kaydet?: "hata";
  /** Kayıtlı eşlemeler (silinince liste boşalır). */
  kayitlar?: unknown[];
}

function kur(secenek: Secenek = {}) {
  const k = { istekler: [] as string[], govdeler: [] as unknown[], kayitlar: secenek.kayitlar ?? [] };
  sunucu.use(
    http.get(`${T}/smm/donemler`, () => HttpResponse.json({ kayitlar: [] })),
    // İlk tanıma: bırakılan iki dosya; sonraki (eşleme sonrası, tek dosya): artık tanınmış.
    http.post(`${T}/toplu-yukleme/tani`, () => {
      k.istekler.push("tani");
      const ilk = k.istekler.filter((x) => x === "tani").length === 1;
      return HttpResponse.json({ dosyalar: ilk ? [eslenebilir, eslenemez] : [taninmis] });
    }),
    http.get(`${T}/toplu-yukleme/okuyucular`, () => {
      k.istekler.push("okuyucular");
      return HttpResponse.json({ okuyucular });
    }),
    http.post(`${T}/toplu-yukleme/esleme/oner`, () => {
      k.istekler.push("oner");
      return HttpResponse.json(oneri);
    }),
    http.get(`${T}/toplu-yukleme/eslemeler`, () => HttpResponse.json({ kayitlar: k.kayitlar })),
    http.post(`${T}/toplu-yukleme/eslemeler`, async ({ request }) => {
      k.istekler.push("kaydet");
      k.govdeler.push(await request.json());
      if (secenek.kaydet === "hata")
        return HttpResponse.json(
          { hata: "dogrulama", mesaj: "'Tarih' sütunu adıyla zaten Tarih olarak tanınıyor; Fiyat alanına eşlenemez.", alanlar: {} },
          { status: 422 },
        );
      return HttpResponse.json({ ...kayit, kimlik: 9 }, { status: 201 });
    }),
    http.delete(`${T}/toplu-yukleme/eslemeler/:kimlik`, ({ params }) => {
      k.istekler.push(`sil:${String(params.kimlik)}`);
      k.kayitlar = [];
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(`${T}/satis-gecmisi/onizle`, () => {
      k.istekler.push("satis-onizle");
      const ozet = { okunan: 2, yeni: 2, degisen: 0, ayni: 0, silinecek: 0, atlanan: 0, sorunlu: [], uyarilar: [] };
      return HttpResponse.json({ okunan: 2, eklenecek: 2, kayitli: 0, hatalar: [], ozet });
    }),
  );
  return k;
}

const satir = (ad: string) => screen.findByRole("listitem", { name: ad });
const kullanici = (rol: Rol) =>
  ({ id: 1, kullanici_adi: "k", ad: "K", rol, aktif: true, sifre_degismeli: false }) as unknown as GirisKullanicisi;

function ciz(rol?: Rol) {
  return kurSayfa(
    rol ? (
      <OturumSaglayici deger={{ girisZorunlu: true, kullanici: kullanici(rol) }}>
        <SmmDosyaYukle />
      </OturumSaglayici>
    ) : (
      <SmmDosyaYukle />
    ),
  );
}

async function birak() {
  const dosyalar = ["Bilinmeyen.xlsx", "Notlar.xlsx"].map((ad) => new File(["x"], ad));
  await userEvent.upload(await screen.findByLabelText("Excel dosyaları"), dosyalar);
}

/** Dosyaları bırakır, eşleme penceresini açar ve okuyucuyu seçer; pencereyi döndürür. */
async function pencereyiAc() {
  await birak();
  await userEvent.click(await screen.findByRole("button", { name: "Sütunları eşle — Bilinmeyen.xlsx" }));
  const d = await screen.findByRole("dialog", { name: "Sütunları eşle — Bilinmeyen.xlsx" });
  await userEvent.selectOptions(await within(d).findByLabelText(/Bu dosya ne/), "satis_gecmisi");
  await within(d).findByRole("list", { name: "Alanlar" });
  return d;
}

const secici = (d: HTMLElement, alanAdi: string) => within(within(d).getByRole("listitem", { name: alanAdi })).getByRole("combobox");

describe("Dosya Yükle — Sütunları eşle", () => {
  it("düğme yalnız tanınmayan + eşlenebilir dosyada çıkar; eşlenemeyende yalnız neden görünür", async () => {
    const k = kur();
    ciz();
    await birak();
    const a = await satir("Bilinmeyen.xlsx");
    expect(within(a).getByText("Tanınmadı")).toBeInTheDocument();
    expect(a).toHaveTextContent(NEDEN);
    expect(within(a).getByRole("button", { name: "Sütunları eşle — Bilinmeyen.xlsx" })).toBeEnabled();
    const b = await satir("Notlar.xlsx");
    expect(b).toHaveTextContent("Bu dosya biçimi henüz tanınmıyor.");
    expect(within(b).queryByRole("button", { name: /Sütunları eşle/ })).not.toBeInTheDocument();
    expect(k.istekler).toEqual(["tani"]); // pencere açılmadan okuyucular / öneri istenmez
  });

  it("okuyucular gruplanır; seçilince öneri çağrılır, önerilen sütunlar önceden seçili ve örnekleriyle görünür", async () => {
    const k = kur();
    ciz();
    await birak();
    await userEvent.click(await screen.findByRole("button", { name: "Sütunları eşle — Bilinmeyen.xlsx" }));
    const d = await screen.findByRole("dialog", { name: "Sütunları eşle — Bilinmeyen.xlsx" });
    const tur = await within(d).findByLabelText(/Bu dosya ne/);
    expect(within(tur).getByRole("group", { name: "Fiyat Çalışması" })).toHaveTextContent("Satış geçmişi");
    expect(within(tur).getByRole("group", { name: "Maliyet Muhasebesi" })).toHaveTextContent("Sayım → Veri Girişi › Sayım");
    expect(k.istekler).not.toContain("oner");

    await userEvent.selectOptions(tur, "satis_gecmisi");
    await within(d).findByRole("list", { name: "Alanlar" });
    expect(d).toHaveTextContent("Gideceği ekran: Fiyat Çalışması › Satış Geçmişi");
    expect(k.istekler.filter((x) => x === "oner")).toHaveLength(1);
    expect(formlar.at(-1)).toMatchObject({ okuyucu: "satis_gecmisi" });
    expect(formlar.at(-1)?.dosya).toHaveProperty("name", "Bilinmeyen.xlsx");
    expect(formlar.at(-1)?.baslik_satiri).toBeUndefined();

    const kod = within(d).getByRole("listitem", { name: "Ürün Kodu" });
    expect(within(kod).getByRole("combobox")).toHaveValue("0");
    expect(kod).toHaveTextContent("Öneri: adı benziyor");
    expect(kod).toHaveTextContent("Örnek: U-1 · U-2");
    expect(kod).toHaveTextContent("(zorunlu)");
    expect(kod).toHaveTextContent("kod");
    const tarih = within(d).getByRole("listitem", { name: "Tarih" });
    expect(within(tarih).getByRole("combobox")).toHaveValue("1");
    expect(tarih).toHaveTextContent("Öneri: adı aynı");
    const musteri = within(d).getByRole("listitem", { name: "Müşteri" });
    expect(within(musteri).getByRole("combobox")).toHaveValue("3");
    expect(musteri).toHaveTextContent("Öneri: içeriğinden");
    expect(musteri).toHaveTextContent("metin · isteğe bağlı");
    // "— yok —" yalnız zorunlu olmayan alanda
    expect(within(musteri).getByRole("option", { name: "— yok —" })).toBeInTheDocument();
    expect(within(kod).queryByRole("option", { name: "— yok —" })).not.toBeInTheDocument();
    // KVKK: örnek değerler tarayıcı belleğine yazılmaz
    expect(JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage })).not.toContain("U-1");

    // başlık satırı değişince öneri o satırla yeniden istenir
    expect(within(d).getByLabelText("Başlık satırı")).toHaveValue(2);
    expect(within(d).getByRole("button", { name: "Yeniden oku" })).toBeDisabled();
    await userEvent.clear(within(d).getByLabelText("Başlık satırı"));
    await userEvent.type(within(d).getByLabelText("Başlık satırı"), "3");
    await userEvent.click(within(d).getByRole("button", { name: "Yeniden oku" }));
    await waitFor(() => expect(k.istekler.filter((x) => x === "oner")).toHaveLength(2));
    expect(formlar.at(-1)).toMatchObject({ okuyucu: "satis_gecmisi", baslik_satiri: 3 });
  });

  it("zorunlu alan seçilmeden 'Kaydet ve tanı' kapalıdır; bir sütun iki alana seçilemez", async () => {
    kur();
    ciz();
    const d = await pencereyiAc();
    const kaydet = within(d).getByRole("button", { name: "Kaydet ve tanı" });
    expect(kaydet).toBeDisabled();
    expect(d).toHaveTextContent("Seçilmeyen zorunlu alanlar: Fiyat.");
    const fiyat = secici(d, "Fiyat");
    expect(fiyat).toHaveValue("");
    expect(fiyat).toBeInvalid();
    // başka alanda seçili sütunlar pasif
    expect(within(fiyat).getByRole("option", { name: "Stok No (başka alanda seçili)" })).toBeDisabled();
    expect(within(fiyat).getByRole("option", { name: "Cari (başka alanda seçili)" })).toBeDisabled();
    expect(within(fiyat).getByRole("option", { name: "B.Fyt" })).toBeEnabled();

    await userEvent.selectOptions(fiyat, "2");
    expect(within(d).getByRole("listitem", { name: "Fiyat" })).toHaveTextContent("Örnek: 12,50 · 13,00");
    expect(kaydet).toBeEnabled();
    expect(within(secici(d, "Müşteri")).getByRole("option", { name: "B.Fyt (başka alanda seçili)" })).toBeDisabled();

    // isteğe bağlı alan boşaltılınca sütunu serbest kalır; zorunlu alan boşaltılınca kaydet yine kapanır
    await userEvent.selectOptions(secici(d, "Müşteri"), "");
    expect(within(fiyat).getByRole("option", { name: "Cari" })).toBeEnabled();
    expect(kaydet).toBeEnabled();
    await userEvent.selectOptions(secici(d, "Tarih"), "");
    expect(kaydet).toBeDisabled();
  });

  it("kaydet: doğru gövdeyi gönderir, yalnız o dosyayı yeniden tanır; dosya tanınmış olarak normal akışa girer", async () => {
    const k = kur();
    ciz();
    const d = await pencereyiAc();
    await userEvent.selectOptions(secici(d, "Fiyat"), "2");
    const ekle = vi.spyOn(FormData.prototype, "append");
    await userEvent.click(within(d).getByRole("button", { name: "Kaydet ve tanı" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(k.govdeler).toEqual([
      {
        okuyucu: "satis_gecmisi",
        harita: { urun_kodu: "Stok No", tarih: "Tarih", fiyat: "B.Fyt", musteri: "Cari" },
        basliklar: ["Stok No", "Tarih", "B.Fyt", "Cari"],
      },
    ]);
    // ikinci tanıma isteğinde yalnız eşlenen dosya gider
    expect(k.istekler.filter((x) => x === "tani")).toHaveLength(2);
    const taninanlar = ekle.mock.calls.filter(([ad]) => ad === "dosyalar").map(([, v]) => (v as File).name);
    expect(taninanlar).toEqual(["Bilinmeyen.xlsx"]);
    expect(k.istekler.indexOf("kaydet")).toBeLessThan(k.istekler.lastIndexOf("tani"));

    const a = await satir("Bilinmeyen.xlsx");
    expect(a).toHaveTextContent("Satış geçmişi");
    expect(a).toHaveTextContent("Fiyat Çalışması › Satış Geçmişi");
    expect(within(a).getByText("kayıtlı eşleme")).toBeInTheDocument();
    expect(within(a).getByLabelText("Notlar")).toHaveTextContent("'B.Fyt' sütunu kayıtlı eşlemeyle okundu → Fiyat");
    await within(a).findByText("Hazır");
    expect(within(a).queryByRole("button", { name: /Sütunları eşle/ })).not.toBeInTheDocument();
    expect(k.istekler).toContain("satis-onizle");
    expect(await screen.findByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();
    // diğer dosya olduğu gibi kalır
    expect(within(await satir("Notlar.xlsx")).getByText("Tanınmadı")).toBeInTheDocument();
  });

  it("kayıt 422 dönerse sunucunun mesajı pencerede görünür; pencere açık kalır, dosya yeniden tanınmaz", async () => {
    const k = kur({ kaydet: "hata" });
    ciz();
    const d = await pencereyiAc();
    await userEvent.selectOptions(secici(d, "Fiyat"), "2");
    await userEvent.click(within(d).getByRole("button", { name: "Kaydet ve tanı" }));
    expect(await within(d).findByRole("alert")).toHaveTextContent(
      "'Tarih' sütunu adıyla zaten Tarih olarak tanınıyor; Fiyat alanına eşlenemez.",
    );
    expect(within(d).getByRole("button", { name: "Kaydet ve tanı" })).toBeEnabled(); // düzeltip yeniden denenebilir
    expect(k.istekler.filter((x) => x === "tani")).toHaveLength(1);
    await userEvent.click(within(d).getByRole("button", { name: "Vazgeç" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(within(await satir("Bilinmeyen.xlsx")).getByText("Tanınmadı")).toBeInTheDocument();
  });

  it("kayıtlı eşlemeler: liste, silme onayı ve silince yenileme", async () => {
    const k = kur({ kayitlar: [kayit] });
    ciz();
    await userEvent.click(await screen.findByText("Kayıtlı sütun eşlemeleri (1)"));
    const l = await screen.findByRole("listitem", { name: "Satın alma fiyat listesi" });
    expect(l).toHaveTextContent("Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi");
    expect(within(l).getByRole("list", { name: "Eşlenen alanlar" })).toHaveTextContent(/Bütçe Birim Fiyatları ←.*B\.Fyt/);
    expect(l).toHaveTextContent("Kaydeden: Deneme Kullanıcı · 01.12.2026");

    await userEvent.click(within(l).getByRole("button", { name: "Eşlemeyi sil — Satın alma fiyat listesi" }));
    const onay = await screen.findByRole("dialog", { name: "Bu eşleme silinsin mi?" });
    expect(onay).toHaveTextContent("Bütçe Birim Fiyatları ← B.Fyt");
    expect(k.istekler).not.toContain("sil:4"); // onaydan önce silinmez
    await userEvent.click(within(onay).getByRole("button", { name: "Evet, sil" }));

    expect(await screen.findByText("Kayıtlı sütun eşlemeleri (0)")).toBeInTheDocument();
    expect(k.istekler).toContain("sil:4");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByRole("listitem", { name: "Satın alma fiyat listesi" })).not.toBeInTheDocument();
    expect(screen.getByText(/Henüz kayıtlı eşleme yok/)).toBeInTheDocument();
  });

  it("yetkisiz rolde (satın alma): 'Kaydet ve tanı' kapalı ve nedeni yazılı; kayıtlı eşlemede 'Sil' yok", async () => {
    const k = kur({ kayitlar: [kayit] });
    ciz("satin_alma");
    const d = await pencereyiAc();
    await userEvent.selectOptions(secici(d, "Fiyat"), "2"); // her şey seçili: tek engel rol
    expect(within(d).getByRole("button", { name: "Kaydet ve tanı" })).toBeDisabled();
    expect(d).toHaveTextContent("Eşlemeyi muhasebe ya da genel direktör kaydedebilir.");
    await userEvent.click(within(d).getByRole("button", { name: "Vazgeç" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(k.istekler).not.toContain("kaydet");

    await userEvent.click(await screen.findByText("Kayıtlı sütun eşlemeleri (1)"));
    const l = await screen.findByRole("listitem", { name: "Satın alma fiyat listesi" });
    expect(l).toHaveTextContent("Bütçe Birim Fiyatları");
    expect(within(l).queryByRole("button", { name: /sil/i })).not.toBeInTheDocument();
  });

  it("muhasebe rolünde kaydet ve sil açıktır", async () => {
    kur({ kayitlar: [kayit] });
    ciz("muhasebe");
    const d = await pencereyiAc();
    await userEvent.selectOptions(secici(d, "Fiyat"), "2");
    expect(within(d).getByRole("button", { name: "Kaydet ve tanı" })).toBeEnabled();
    await userEvent.click(within(d).getByRole("button", { name: "Vazgeç" }));
    await userEvent.click(await screen.findByText("Kayıtlı sütun eşlemeleri (1)"));
    const l = await screen.findByRole("listitem", { name: "Satın alma fiyat listesi" });
    expect(within(l).getByRole("button", { name: "Eşlemeyi sil — Satın alma fiyat listesi" })).toBeEnabled();
  });

  it("tahminle tanınan dosya 'Onay gerekiyor' olur ve yüklenmez; 'Sütunları onayla' pencereyi türü seçili açar, kaydedince hazır olur", async () => {
    const k = kur();
    const NOT = "'Stok No' sütunu adının benzerliğinden tanındı → Ürün Kodu. Önizlemeyi kontrol edin.";
    const tahminli = { ...taninmis, dosya: "Kisa.xlsx", notlar: [NOT], tahminli: true, okuyucu: "satis_gecmisi" };
    sunucu.use(
      http.post(`${T}/toplu-yukleme/tani`, () => {
        k.istekler.push("tani");
        const ilk = k.istekler.filter((x) => x === "tani").length === 1;
        return HttpResponse.json({
          dosyalar: [ilk ? tahminli : { ...taninmis, dosya: "Kisa.xlsx", tahminli: false, okuyucu: "satis_gecmisi" }],
        });
      }),
    );
    ciz();
    await userEvent.upload(await screen.findByLabelText("Excel dosyaları"), [new File(["x"], "Kisa.xlsx")]);
    const a = await satir("Kisa.xlsx");
    expect(await within(a).findByText("Onay gerekiyor")).toBeInTheDocument();
    expect(a).toHaveTextContent("Bazı sütunlar tahminle tanındı");
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();

    await userEvent.click(within(a).getByRole("button", { name: "Sütunları onayla — Kisa.xlsx" }));
    const d = await screen.findByRole("dialog", { name: "Sütunları eşle — Kisa.xlsx" });
    await within(d).findByRole("list", { name: "Alanlar" }); // tür seçmeden öneri geldi
    expect(await within(d).findByLabelText(/Bu dosya ne/)).toHaveValue("satis_gecmisi");
    expect(k.istekler.filter((x) => x === "oner")).toHaveLength(1);

    await userEvent.selectOptions(secici(d, "Fiyat"), "2");
    await userEvent.click(within(d).getByRole("button", { name: "Kaydet ve tanı" }));
    expect(await screen.findByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();
    expect(within(await satir("Kisa.xlsx")).queryByText("Onay gerekiyor")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sütunları onayla — Kisa.xlsx" })).not.toBeInTheDocument();
  });
});
