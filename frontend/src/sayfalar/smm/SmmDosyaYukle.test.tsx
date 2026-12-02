import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { sunucu } from "@/test/msw/sunucu";
import { kurSayfa } from "@/test/kur-ayarlar";
import SmmDosyaYukle from "./SmmDosyaYukle";

// Dosya Yükle (toplu Excel yükleme): tanıma → kendiliğinden önizleme → "Hepsini yükle" sırayla; çakışma, yönlendirme, notlar / uyarılar.

// jsdom + msw çok parçalı gövdeyi okuyamıyor: gönderilen form alanları formVerisi çağrısından yakalanır.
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

beforeAll(() => sunucu.listen({ onUnhandledFrame: "error" }));
afterEach(() => {
  sunucu.resetHandlers();
  formlar.length = 0;
});
afterAll(() => sunucu.close());

const T = "*/api/v1";
const donem = {
  ...{ id: 7, yil: 2026, ay: 10, ad: "Ekim 2026", kaynak_dosya: null, finansman: "0", kalem_sayisi: 10, olusturan: "Esma" },
  ...{ recete_kaynagi: "ana", devir_donem_id: 6, kilitli: false, kilitleyen: null, excel_kontrol: null },
};

const bos = { tur: null, ad: null, bicim: null, alan: null, ekran: null, ekran_adi: null, kaynak: null, yukleme: null };
const liste = { gereken: [], notlar: [], secenekler: [], neden: null, sayfalar: [], basliklar: [] };
const agac = {
  ...bos,
  ...liste,
  ...{ dosya: "BOMT05.xlsx", taninan: true, tur: "urun_agaci", ad: "Canias ürün ağacı raporu (BOMT05)", bicim: "finallist", alan: "smm" },
  ...{ ekran: "smm_receteler", ekran_adi: "Maliyet Muhasebesi › Reçeteler", yukleme: { tip: "smm_recete", kaynak: null } },
  notlar: ["Yalnız dosyadaki ürünlerin reçetesi güncellenir; diğer reçetelere dokunulmaz."],
};
const alim = {
  ...bos,
  ...liste,
  ...{ dosya: "Alimlar.xlsx", taninan: true, tur: "smm_kaynak", ad: "Canias Alımlar Detay", bicim: "alim_detay", alan: "smm" },
  ...{ ekran: "smm_veri", ekran_adi: "Maliyet Muhasebesi › Veri Girişi › Alımlar", kaynak: "alim" },
  yukleme: { tip: "smm_kaynak", kaynak: "alim" },
  gereken: ["donem"],
  notlar: ["Akıllı eşleme: 'Mlz. Kodu' sütunu Malzeme Kodu olarak okundu."],
};
const taninmayan = {
  ...bos,
  ...liste,
  ...{ dosya: "Notlar.xlsx", taninan: false, neden: "Bu dosya biçimi henüz tanınmıyor.", sayfalar: ["Sayfa1"] },
  basliklar: ["Kolon A", "Kolon B"],
};
const kitap = {
  ...bos,
  ...liste,
  ...{ dosya: "SMM Ekim.xlsx", taninan: true, tur: "smm_kitabi", ad: "SMM dönem kitabı", bicim: "kitap", alan: "smm" },
  ...{ ekran: "smm_donemler", ekran_adi: "Maliyet Muhasebesi › Dönemler › SMM Excel'inden yükle" },
  notlar: ["Bu kitap yeni bir dönem açar; Dönemler ekranından yüklenir."],
  secenekler: [{ ad: "Satış geçmişi (ürün satış fiyatları)", ekran: "satis_gecmisi", ekran_adi: "Fiyat Çalışması › Satış Geçmişi" }],
};

const sayilar = { okunan: 5, yeni: 1, degisen: 2, ayni: 0, silinecek: 0, atlanan: 0, sorunlu: [] };
const receteOnizleme = {
  ...sayilar,
  ...{ satir_sayisi: 5, urun_sayisi: 3, asama: { "20": 1, "40": 1, "50": 1 }, alternatifli_urun: 0, mevcut_urun: 4 },
  ...{ eklenecek_urun: 1, kalkacak_urun: 0, degisecek_urun: 2, korunan: [], ornek: [], bicim: "finallist", kapsam: "kismi" },
  uyarilar: ["Bu rapor (BOMT05 / FINALLIST) fire oranı içermiyor: fire 0 alındı."],
};
const alimOnizleme = {
  ...sayilar,
  ...{ kaynak: "alim", ad: "Alımlar", donem, mevcut: 0, dosyadaki: 3, elle_silinecek: 0, yeni_kalem: 1, bicim: "alim_detay" },
  ...{ bicim_ad: "Canias Alımlar Detay", masraf_secimi_gerekli: true, masraf_dahil_secilebilir: true, masraf_tutari: "12.75" },
  masraf_dahil: true,
  sorunlu: [{ satir: 4, kod: "HM-1", alan: "Miktar", deger: "abc", neden: "Miktar: 'abc' sayıya çevrilemedi; satır yazılmadı" }],
  uyarilar: ["A1 dışındaki fatura tipleri (D1, MT1) iade / masraf faturası olabilir — doğrulanmalı."],
};

interface Secenek {
  donemler?: unknown[];
  /** Reçete yüklemesinin yanıtı: hata (422) ya da ilk istekte 409 satır kaybı. */
  recete?: "hata" | "satir_kaybi";
}

/** Sunucu: tanıma (bırakılan sırayla `tanimalar`), önizlemeler ve yüklemeler. `istekler` çağrı sırasını, `enCokEszamanli` paralelliği tutar. */
function kur(tanimalar: unknown[], secenek: Secenek = {}) {
  const k = { istekler: [] as string[], enCokEszamanli: 0 };
  let aktif = 0;
  async function yuklemede<V>(ad: string, yanit: () => V): Promise<V> {
    k.istekler.push(ad);
    aktif += 1;
    k.enCokEszamanli = Math.max(k.enCokEszamanli, aktif);
    await Promise.resolve();
    aktif -= 1;
    return yanit();
  }
  sunucu.use(
    http.get(`${T}/smm/donemler`, () => HttpResponse.json({ kayitlar: secenek.donemler ?? [donem] })),
    http.post(`${T}/toplu-yukleme/tani`, () => {
      k.istekler.push("tani");
      return HttpResponse.json({ dosyalar: tanimalar });
    }),
    http.post(`${T}/smm/receteler/onizle`, () => {
      k.istekler.push("recete-onizle");
      return HttpResponse.json(receteOnizleme);
    }),
    http.post(`${T}/smm/receteler/yukle`, () =>
      yuklemede("recete-yukle", () => {
        if (secenek.recete === "hata")
          return HttpResponse.json({ hata: "dogrulama", mesaj: "Dosyada reçete satırı bulunamadı.", alanlar: {} }, { status: 422 });
        if (secenek.recete === "satir_kaybi" && k.istekler.filter((x) => x === "recete-yukle").length === 1)
          return HttpResponse.json(
            { hata: "catisma", mesaj: "…", alanlar: { mevcut: 4, yeni: 1, silinecek: 3 }, kod: "satir_kaybi_onayi" },
            { status: 409 },
          );
        return HttpResponse.json(receteOnizleme);
      }),
    ),
    http.post(`${T}/smm/donemler/:id/veri/:kaynak/onizle`, ({ params }) => {
      k.istekler.push(`veri-onizle:${String(params.id)}:${String(params.kaynak)}`);
      return HttpResponse.json(alimOnizleme);
    }),
    http.post(`${T}/smm/donemler/:id/veri/:kaynak`, ({ params }) =>
      yuklemede(`veri-yukle:${String(params.id)}:${String(params.kaynak)}`, () => HttpResponse.json({ yukleme: alimOnizleme })),
    ),
  );
  return k;
}

const dosya = (ad: string) => new File(["x"], ad);
const satir = (ad: string) => screen.findByRole("listitem", { name: ad });

async function birak(...adlar: string[]) {
  await userEvent.upload(await screen.findByLabelText("Excel dosyaları"), adlar.map(dosya));
}

async function hepsiniYukle(n: number) {
  await userEvent.click(await screen.findByRole("button", { name: `Hepsini yükle (${n})` }));
  const onay = await screen.findByRole("dialog", { name: `${n} dosya yüklensin mi?` });
  await userEvent.click(within(onay).getByRole("button", { name: "Evet, yükle" }));
}

describe("SMM Dosya Yükle", () => {
  it("üç dosya: ürün ağacı, Canias alımlar ve tanınmayan doğru durumla görünür; önizlemeler kendiliğinden çağrılır", async () => {
    const k = kur([agac, alim, taninmayan]);
    kurSayfa(<SmmDosyaYukle />);
    expect(await screen.findByRole("combobox", { name: "Dönem" })).toHaveValue("7");
    await birak("BOMT05.xlsx", "Alimlar.xlsx", "Notlar.xlsx");

    const a = await satir("BOMT05.xlsx");
    expect(a).toHaveTextContent("Canias ürün ağacı raporu (BOMT05)");
    expect(a).toHaveTextContent("Maliyet Muhasebesi › Reçeteler");
    await within(a).findByText("Hazır");
    expect(within(a).getByText("Yalnız dosyadaki 3 ürün güncellenecek; diğer reçetelere dokunulmaz.")).toBeInTheDocument();

    const b = await satir("Alimlar.xlsx");
    expect(b).toHaveTextContent("Maliyet Muhasebesi › Veri Girişi › Alımlar · Ekim 2026");
    await within(b).findByText("1 sorunlu satır");
    expect(within(b).getByRole("table", { name: "Sorunlu satırlar" })).toHaveTextContent("HM-1");
    expect(within(b).getByLabelText("Yükleme özeti")).toHaveTextContent("Okunan:5");
    expect(within(b).getByRole("radio", { name: /Evet/ })).toBeChecked(); // masraf: Veri Girişi'ndeki varsayılan

    const c = await satir("Notlar.xlsx");
    expect(within(c).getByText("Tanınmadı")).toBeInTheDocument();
    expect(c).toHaveTextContent("Bu dosya biçimi henüz tanınmıyor.");
    expect(c).toHaveTextContent("Görülen sayfalar: Sayfa1");
    expect(c).toHaveTextContent("Görülen başlıklar: Kolon A, Kolon B");

    // tek tanıma isteği; yalnız yüklenebilen iki dosya önizlenir; hiçbir şey yazılmaz
    expect(k.istekler.filter((x) => x === "tani")).toHaveLength(1);
    expect([...k.istekler].sort()).toEqual(["recete-onizle", "tani", "veri-onizle:7:alim"]);
    expect(screen.getByRole("button", { name: "Hepsini yükle (2)" })).toBeEnabled();
  });

  it("Hepsini yükle: iki dosyayı sırayla yükler, sonuçlar satırlarda görünür, tanınmayan atlanır", async () => {
    const k = kur([agac, alim, taninmayan]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("BOMT05.xlsx", "Alimlar.xlsx", "Notlar.xlsx");
    const onay = async () => {
      await userEvent.click(await screen.findByRole("button", { name: "Hepsini yükle (2)" }));
      return screen.findByRole("dialog", { name: "2 dosya yüklensin mi?" });
    };
    const d = await onay();
    expect(d).toHaveTextContent("BOMT05.xlsx → Maliyet Muhasebesi › Reçeteler");
    expect(d).toHaveTextContent("Alimlar.xlsx → Maliyet Muhasebesi › Veri Girişi › Alımlar · Ekim 2026");
    expect(d).not.toHaveTextContent("Notlar.xlsx");
    expect(k.istekler.some((x) => x.includes("yukle"))).toBe(false); // onaydan önce yazılmaz
    await userEvent.click(within(d).getByRole("button", { name: "Evet, yükle" }));

    const a = await satir("BOMT05.xlsx");
    expect(await within(a).findByText(/Yüklendi: 3 ürün, 5 satır\./)).toBeInTheDocument();
    const b = await satir("Alimlar.xlsx");
    expect(await within(b).findByText(/Yüklendi: 1 yeni, 2 değişen, 0 aynı\./)).toBeInTheDocument();
    expect(b).toHaveTextContent("1 sorunlu satır yazılmadı.");
    expect(within(await satir("Notlar.xlsx")).getByText("Tanınmadı")).toBeInTheDocument();

    expect(k.istekler.filter((x) => x.includes("yukle"))).toEqual(["recete-yukle", "veri-yukle:7:alim"]);
    expect(k.enCokEszamanli).toBe(1); // paralel değil
    expect(formlar.find((f) => "masraf_dahil" in f)).toMatchObject({ masraf_dahil: "true" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled());
  });

  it("bir yükleme hata verirse diğeri yine yüklenir; hata kendi satırında görünür", async () => {
    const k = kur([agac, alim], { recete: "hata" });
    kurSayfa(<SmmDosyaYukle />);
    await birak("BOMT05.xlsx", "Alimlar.xlsx");
    await hepsiniYukle(2);
    const a = await satir("BOMT05.xlsx");
    expect(await within(a).findByRole("alert")).toHaveTextContent("Yüklenemedi: Dosyada reçete satırı bulunamadı.");
    const b = await satir("Alimlar.xlsx");
    expect(await within(b).findByText(/Yüklendi: 1 yeni/)).toBeInTheDocument();
    expect(k.istekler.filter((x) => x.includes("yukle"))).toEqual(["recete-yukle", "veri-yukle:7:alim"]);
    // hatalı dosya yeniden denenebilir
    expect(await screen.findByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();
  });

  it("buradan yüklenmeyen dosya (SMM kitabı): ekranına bağlantı çıkar, yükleme düğmesi onu saymaz", async () => {
    const k = kur([kitap]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("SMM Ekim.xlsx");
    const s = await satir("SMM Ekim.xlsx");
    expect(within(s).getByText("Kendi ekranından yüklenir")).toBeInTheDocument();
    expect(within(s).getByRole("link", { name: "Maliyet Muhasebesi › Dönemler › SMM Excel'inden yükle" })).toHaveAttribute("href", "/smm");
    expect(within(s).getByRole("link", { name: /Ekranı aç/ })).toHaveAttribute("href", "/smm");
    expect(within(s).getByLabelText("Notlar")).toHaveTextContent("Dönemler ekranından yüklenir");
    expect(s).toHaveTextContent("Şuraya da yüklenebilir:");
    expect(within(s).getByRole("link", { name: "Satış geçmişi (ürün satış fiyatları)" })).toHaveAttribute("href", "/satis-gecmisi");
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    expect(k.istekler).toEqual(["tani"]); // önizleme çağrılmaz
  });

  it("aynı kaynağa iki dosya: uyarı verir ve Hepsini yükle'yi engeller; biri çıkarılınca açılır", async () => {
    kur([alim, { ...alim, dosya: "Alimlar-2.xlsx" }]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Alimlar.xlsx", "Alimlar-2.xlsx");
    expect(await screen.findByRole("alert")).toHaveTextContent("Aynı yere iki dosya var; birini çıkarın.");
    expect(within(await satir("Alimlar.xlsx")).getByText("Aynı yere iki dosya")).toBeInTheDocument();
    expect(within(await satir("Alimlar-2.xlsx")).getByText("Aynı yere iki dosya")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Listeden çıkar — Alimlar-2.xlsx" }));
    expect(screen.queryByRole("listitem", { name: "Alimlar-2.xlsx" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();
  });

  it("notlar (akıllı eşleme) ve önizleme uyarıları ayrıntı açılmadan görünür", async () => {
    kur([agac, alim]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("BOMT05.xlsx", "Alimlar.xlsx");
    const a = await satir("BOMT05.xlsx");
    expect(within(a).getByLabelText("Notlar")).toHaveTextContent("Yalnız dosyadaki ürünlerin reçetesi güncellenir");
    expect(await within(a).findByLabelText("Uyarılar")).toHaveTextContent("fire oranı içermiyor");
    const b = await satir("Alimlar.xlsx");
    expect(within(b).getByLabelText("Notlar")).toHaveTextContent("'Mlz. Kodu' sütunu Malzeme Kodu olarak okundu");
    const uyari = await within(b).findByLabelText("Uyarılar");
    expect(uyari).toHaveTextContent("doğrulanmalı");
    expect(uyari.closest("details")).toBeNull(); // kapalı ayrıntının içinde değil
    expect(within(a).getByLabelText("Uyarılar").closest("details")).toBeNull();
  });

  it("satır kaybı (409): dosya adıyla onay sorar, onaylanınca yeniden gönderir; masraf 'Hayır' seçimi gönderilir", async () => {
    const k = kur([agac, alim], { recete: "satir_kaybi" });
    kurSayfa(<SmmDosyaYukle />);
    await birak("BOMT05.xlsx", "Alimlar.xlsx");
    await userEvent.click(await within(await satir("Alimlar.xlsx")).findByRole("radio", { name: "Hayır" }));
    await hepsiniYukle(2);
    const onay = await screen.findByRole("dialog", { name: "3 kalem silinecek. Emin misiniz?" });
    expect(onay).toHaveTextContent("Dosya: BOMT05.xlsx");
    expect(k.istekler.filter((x) => x.startsWith("veri-yukle"))).toHaveLength(0); // sıradaki dosya onayı bekler
    await userEvent.click(within(onay).getByRole("button", { name: "Evet, yükle" }));
    expect(await within(await satir("BOMT05.xlsx")).findByText(/Yüklendi: 3 ürün/)).toBeInTheDocument();
    expect(await within(await satir("Alimlar.xlsx")).findByText(/Yüklendi: 1 yeni/)).toBeInTheDocument();
    expect(k.istekler.filter((x) => x.includes("yukle"))).toEqual(["recete-yukle", "recete-yukle", "veri-yukle:7:alim"]);
    expect(formlar.filter((f) => "onay" in f)).toHaveLength(1);
    expect(formlar.find((f) => "masraf_dahil" in f)).toMatchObject({ masraf_dahil: "false" });
  });

  it("dönem yoksa: dönem isteyen dosya 'Seçim gerekiyor' olur, Dönemler'e yönlendirir; reçete yine yüklenebilir", async () => {
    const k = kur([agac, alim], { donemler: [] });
    kurSayfa(<SmmDosyaYukle />);
    expect(await screen.findByText(/Henüz dönem yok/)).toBeInTheDocument();
    await birak("BOMT05.xlsx", "Alimlar.xlsx");
    const b = await satir("Alimlar.xlsx");
    expect(within(b).getByText("Seçim gerekiyor")).toBeInTheDocument();
    expect(b).toHaveTextContent("Önce dönem açın");
    expect(within(b).getByRole("link", { name: "Dönemler" })).toHaveAttribute("href", "/smm");
    expect(await screen.findByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();
    expect(k.istekler.some((x) => x.startsWith("veri-onizle"))).toBe(false);
  });

  it("kapatılmış dönem ve düzenleme kilidi: varsayılan en yeni açık dönemdir; kilitliyken tanıma çalışır, yükleme kapalıdır", async () => {
    sessionStorage.removeItem("fiyat-calismasi.duzenleme-acik-bitis");
    const k = kur([alim], { donemler: [{ ...donem, id: 8, ay: 11, ad: "Kasım 2026", kilitli: true }, donem] });
    kurSayfa(<SmmDosyaYukle />);
    expect(await screen.findByRole("combobox", { name: "Dönem" })).toHaveValue("7");
    await birak("Alimlar.xlsx");
    await within(await satir("Alimlar.xlsx")).findByText("1 sorunlu satır");
    expect(k.istekler).toContain("veri-onizle:7:alim");
    expect(screen.getByRole("button", { name: "Hepsini yükle (1)" })).toBeDisabled();

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Dönem" }), "8");
    const b = await satir("Alimlar.xlsx");
    expect(await within(b).findByText("Dönem kapalı")).toBeInTheDocument();
    expect(b).toHaveTextContent("Kasım 2026 kapatıldı; bu döneme yüklenemez.");
  });
});
