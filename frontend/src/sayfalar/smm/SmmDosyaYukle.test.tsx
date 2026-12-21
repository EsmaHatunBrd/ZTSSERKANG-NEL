import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { sunucu } from "@/test/msw/sunucu";
import { kurSayfa } from "@/test/kur-ayarlar";
import { bugunIso } from "@/yardimcilar/tarih";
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

/** Okunamayan satırı olan dosyada "Bu N satır olmadan yükle" onayını işaretler (risksiz yükleme, kural 2). */
async function sorunluyuOnayla(ad: string) {
  await userEvent.click(await within(await satir(ad)).findByRole("checkbox", { name: /satır olmadan yükle/ }));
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
    await within(b).findByText("1 satır okunamadı");
    await sorunluyuOnayla("Alimlar.xlsx");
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
    await sorunluyuOnayla("Alimlar.xlsx");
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
    await sorunluyuOnayla("Alimlar.xlsx");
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
    await sorunluyuOnayla("Alimlar.xlsx");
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

  it("elle satır dosya bırakıldıktan SONRA eklendiyse: yüklemeden önce önizleme yenilenir ve silme onayı sorulur", async () => {
    // 03.12.2026 inceleme: soru bırakma anındaki önizlemeye bağlıydı; sonradan eklenen elle satırlar sorulmadan siliniyordu
    const k = kur([alim]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Alimlar.xlsx");
    await sorunluyuOnayla("Alimlar.xlsx");
    await screen.findByRole("button", { name: "Hepsini yükle (1)" });
    sunucu.use(http.post(`${T}/smm/donemler/:id/veri/:kaynak/onizle`, () => HttpResponse.json({ ...alimOnizleme, elle_silinecek: 2 })));
    await hepsiniYukle(1);
    const onay = await screen.findByRole("dialog", { name: "2 elle satır silinecek. Emin misiniz?" });
    expect(k.istekler.filter((x) => x.startsWith("veri-yukle"))).toHaveLength(0); // onaydan önce yazılmaz
    await userEvent.click(within(onay).getByRole("button", { name: "Vazgeç" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(k.istekler.filter((x) => x.startsWith("veri-yukle"))).toHaveLength(0);
  });

  it("okunamayan satırı olan dosya açık onay verilene kadar yüklenmez; onay sunucuya sorunlu_onay olarak gider", async () => {
    // Risksiz yükleme, kural 2: SMM dosyasında okunamayan satır atlanıp kalanı yazılır; bu ancak dosya başına açık onayla olur
    const k = kur([alim]);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Alimlar.xlsx");
    const a = await satir("Alimlar.xlsx");
    expect(await within(a).findByText("1 satır okunamadı")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    await userEvent.click(within(a).getByRole("checkbox", { name: /Bu 1 satır olmadan yükle/ }));
    expect(await within(a).findByText("1 satır atlanacak")).toBeInTheDocument();
    await hepsiniYukle(1);
    expect(await within(a).findByText(/Yüklendi: 1 yeni/)).toBeInTheDocument();
    expect(formlar.find((f) => "sorunlu_onay" in f)).toMatchObject({ sorunlu_onay: "true" });
    expect(k.istekler.filter((x) => x.startsWith("veri-yukle"))).toHaveLength(1);
  });

  it("mutabakat: dosyadaki toplam, yazılacak ve atlananlar satırda görünür; fark varsa 'Fark var' olur ve yüklenemez", async () => {
    // Risksiz yükleme, kural 4
    const mutabakat = (tutuyor: boolean) => ({
      birim: "TL",
      dosyada: { satir: 5, toplam: "963.25" },
      yazilacak: { satir: 3, kalem: 2, toplam: tutuyor ? "803.25" : "703.25" },
      atlanan: [
        { neden: "donem_disi", etiket: "dönem dışı", satir: 1, toplam: "60" },
        { neden: "hizmet_kodu", etiket: "hizmet kodu", satir: 1, toplam: "100" },
      ],
      fark: { satir: 0, toplam: tutuyor ? "0" : "100" },
      tutuyor,
    });
    kur([alim]);
    sunucu.use(
      http.post(`${T}/smm/donemler/:id/veri/:kaynak/onizle`, () =>
        HttpResponse.json({ ...alimOnizleme, sorunlu: [], mutabakat: mutabakat(true) }),
      ),
    );
    kurSayfa(<SmmDosyaYukle />);
    await birak("Alimlar.xlsx");
    const a = await satir("Alimlar.xlsx");
    const m = await within(a).findByRole("group", { name: "Mutabakat" });
    expect(m).toHaveTextContent("Dosyada 5 satır · 963,25 TL");
    expect(m).toHaveTextContent("yazılacak 2 kalem (3 satır) · 803,25 TL");
    expect(m).toHaveTextContent("Atlanan: 1 satır dönem dışı (60,00 TL) · 1 satır hizmet kodu (100,00 TL)");
    expect(within(m).queryByRole("alert")).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();

    // aynı dosya, bu kez açıklanamayan farkla
    await userEvent.click(screen.getByRole("button", { name: "Listeyi temizle" }));
    sunucu.use(
      http.post(`${T}/smm/donemler/:id/veri/:kaynak/onizle`, () =>
        HttpResponse.json({ ...alimOnizleme, sorunlu: [], mutabakat: mutabakat(false) }),
      ),
    );
    await birak("Alimlar.xlsx");
    const b = await satir("Alimlar.xlsx");
    expect(await within(b).findByText("Fark var")).toBeInTheDocument();
    expect(within(b).getByRole("alert")).toHaveTextContent("Açıklanamayan fark: 0 satır · 100,00 TL");
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
  });

  it("satır kaybı (409): dosya adıyla onay sorar, onaylanınca yeniden gönderir; masraf 'Hayır' seçimi gönderilir", async () => {
    const k = kur([agac, alim], { recete: "satir_kaybi" });
    kurSayfa(<SmmDosyaYukle />);
    await birak("BOMT05.xlsx", "Alimlar.xlsx");
    await sorunluyuOnayla("Alimlar.xlsx");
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
    await within(await satir("Alimlar.xlsx")).findByText("1 satır okunamadı");
    await sorunluyuOnayla("Alimlar.xlsx");
    expect(k.istekler).toContain("veri-onizle:7:alim");
    expect(screen.getByRole("button", { name: "Hepsini yükle (1)" })).toBeDisabled();

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Dönem" }), "8");
    const b = await satir("Alimlar.xlsx");
    expect(await within(b).findByText("Dönem kapalı")).toBeInTheDocument();
    expect(b).toHaveTextContent("Kasım 2026 kapatıldı; bu döneme yüklenemez.");
  });
});

// ---------------------------------------------------------------- Fiyat Çalışması dosyaları (aynı sayfadan)
const fiyatDosyasi = (dosya: string, tip: string, ad: string, ekran: string, ekran_adi: string, gereken: string[]) => ({
  ...bos,
  ...liste,
  ...{ dosya, taninan: true, tur: tip, ad, bicim: "sablon", alan: "fiyat", ekran, ekran_adi, gereken },
  yukleme: { tip, kaynak: null },
});
const salma = {
  ...fiyatDosyasi(
    "SALMA.xlsx",
    "satin_alma",
    "Satın alma fiyat listesi",
    "veri_aktar_satin_alma",
    "Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi",
    ["calisma", "gecerlilik_basi", "neden"],
  ),
};
const uretim = fiyatDosyasi(
  "Uretim.xlsx",
  "uretim_adetleri",
  "Üretim adetleri",
  "veri_aktar_uretim",
  "Fiyat Çalışması › Veri Aktar › Üretim adetleri",
  ["calisma", "neden"],
);
const gider = fiyatDosyasi(
  "Gider.xlsx",
  "gider_dagitim",
  "Gider dağıtım",
  "veri_aktar_gider",
  "Fiyat Çalışması › Veri Aktar › Gider dağıtım",
  ["calisma", "neden"],
);
const havuz = (kod: string, degisti: boolean) => ({
  ...{ kod, ad: kod, eski_toplam: null, yeni_toplam: "100", eski_baz: null, yeni_baz: "10", anahtar_farki: false, degisti },
});
const satis = fiyatDosyasi("Satis.xlsx", "satis_gecmisi", "Satış geçmişi", "satis_gecmisi", "Fiyat Çalışması › Satış Geçmişi", []);
const listeFiyat = fiyatDosyasi(
  "Liste.xlsx",
  "liste_fiyatlari",
  "Liste fiyatları",
  "liste_calismasi",
  "Fiyat Çalışması › Analiz › Liste Çalışması",
  [],
);

const ozet = (ek: Record<string, unknown> = {}) => ({
  okunan: 2,
  yeni: 1,
  degisen: 0,
  ayni: 1,
  silinecek: 0,
  atlanan: 0,
  sorunlu: [],
  uyarilar: [],
  ...ek,
});
const salmaOnizleme = {
  yeni_malzeme: [{ kod: "HM-9", ad: "Deneme malzeme", tip: null, birim: "KG", para_birimi: "TL", zs: null }],
  ...{ kart_farki: [], fiyat_yeni: [{ kod: "HM-9", yeni: "12.5", para: "TL" }], fiyat_degisen: [], ayni: 1, hatali: [], revize: [] },
  revize_sayisi: 0,
  ozet: ozet({ uyarilar: ["Akıllı eşleme: 'Br. Fiyat' sütunu Birim Fiyat olarak okundu."] }),
};
const uretimOnizleme = {
  yeni: [{ urun_kodu: "U-1", urun_ad: "Deneme ürün", alanlar: { hedef_uretim: "100" } }],
  ...{ degisen: [], ayni: 1, uyarilar: [], ozet: ozet() },
};
const satisHatasi = { satir_no: 3, mesaj: "Fiyat sayı değil" };
const kilitliCalisma = { id: 1, sezon_ad: "2026-2027", tur: "fiyat_calismasi", ad: "Varsayılan", kilitli: true, urun_sayisi: 3 };

interface FiyatSecenegi {
  /** Satış geçmişi yüklemesi 422 satır hatası döner. */
  satisYukle?: "hata";
  /** Satış geçmişi önizlemesi hatalı satır bildirir. */
  satisOnizle?: "hatali";
}

/** Fiyat Çalışması uçları: çağrılar `k.istekler`e yazılır; liste fiyatı yüklemesinin sorgu parametreleri `sorgular`da tutulur. */
function kurFiyat(k: ReturnType<typeof kur>, secenek: FiyatSecenegi = {}) {
  const sorgular: Record<string, string | null> = {};
  const kaydet = (ad: string, yanit: unknown) => () => {
    k.istekler.push(ad);
    return HttpResponse.json(yanit as Record<string, unknown>);
  };
  sunucu.use(
    http.post(`${T}/aktarim/satin-alma/onizle`, kaydet("satin-alma-onizle", salmaOnizleme)),
    http.post(
      `${T}/aktarim/satin-alma/uygula`,
      kaydet("satin-alma-uygula", {
        malzeme_eklenen: 1,
        kart_guncellenen: 0,
        fiyat_yazilan: 1,
        kodlar: ["HM-9"],
        ayni: 1,
        revize_yazilan: 0,
      }),
    ),
    http.post(`${T}/aktarim/uretim-adetleri/onizle`, kaydet("uretim-onizle", uretimOnizleme)),
    http.post(`${T}/aktarim/uretim-adetleri/uygula`, kaydet("uretim-uygula", { eklenen: 1, guncellenen: 0, uyarilar: [] })),
    http.post(
      `${T}/aktarim/gider-dagitim/onizle`,
      kaydet("gider-onizle", {
        havuz: [havuz("dolum_iscilik", true), havuz("elektrik", true), havuz("yonetim", false)],
        ambalaj: { eski_adet: 0, yeni_adet: 5, degisen: [{ ad: "370 ml", alan: "sinif", eski: null, yeni: "eklendi" }] },
        ozet: ozet({ yeni: 2, ayni: 1 }),
      }),
    ),
    http.post(
      `${T}/aktarim/gider-dagitim/uygula`,
      kaydet("gider-uygula", { havuz: 2, ambalaj: 5, havuz_kodlari: ["dolum_iscilik", "elektrik"] }),
    ),
    http.post(`${T}/satis-gecmisi/onizle`, () => {
      k.istekler.push("satis-onizle");
      const hatalar = secenek.satisOnizle === "hatali" ? [satisHatasi] : [];
      return HttpResponse.json({ okunan: 2, eklenecek: 2, kayitli: 0, hatalar, ozet: ozet({ yeni: 2, ayni: 0 }) });
    }),
    http.post(`${T}/satis-gecmisi/yukle`, () => {
      k.istekler.push("satis-yukle");
      if (secenek.satisYukle === "hata")
        return HttpResponse.json(
          { hata: "dogrulama", mesaj: "1 satır hatalı; hiçbir satır eklenmedi.", alanlar: { hatalar: [satisHatasi] } },
          { status: 422 },
        );
      return HttpResponse.json({ eklenen: 2, hatalar: [], atlanan_kayitli: 0 });
    }),
    http.post(
      `${T}/liste-fiyatlari/onizle`,
      kaydet("liste-onizle", { okunan: 2, yeni: 1, degisen: 1, ayni: 0, hatalar: [], ozet: ozet() }),
    ),
    http.post(`${T}/liste-fiyatlari/yukle`, ({ request }) => {
      k.istekler.push("liste-yukle");
      sorgular.senaryo = new URL(request.url).searchParams.get("senaryo");
      return HttpResponse.json({ yazilan: 2, hatalar: [] });
    }),
  );
  return sorgular;
}

const yuklemeler = (k: ReturnType<typeof kur>) => k.istekler.filter((x) => /yukle|uygula/.test(x));

describe("Dosya Yükle — Fiyat Çalışması dosyaları", () => {
  it("gider dağıtım: neden girilince önizlenir, değişen havuz sayısını yazar ve kendi ucuna yüklenir", async () => {
    const k = kur([gider]);
    kurFiyat(k);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Gider.xlsx");
    const a = await satir("Gider.xlsx");
    expect(a).toHaveTextContent("Veri nereye yazılacak");
    expect(a).toHaveTextContent("Yükleyince bu dosyadaki veri Fiyat Çalışması › Gider Dağıtım ekranında görünür");
    expect(within(a).getByRole("link", { name: /Ekranı aç/ })).toHaveAttribute("href", "/gider");
    expect(a).not.toHaveTextContent("buradan yüklenmez");
    await userEvent.type(await screen.findByLabelText("Değişiklik nedeni"), "Bütçe giderleri");
    await within(a).findByText("Hazır");
    expect(a).toHaveTextContent("2 gider havuzu değişecek (3 havuz okundu), ambalaj sınıfı 0 → 5");
    expect(a).toHaveTextContent("ürün maliyetleri yeniden hesaplanır");
    await userEvent.click(await screen.findByRole("button", { name: "Hepsini yükle (1)" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Evet, yükle" }));
    expect(await within(a).findByText(/Yüklendi: 2 gider havuzu, 5 ambalaj sınıfı yazıldı\./)).toBeInTheDocument();
    expect(yuklemeler(k)).toEqual(["gider-uygula"]);
  });

  it("üretim adetleri: okunamayan satırı olan dosya açık onay verilene kadar yüklenmez; onay sorunlu_onay olarak gider", async () => {
    // Risksiz yükleme, kural 2 (Plan 1b): üretim adetlerinde de okunamayan satır atlanıp kalanı yazılır
    const k = kur([uretim]);
    kurFiyat(k);
    const sorunlu = [{ satir: 4, kod: "U-2", alan: "hedef_uretim", deger: "abc", neden: "sayı değil" }];
    sunucu.use(
      http.post(`${T}/aktarim/uretim-adetleri/onizle`, () => HttpResponse.json({ ...uretimOnizleme, ozet: ozet({ sorunlu, atlanan: 1 }) })),
    );
    kurSayfa(<SmmDosyaYukle />);
    await birak("Uretim.xlsx");
    await userEvent.type(await screen.findByLabelText("Değişiklik nedeni"), "Aralık güncellemesi");
    const a = await satir("Uretim.xlsx");
    expect(await within(a).findByText("1 satır okunamadı")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    await userEvent.click(within(a).getByRole("checkbox", { name: /Bu 1 satır olmadan yükle/ }));
    expect(await within(a).findByText("1 satır atlanacak")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Hepsini yükle (1)" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Evet, yükle" }));
    expect(await within(a).findByText(/Yüklendi: 1 eklenen/)).toBeInTheDocument();
    expect(formlar.find((f) => "sorunlu_onay" in f)).toMatchObject({ sorunlu_onay: true, neden: "Aralık güncellemesi" });
    expect(yuklemeler(k)).toEqual(["uretim-uygula"]);
  });

  it("üretim adetleri: önizlemede konumdan okunan sütun varsa 'Onay gerekiyor' olur ve 'Sütunları onayla' düğmesi çıkar", async () => {
    // Plan 1b: tanıma dosyayı adından tanır (tahminli değil); tahmin önizlemede ortaya çıkar (klasik düzen, konumdan okuma)
    const k = kur([{ ...uretim, okuyucu: "uretim_adetleri" }]);
    kurFiyat(k);
    const uyari = "'Net Süre' sütunu başlık adıyla bulunamadı; klasik düzene göre D sütunundan okundu (başlık: 'NS').";
    sunucu.use(
      http.post(`${T}/aktarim/uretim-adetleri/onizle`, () =>
        HttpResponse.json({ ...uretimOnizleme, ozet: ozet({ tahminli: true, uyarilar: [uyari] }) }),
      ),
    );
    kurSayfa(<SmmDosyaYukle />);
    await birak("Uretim.xlsx");
    await userEvent.type(await screen.findByLabelText("Değişiklik nedeni"), "Aralık güncellemesi");
    const a = await satir("Uretim.xlsx");
    expect(await within(a).findByText("Onay gerekiyor")).toBeInTheDocument();
    expect(within(a).getByRole("button", { name: "Sütunları onayla — Uretim.xlsx" })).toBeEnabled();
    expect(a).toHaveTextContent("klasik düzene göre D sütunundan okundu");
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    expect(yuklemeler(k)).toEqual([]);
  });

  it("satın alma + üretim adetleri + satış geçmişi: çalışma seçimi görünür; neden girilene kadar ilk ikisi bekler, girilince önizlenir", async () => {
    const k = kur([salma, uretim, satis]);
    kurFiyat(k);
    kurSayfa(<SmmDosyaYukle />);
    await screen.findByRole("combobox", { name: "Dönem" });
    expect(screen.queryByRole("combobox", { name: "Çalışma" })).not.toBeInTheDocument(); // çalışma isteyen dosya yokken görünmez
    await birak("SALMA.xlsx", "Uretim.xlsx", "Satis.xlsx");

    expect(await screen.findByRole("combobox", { name: "Çalışma" })).toHaveValue("1");
    const a = await satir("SALMA.xlsx");
    const b = await satir("Uretim.xlsx");
    const c = await satir("Satis.xlsx");
    expect(within(a).getByText("Seçim gerekiyor")).toBeInTheDocument();
    expect(within(b).getByText("Seçim gerekiyor")).toBeInTheDocument();
    expect(a).toHaveTextContent("Fiyat Çalışması › Malzeme Fiyatları · 2026-2027 · Varsayılan");
    expect(within(a).getByRole("link", { name: /Ekranı aç/ })).toHaveAttribute("href", "/fiyatlar");
    expect(within(a).getByLabelText("Geçerlilik tarihi — SALMA.xlsx")).toHaveValue(bugunIso()); // Veri Aktar'daki varsayılan: bugün
    expect(within(b).queryByLabelText(/Geçerlilik tarihi/)).not.toBeInTheDocument();
    expect(within(c).queryByLabelText(/Değişiklik nedeni/)).not.toBeInTheDocument();
    await within(c).findByText("Hazır"); // satış geçmişi bir şey gerektirmez
    expect(k.istekler.filter((x) => x.endsWith("onizle"))).toEqual(["satis-onizle"]);
    expect(screen.getByRole("button", { name: "Hepsini yükle (1)" })).toBeEnabled();

    await userEvent.type(screen.getByLabelText("Değişiklik nedeni"), "Aralık güncellemesi");
    await within(a).findByText("Hazır");
    await within(b).findByText("Hazır");
    expect(within(a).getByLabelText("Değişiklik nedeni — SALMA.xlsx")).toHaveValue("Aralık güncellemesi");
    // her dosya bir kez önizlenir (neden yazılırken yeniden çağrılmaz); akıllı eşleme uyarısı ayrıntı açılmadan görünür
    expect([...k.istekler.filter((x) => x.endsWith("onizle"))].sort()).toEqual(["satin-alma-onizle", "satis-onizle", "uretim-onizle"]);
    const uyari = within(a).getByLabelText("Uyarılar");
    expect(uyari).toHaveTextContent("'Br. Fiyat' sütunu Birim Fiyat olarak okundu");
    expect(uyari.closest("details")).toBeNull();
    expect(within(a).getByLabelText("Yükleme özeti")).toHaveTextContent("Okunan:2");
    expect(yuklemeler(k)).toEqual([]); // hiçbir şey yazılmadı
    expect(screen.getByRole("button", { name: "Hepsini yükle (3)" })).toBeEnabled();
  });

  it("Hepsini yükle: üç dosyayı sırayla kendi uçlarına, çalışma, tarih ve nedenle gönderir; satırdaki neden ortak nedenin yerine geçer", async () => {
    const k = kur([salma, uretim, satis]);
    kurFiyat(k);
    kurSayfa(<SmmDosyaYukle />);
    await birak("SALMA.xlsx", "Uretim.xlsx", "Satis.xlsx");
    await userEvent.type(await screen.findByLabelText("Değişiklik nedeni"), "Aralık güncellemesi");
    const satirNedeni = screen.getByLabelText("Değişiklik nedeni — Uretim.xlsx");
    await userEvent.clear(satirNedeni);
    await userEvent.type(satirNedeni, "Hedef revizyonu");
    await within(await satir("SALMA.xlsx")).findByText("Hazır");
    await within(await satir("Uretim.xlsx")).findByText("Hazır");

    await userEvent.click(await screen.findByRole("button", { name: "Hepsini yükle (3)" }));
    const d = await screen.findByRole("dialog", { name: "3 dosya yüklensin mi?" });
    expect(d).toHaveTextContent("SALMA.xlsx → Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi · 2026-2027 · Varsayılan");
    expect(d).toHaveTextContent("Uretim.xlsx → Fiyat Çalışması › Veri Aktar › Üretim adetleri · 2026-2027 · Varsayılan");
    expect(d).toHaveTextContent(/Satis\.xlsx → Fiyat Çalışması › Satış Geçmişi(?! ·)/); // satış geçmişi çalışmaya bağlı değil
    await userEvent.click(within(d).getByRole("button", { name: "Evet, yükle" }));

    expect(await within(await satir("SALMA.xlsx")).findByText(/Yüklendi: 1 yeni malzeme, 1 fiyat yazıldı\./)).toBeInTheDocument();
    expect(await within(await satir("Uretim.xlsx")).findByText(/Yüklendi: 1 eklenen, 0 güncellenen\./)).toBeInTheDocument();
    expect(await within(await satir("Satis.xlsx")).findByText(/Yüklendi: 2 satır eklendi\./)).toBeInTheDocument();
    expect(yuklemeler(k)).toEqual(["satin-alma-uygula", "uretim-uygula", "satis-yukle"]);

    // önizleme formları: satın almada çalışma + tarih, üretimde yalnız çalışma
    const onizlemeler = formlar.filter((f) => "senaryo" in f && !("neden" in f));
    expect(onizlemeler).toHaveLength(2);
    expect(onizlemeler[0]).toMatchObject({ senaryo: 1, gecerlilik_basi: bugunIso() });
    expect(onizlemeler[1]).not.toHaveProperty("gecerlilik_basi");
    // yükleme formları
    const uygulamalar = formlar.filter((f) => "neden" in f);
    expect(uygulamalar).toHaveLength(2);
    expect(uygulamalar[0]).toMatchObject({
      ...{ senaryo: 1, gecerlilik_basi: bugunIso(), neden: "Aralık güncellemesi" },
      kartlari_guncelle: false,
    });
    expect(uygulamalar[0]).not.toHaveProperty("onay");
    expect(uygulamalar[1]).toMatchObject({ senaryo: 1, neden: "Hedef revizyonu" });
    expect(uygulamalar[1]).not.toHaveProperty("gecerlilik_basi");
    // satış geçmişi: yalnız dosya (önizleme + yükleme)
    expect(formlar.filter((f) => Object.keys(f).join() === "dosya")).toHaveLength(2);
  });

  it("satış geçmişi 422 satır hatası: hata satırda satır numarasıyla görünür, diğer dosyalar yüklenir", async () => {
    const k = kur([salma, satis, uretim]);
    kurFiyat(k, { satisYukle: "hata" });
    kurSayfa(<SmmDosyaYukle />);
    await birak("SALMA.xlsx", "Satis.xlsx", "Uretim.xlsx");
    await userEvent.type(await screen.findByLabelText("Değişiklik nedeni"), "Aralık");
    await hepsiniYukle(3);

    const c = await satir("Satis.xlsx");
    const hata = await within(c).findByRole("alert");
    expect(hata).toHaveTextContent("Yüklenemedi: 1 satır hatalı; hiçbir satır eklenmedi.");
    expect(within(hata).getByLabelText("Hatalı satırlar")).toHaveTextContent("Satır 3: Fiyat sayı değil");
    expect(await within(await satir("SALMA.xlsx")).findByText(/Yüklendi: 1 yeni malzeme/)).toBeInTheDocument();
    expect(await within(await satir("Uretim.xlsx")).findByText(/Yüklendi: 1 eklenen/)).toBeInTheDocument();
    expect(yuklemeler(k)).toEqual(["satin-alma-uygula", "satis-yukle", "uretim-uygula"]);
  });

  it("önizlemede hatalı satır (satış geçmişi): 'N sorunlu satır' olur, yüklenmeye hazır sayılmaz; iki satış dosyası çakışma değildir", async () => {
    const k = kur([satis, { ...satis, dosya: "Satis-2.xlsx" }]);
    kurFiyat(k, { satisOnizle: "hatali" });
    kurSayfa(<SmmDosyaYukle />);
    await birak("Satis.xlsx", "Satis-2.xlsx");
    const a = await satir("Satis.xlsx");
    await within(a).findByText("1 sorunlu satır");
    await within(await satir("Satis-2.xlsx")).findByText("1 sorunlu satır");
    expect(within(a).getByRole("alert")).toHaveTextContent("Tek hatalı satırda dosyanın tamamı reddedilir");
    expect(within(a).getByRole("table", { name: "Sorunlu satırlar" })).toHaveTextContent("Fiyat sayı değil");
    expect(screen.queryByText(/Aynı yere iki dosya/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hepsini yükle (0)" })).toBeDisabled();
    expect(screen.queryByRole("combobox", { name: "Çalışma" })).not.toBeInTheDocument(); // satış geçmişi çalışma gerektirmez
  });

  it("kilitli çalışma: çalışma gerektiren dosya 'Çalışma kilitli' olur, önizlenmez ve yüklenmez; satış geçmişi yüklenir", async () => {
    const k = kur([salma, satis]);
    kurFiyat(k);
    sunucu.use(http.get(`${T}/senaryolar`, () => HttpResponse.json({ kayitlar: [kilitliCalisma], toplam: 1 })));
    kurSayfa(<SmmDosyaYukle />);
    await birak("SALMA.xlsx", "Satis.xlsx");
    await userEvent.type(await screen.findByLabelText("Değişiklik nedeni"), "Aralık");
    const a = await satir("SALMA.xlsx");
    expect(await within(a).findByText("Çalışma kilitli")).toBeInTheDocument();
    expect(a).toHaveTextContent("2026-2027 · Varsayılan kilitli (onaylı); bu çalışmaya yüklenemez.");
    await hepsiniYukle(1);
    expect(await within(await satir("Satis.xlsx")).findByText(/Yüklendi: 2 satır eklendi/)).toBeInTheDocument();
    expect(k.istekler).not.toContain("satin-alma-onizle");
    expect(yuklemeler(k)).toEqual(["satis-yukle"]);
    expect(within(a).getByText("Çalışma kilitli")).toBeInTheDocument();
  });

  it("SMM ve Fiyat Çalışması dosyaları birlikte: dönem ve çalışma seçimleri yan yana, ikisi de kendi ucuna yüklenir", async () => {
    const k = kur([alim, salma]);
    kurFiyat(k);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Alimlar.xlsx", "SALMA.xlsx");
    expect(await screen.findByRole("combobox", { name: "Dönem" })).toHaveValue("7");
    expect(await screen.findByRole("combobox", { name: "Çalışma" })).toHaveValue("1");
    await within(await satir("Alimlar.xlsx")).findByText("1 satır okunamadı"); // SMM dosyası nedeni beklemez
    await sorunluyuOnayla("Alimlar.xlsx");
    await userEvent.type(screen.getByLabelText("Değişiklik nedeni"), "Aralık");
    await within(await satir("SALMA.xlsx")).findByText("Hazır");

    await userEvent.click(await screen.findByRole("button", { name: "Hepsini yükle (2)" }));
    const d = await screen.findByRole("dialog", { name: "2 dosya yüklensin mi?" });
    expect(d).toHaveTextContent("Alimlar.xlsx → Maliyet Muhasebesi › Veri Girişi › Alımlar · Ekim 2026");
    expect(d).toHaveTextContent("SALMA.xlsx → Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi · 2026-2027 · Varsayılan");
    await userEvent.click(within(d).getByRole("button", { name: "Evet, yükle" }));
    expect(await within(await satir("Alimlar.xlsx")).findByText(/Yüklendi: 1 yeni, 2 değişen/)).toBeInTheDocument();
    expect(await within(await satir("SALMA.xlsx")).findByText(/Yüklendi: 1 yeni malzeme/)).toBeInTheDocument();
    expect(yuklemeler(k)).toEqual(["veri-yukle:7:alim", "satin-alma-uygula"]);
    expect(k.enCokEszamanli).toBe(1);
  });

  it("liste fiyatları: seçili çalışma sorgu parametresi olarak gider ve satırda yazar", async () => {
    const k = kur([listeFiyat]);
    const sorgular = kurFiyat(k);
    kurSayfa(<SmmDosyaYukle />);
    await birak("Liste.xlsx");
    const a = await satir("Liste.xlsx");
    await within(a).findByText("Hazır");
    expect(a).toHaveTextContent("Satırlara seçili çalışmanın bugünkü bölenleri yazılır: 2026-2027 · Varsayılan.");
    await hepsiniYukle(1);
    expect(await within(a).findByText(/Yüklendi: 2 satır yazıldı\./)).toBeInTheDocument();
    expect(sorgular.senaryo).toBe("1");
  });
});
