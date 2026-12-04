import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, onTestFinished } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { sunucu } from "@/test/msw/sunucu";
import { bosOzet } from "@/test/msw/isleyiciler-aktarim";
import { SenaryoSaglayici } from "@/bilesenler/SenaryoSecici";
import type { AktarimOnizleReceteAgaci, AktarimUygulaReceteAgaci, ReceteAgaciUrunu } from "@/api/tipler";
import ReceteAktar from "../ReceteAktar";
import { ReceteAgaciAktar, varsayilanSecim } from "./ReceteAgaciAktar";

beforeAll(() => sunucu.listen({ onUnhandledFrame: "error" }));
afterEach(() => sunucu.resetHandlers());
afterAll(() => sunucu.close());
beforeEach(() => localStorage.clear());

const urun = (kod: string, ad: string, durum: ReceteAgaciUrunu["durum"], ek: Partial<ReceteAgaciUrunu> = {}): ReceteAgaciUrunu => ({
  kod,
  ad,
  durum,
  satir_sayisi: 10,
  eksik_satir: 0,
  secili: durum === "yeni_urun" || durum === "recetesiz",
  kartsiz_malzeme: 0,
  yari_mamuller: [],
  yari_mamul_kodu: null,
  alternatif: "",
  mevcut_satir_sayisi: null,
  ...ek,
});

const UYARI = "Canias reçetesi bütçe reçetesiyle aynı olmayabilir — doğrulanmalı";

const onizleme: AktarimOnizleReceteAgaci = {
  bicim: "tblresult",
  urunler: [
    urun("03.001", "Yeni Turşu", "yeni_urun", {
      satir_sayisi: 12,
      kartsiz_malzeme: 2,
      yari_mamuller: ["02.001"],
      yari_mamul_kodu: "02.001",
    }),
    urun("03.002", "Acı Sos", "recetesiz", { satir_sayisi: 8 }),
    urun("03.003", "Biber Turşusu", "farkli", { satir_sayisi: 21, mevcut_satir_sayisi: 19 }),
    urun("03.004", "Salatalık Turşusu", "ayni", { satir_sayisi: 15, mevcut_satir_sayisi: 15 }),
  ],
  hatali: [{ kod: "03.009", ad: "Döngülü Ürün", mesaj: "ürün ağacında döngü var" }],
  sayilar: {
    urun: 5,
    yeni_urun: 1,
    recetesiz: 1,
    ayni: 1,
    farkli: 1,
    sorunlu: 1,
    yari_mamulsuz: 3,
    cok_yari_mamullu: 0,
    kartsiz_malzeme: 2,
    dosyadaki_urun_agaci: 40,
    eksik_receteli: 0,
  },
  kartsiz_malzemeler: ["20.501", "20.502"],
  ornek: null,
  ayrinti: null,
  ozet: { ...bosOzet, okunan: 120, uyarilar: [UYARI] },
};

const ayrinti: AktarimOnizleReceteAgaci["ayrinti"] = {
  kod: "03.003",
  ad: "Biber Turşusu",
  satirlar: [
    { seviye: 0, malzeme_kodu: "02.003", ad: "Biber Dolum", miktar: "1", birim: "AD", fire_override: "0", dugum_tipi: "ara_mamul" },
    { seviye: 1, malzeme_kodu: "01.100", ad: "Taze Biber", miktar: "0.45", birim: "KG", fire_override: "0.05", dugum_tipi: "yaprak" },
  ],
};

/** Gönderilen metin form alanlarını yakalar (MSW'de multipart gövde okunamıyor); diziler tekrar eden adla eklenir. */
function alanlariYakala(): [string, string][] {
  const giden: [string, string][] = [];
  const asil = FormData.prototype.append;
  FormData.prototype.append = function (this: FormData, ad: string, deger: string | Blob, dosyaAdi?: string) {
    if (typeof deger === "string") giden.push([ad, deger]);
    return dosyaAdi === undefined ? asil.call(this, ad, deger as string) : asil.call(this, ad, deger as Blob, dosyaAdi);
  } as typeof FormData.prototype.append;
  onTestFinished(() => {
    FormData.prototype.append = asil;
  });
  return giden;
}

const sonYuklemeYok = http.get("*/api/v1/aktarim/recete-agaci/son-yukleme", () => HttpResponse.json({ son: null }));
const onizleIsleyici = (yanit: AktarimOnizleReceteAgaci = onizleme) =>
  http.post("*/api/v1/aktarim/recete-agaci/onizle", () => HttpResponse.json(yanit));

function kur() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/recete-aktar?senaryo=1"]}>
        <SenaryoSaglayici>
          <Routes>
            <Route path="/recete-aktar" element={<ReceteAktar />} />
          </Routes>
        </SenaryoSaglayici>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const excel = () =>
  new File(["x"], ["urun-agaci", "xlsx"].join("."), { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });

async function agacAkisi(u: ReturnType<typeof userEvent.setup>) {
  await waitFor(() => expect(localStorage.getItem("fiyat-calismasi.senaryo")).toBe("1"));
  await u.click(screen.getByRole("tab", { name: "Ürün reçetesi" }));
  await u.click(screen.getByRole("radio", { name: "Canias ürün ağacından toplu yükle" }));
}

async function onizle(u: ReturnType<typeof userEvent.setup>) {
  await agacAkisi(u);
  await u.upload(screen.getByLabelText("Canias ürün ağacı dosyası"), excel());
  await u.click(screen.getByRole("button", { name: "Önizle" }));
  return screen.findByRole("region", { name: "Ürün ağacı önizlemesi" });
}

const kutu = (kod: string, ad: string) => screen.getByRole("checkbox", { name: `Yükle: ${kod} ${ad}` });

describe("varsayilanSecim", () => {
  it("backend önerisini izler; aynı olan ürün seçilmez", () => {
    const l = [urun("A", "a", "yeni_urun"), urun("B", "b", "farkli"), urun("C", "c", "ayni", { secili: true })];
    expect([...varsayilanSecim(l)]).toEqual(["A"]);
  });
});

describe("Ürün reçetesi sekmesi - yükleme yolu seçimi", () => {
  it("varsayılan ürün sayfası şablonu akışıdır; Canias seçilince yalnız toplu yükleme görünür", async () => {
    const u = userEvent.setup();
    sunucu.use(sonYuklemeYok);
    kur();
    await waitFor(() => expect(localStorage.getItem("fiyat-calismasi.senaryo")).toBe("1"));
    await u.click(screen.getByRole("tab", { name: "Ürün reçetesi" }));
    expect(screen.getByRole("radio", { name: "Ürün sayfası şablonundan" })).toBeChecked();
    expect(screen.getByRole("form", { name: "Dosyadan reçete aktar" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Elle reçete girişi" })).toBeInTheDocument();

    await u.click(screen.getByRole("radio", { name: "Canias ürün ağacından toplu yükle" }));
    expect(screen.getByRole("form", { name: "Canias ürün ağacından toplu reçete yükle" })).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Dosyadan reçete aktar" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Önizle" })).toBeDisabled(); // dosya yok
  });
});

describe("Canias ürün ağacından toplu reçete", () => {
  it("önizleme: sayılar, uyarılar, kartsız malzeme kutusu, tablo ve varsayılan seçim", async () => {
    const u = userEvent.setup();
    const giden = alanlariYakala();
    sunucu.use(sonYuklemeYok, onizleIsleyici());
    kur();
    const bolge = await onizle(u);
    expect(giden).toContainEqual(["senaryo", "1"]);
    expect(giden.some(([k]) => k === "ayrinti" || k === "neden")).toBe(false);

    const sayilar = within(bolge).getByLabelText("Önizleme sayıları");
    const sayi = (ad: string) => within(sayilar).getByText(ad).parentElement as HTMLElement;
    expect(sayi("Toplam ürün")).toHaveTextContent("5");
    expect(sayi("Yeni ürün kartı açılacak")).toHaveTextContent("1");
    expect(sayi("Reçetesi yok")).toHaveTextContent("1");
    expect(sayi("Mevcutla aynı")).toHaveTextContent("1");
    expect(sayi("Mevcuttan farklı")).toHaveTextContent("1");
    expect(sayi("Yazılamayacak")).toHaveTextContent("1");

    // Muhasebe güvencesi: uyarılar her zaman görünür.
    expect(within(bolge).getByRole("list", { name: "Uyarılar" })).toHaveTextContent(UYARI);

    const not = within(bolge).getByRole("note", { name: "Kartı olmayan malzemeler" });
    expect(not).toHaveTextContent(
      "2 malzemenin kartı yok; bu malzemelerin fiyatı olmadığı için maliyet hesaplanamaz. Önce Satın alma fiyat listesiyle açın.",
    );
    expect(not).toHaveTextContent("20.501, 20.502");

    const tablo = within(bolge).getByRole("table", { name: "Ürün ağacındaki ürünler" });
    expect(within(tablo).getByText("mevcut 19 → yeni 21")).toBeInTheDocument();
    expect(within(tablo).getByText("02.001")).toBeInTheDocument();
    expect(within(tablo).getByText("Reçetesi yok")).toBeInTheDocument();
    expect(kutu("03.001", "Yeni Turşu")).toBeChecked();
    expect(kutu("03.002", "Acı Sos")).toBeChecked();
    expect(kutu("03.003", "Biber Turşusu")).not.toBeChecked();
    expect(kutu("03.004", "Salatalık Turşusu")).not.toBeChecked();
    expect(kutu("03.004", "Salatalık Turşusu")).toBeDisabled();
    expect(within(bolge).getByText("Seçili 2 ürün")).toBeInTheDocument();

    const yazilamayan = within(bolge).getByRole("region", { name: "Yazılamayacak ürünler" });
    expect(yazilamayan).toHaveTextContent("03.009");
    expect(yazilamayan).toHaveTextContent("ürün ağacında döngü var");
  });

  it("kartsız malzeme yoksa bilgi kutusu görünmez", async () => {
    const u = userEvent.setup();
    sunucu.use(
      sonYuklemeYok,
      onizleIsleyici({ ...onizleme, kartsiz_malzemeler: [], sayilar: { ...onizleme.sayilar, kartsiz_malzeme: 0 } }),
    );
    kur();
    const bolge = await onizle(u);
    expect(within(bolge).queryByRole("note", { name: "Kartı olmayan malzemeler" })).not.toBeInTheDocument();
  });

  it("toplu seçim düğmeleri, farklı ürün uyarısı, arama ve durum süzgeci", async () => {
    const u = userEvent.setup();
    sunucu.use(sonYuklemeYok, onizleIsleyici());
    kur();
    const bolge = await onizle(u);
    const toplu = within(bolge).getByRole("group", { name: "Toplu seçim" });

    await u.click(within(toplu).getByRole("button", { name: "Hiçbiri" }));
    expect(within(bolge).getByText("Seçili 0 ürün")).toBeInTheDocument();
    expect(kutu("03.001", "Yeni Turşu")).not.toBeChecked();
    expect(screen.getByRole("button", { name: "0 ürünün reçetesini yükle" })).toBeDisabled();

    await u.click(within(toplu).getByRole("button", { name: "Farklı olanları da seç" }));
    expect(kutu("03.003", "Biber Turşusu")).toBeChecked();
    expect(within(bolge).getByText("Mevcut reçetenin yerine yeni versiyon yazılacak.")).toBeInTheDocument();
    expect(within(bolge).getByText("Seçili 1 ürün")).toBeInTheDocument();

    await u.click(within(toplu).getByRole("button", { name: "Reçetesi olmayanların hepsi" }));
    expect(kutu("03.001", "Yeni Turşu")).toBeChecked();
    expect(kutu("03.002", "Acı Sos")).toBeChecked();
    expect(kutu("03.003", "Biber Turşusu")).not.toBeChecked();
    expect(within(bolge).queryByText("Mevcut reçetenin yerine yeni versiyon yazılacak.")).not.toBeInTheDocument();

    await u.type(within(bolge).getByLabelText("Ürün ara"), "acı");
    expect(screen.queryByRole("checkbox", { name: "Yükle: 03.001 Yeni Turşu" })).not.toBeInTheDocument();
    expect(kutu("03.002", "Acı Sos")).toBeInTheDocument();
    expect(within(bolge).getByText(/gösterilen 1 \/ 4/)).toBeInTheDocument();
    // Süzgeç seçimi değiştirmez.
    expect(within(bolge).getByText("Seçili 2 ürün")).toBeInTheDocument();

    await u.clear(within(bolge).getByLabelText("Ürün ara"));
    await u.selectOptions(within(bolge).getByLabelText("Durum"), "farkli");
    expect(kutu("03.003", "Biber Turşusu")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Yükle: 03.002 Acı Sos" })).not.toBeInTheDocument();
  });

  it("eksik reçeteli ürün seçilemez: kutusu kapalıdır, toplu seçim onu almaz, nedeni satırda yazar", async () => {
    const u = userEvent.setup();
    const urunler = [
      urun("03.001", "Yeni Turşu", "yeni_urun"),
      urun("03.009", "Eksik Turşu", "yeni_urun", { eksik_satir: 2, secili: false }),
    ];
    sunucu.use(sonYuklemeYok, onizleIsleyici({ ...onizleme, urunler }));
    kur();
    const bolge = await onizle(u);
    expect(kutu("03.009", "Eksik Turşu")).toBeDisabled();
    expect(within(bolge).getByText(/Reçete eksik: 2 satır okunamadı/)).toBeInTheDocument();
    await u.click(
      within(within(bolge).getByRole("group", { name: "Toplu seçim" })).getByRole("button", { name: "Reçetesi olmayanların hepsi" }),
    );
    expect(kutu("03.009", "Eksik Turşu")).not.toBeChecked();
    expect(kutu("03.001", "Yeni Turşu")).toBeChecked();
    expect([...varsayilanSecim([urun("X", "x", "yeni_urun", { eksik_satir: 1 })])]).toEqual([]);
  });

  it("ürüne tıklanınca önizleme ucu ayrinti ile yeniden çağrılır ve reçete ağacı görünür", async () => {
    const u = userEvent.setup();
    const giden = alanlariYakala();
    let cagri = 0;
    sunucu.use(
      sonYuklemeYok,
      http.post("*/api/v1/aktarim/recete-agaci/onizle", () => {
        cagri += 1;
        return HttpResponse.json(cagri === 1 ? onizleme : { ...onizleme, ayrinti });
      }),
    );
    kur();
    await onizle(u);
    await u.click(screen.getByRole("button", { name: "Reçete ağacını göster: 03.003" }));

    const agac = await screen.findByRole("region", { name: "Reçete ağacı: 03.003" });
    expect(await within(agac).findByText("Taze Biber")).toBeInTheDocument();
    expect(cagri).toBe(2);
    expect(giden).toContainEqual(["ayrinti", "03.003"]);
    expect(within(agac).getByText("Ara mamul")).toBeInTheDocument();
    expect(within(agac).getByText("0,45")).toBeInTheDocument();
    expect(within(agac).getByText("%5")).toBeInTheDocument();
    expect(within(agac).getByText("Taze Biber").closest("tr")).toHaveAttribute("data-seviye", "1");

    await u.click(screen.getByRole("button", { name: "Reçete ağacını gizle: 03.003" }));
    expect(screen.queryByRole("region", { name: "Reçete ağacı: 03.003" })).not.toBeInTheDocument();
  });

  it("uygula: neden zorunlu, onay dökümü, seçilen kodlar urunler alanında gider, sonuç ve yeni ürün notu", async () => {
    const u = userEvent.setup();
    const giden = alanlariYakala();
    let uygulandi = 0;
    const yanit: AktarimUygulaReceteAgaci = {
      uygulanan: [
        { kod: "03.001", versiyon: 1, yeni_urun: true },
        { kod: "03.003", versiyon: 4, yeni_urun: false },
      ],
      yeni_urun: 1,
      atlanan: ["03.002"],
    };
    sunucu.use(
      sonYuklemeYok,
      onizleIsleyici(),
      http.post("*/api/v1/aktarim/recete-agaci/uygula", () => {
        uygulandi += 1;
        return HttpResponse.json(yanit);
      }),
    );
    kur();
    await onizle(u);
    await u.click(kutu("03.003", "Biber Turşusu")); // farklı olan da seçilir

    const dugme = screen.getByRole("button", { name: "3 ürünün reçetesini yükle" });
    expect(dugme).toBeDisabled(); // neden boş
    await u.type(screen.getByLabelText("Değişiklik nedeni"), "Canias ürün ağacı ilk yükleme");
    expect(dugme).toBeEnabled();
    giden.length = 0;
    await u.click(dugme);

    const diyalog = await screen.findByRole("dialog");
    expect(uygulandi).toBe(0); // onaylanmadan yazılmaz
    expect(diyalog).toHaveTextContent("1 yeni ürün kartı açılacak");
    expect(diyalog).toHaveTextContent("2 ürüne ilk kez reçete yazılacak");
    expect(diyalog).toHaveTextContent("1 mevcut reçetenin yerine yeni versiyon gelecek");
    await u.click(within(diyalog).getByRole("button", { name: "3 reçeteyi yükle" }));

    const sonuc = await screen.findByRole("region", { name: "Yükleme sonucu" });
    expect(uygulandi).toBe(1);
    expect(giden.filter(([k]) => k === "urunler").map(([, v]) => v)).toEqual(["03.001", "03.002", "03.003"]);
    expect(giden).toContainEqual(["neden", "Canias ürün ağacı ilk yükleme"]);
    expect(giden).toContainEqual(["senaryo", "1"]);
    expect(sonuc).toHaveTextContent("2 reçete yazıldı, 1 yeni ürün kartı açıldı; 1 ürün aynı olduğu için atlandı.");
    expect(sonuc).toHaveTextContent("Yeni açılan ürünlerde maliyet, üretim bilgisi girilene kadar hesaplanmaz");
    expect(within(sonuc).getByRole("link", { name: "Üretim Adetleri" })).toHaveAttribute("href", "/uretim-adetleri");
    expect(within(sonuc).getByRole("link", { name: "Veri Kontrolü" })).toHaveAttribute("href", "/veri-kontrolu");
    // Eskimiş önizlemeyle ikinci kez yüklenmesin.
    expect(screen.queryByRole("region", { name: "Ürün ağacı önizlemesi" })).not.toBeInTheDocument();
  });

  it("onay penceresinde vazgeçilirse yazılmaz; sunucu 409 kilitli derse mesaj satır içinde görünür", async () => {
    const u = userEvent.setup();
    let uygulandi = 0;
    sunucu.use(
      sonYuklemeYok,
      onizleIsleyici(),
      http.post("*/api/v1/aktarim/recete-agaci/uygula", () => {
        uygulandi += 1;
        return HttpResponse.json({ hata: "kilitli", mesaj: "Çalışma kilitli; reçete yazılamaz", alanlar: {} }, { status: 409 });
      }),
    );
    kur();
    await onizle(u);
    await u.type(screen.getByLabelText("Değişiklik nedeni"), "x");
    await u.click(screen.getByRole("button", { name: "2 ürünün reçetesini yükle" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Vazgeç" }));
    expect(uygulandi).toBe(0);

    await u.click(screen.getByRole("button", { name: "2 ürünün reçetesini yükle" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "2 reçeteyi yükle" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Çalışma kilitli; reçete yazılamaz");
    expect(screen.queryByRole("region", { name: "Yükleme sonucu" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Ürün ağacı önizlemesi" })).toBeInTheDocument();
  });

  it("422 mamul_yok mesajı olduğu gibi gösterilir", async () => {
    const u = userEvent.setup();
    const mesaj = "Dosyada 03 ile başlayan satış mamulü bulunamadı";
    sunucu.use(
      sonYuklemeYok,
      http.post("*/api/v1/aktarim/recete-agaci/onizle", () =>
        HttpResponse.json({ hata: "dogrulama", kod: "mamul_yok", mesaj, alanlar: {} }, { status: 422 }),
      ),
    );
    kur();
    await agacAkisi(u);
    await u.upload(screen.getByLabelText("Canias ürün ağacı dosyası"), excel());
    await u.click(screen.getByRole("button", { name: "Önizle" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(mesaj);
    expect(screen.queryByRole("region", { name: "Ürün ağacı önizlemesi" })).not.toBeInTheDocument();
  });

  it("kilitli çalışmada önizleme yapılır ama yükleme düğmesi kapalıdır", async () => {
    const u = userEvent.setup();
    sunucu.use(
      sonYuklemeYok,
      onizleIsleyici(),
      http.get("*/api/v1/senaryolar", () =>
        HttpResponse.json({
          kayitlar: [{ id: 1, sezon_ad: "2026-2027", tur: "fiyat_calismasi", ad: "Kilitli", kilitli: true, urun_sayisi: 3 }],
          toplam: 1,
        }),
      ),
    );
    kur();
    const bolge = await onizle(u);
    await u.type(screen.getByLabelText("Değişiklik nedeni"), "x");
    const dugme = screen.getByRole("button", { name: "2 ürünün reçetesini yükle" });
    expect(dugme).toBeDisabled();
    expect(dugme).toHaveAttribute("title", "Senaryo kilitli");
    expect(within(bolge).getByText("Senaryo kilitli: reçete yüklenemez.")).toBeInTheDocument();
  });

  it("düzenleme kilidi kapalıyken yükleme düğmesi kapalıdır", async () => {
    const u = userEvent.setup();
    sessionStorage.removeItem("fiyat-calismasi.duzenleme-acik-bitis");
    sunucu.use(sonYuklemeYok, onizleIsleyici());
    kur();
    await onizle(u);
    await u.type(screen.getByLabelText("Değişiklik nedeni"), "x");
    expect(screen.getByRole("button", { name: "2 ürünün reçetesini yükle" })).toBeDisabled();
  });

  it("çok ürün sayfalanır; seçim ürün kodu kümesidir ve sayfalar arasında korunur", async () => {
    const u = userEvent.setup();
    // Not: jsdom + MSW büyük yanıt gövdesini okuyamadığı için (akış erken kapanır) sayfa boyu burada küçültülür.
    const cok = Array.from({ length: 25 }, (_, i) => urun(`03.${String(i + 1).padStart(3, "0")}`, `Ürün ${i + 1}`, "recetesiz"));
    sunucu.use(sonYuklemeYok, onizleIsleyici({ ...onizleme, urunler: cok, hatali: [], sayilar: { ...onizleme.sayilar, urun: 25 } }));
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/recete-aktar?senaryo=1"]}>
          <SenaryoSaglayici>
            <ReceteAgaciAktar sayfaBoyu={10} />
          </SenaryoSaglayici>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await waitFor(() => expect(localStorage.getItem("fiyat-calismasi.senaryo")).toBe("1"));
    await u.upload(screen.getByLabelText("Canias ürün ağacı dosyası"), excel());
    await u.click(screen.getByRole("button", { name: "Önizle" }));
    const bolge = await screen.findByRole("region", { name: "Ürün ağacı önizlemesi" });
    const tablo = within(bolge).getByRole("table", { name: "Ürün ağacındaki ürünler" });
    expect(within(tablo).getAllByRole("checkbox")).toHaveLength(10);
    expect(within(bolge).getByText("Seçili 25 ürün")).toBeInTheDocument();
    expect(within(bolge).getByText("Sayfa 1 / 3")).toBeInTheDocument();
    await u.click(kutu("03.001", "Ürün 1"));
    await u.click(within(bolge).getByRole("button", { name: "Sonraki" }));
    expect(kutu("03.011", "Ürün 11")).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: "Yükle: 03.001 Ürün 1" })).not.toBeInTheDocument();
    expect(within(bolge).getByText("Seçili 24 ürün")).toBeInTheDocument();
    await u.click(within(bolge).getByRole("button", { name: "Önceki" }));
    expect(kutu("03.001", "Ürün 1")).not.toBeChecked();
  });

  it("son yükleme şeridi ürün ağacı yoluyla sorulur ve geri alınabilir", async () => {
    const u = userEvent.setup();
    let geriAlindi = 0;
    sunucu.use(
      http.get("*/api/v1/aktarim/recete-agaci/son-yukleme", ({ request }) =>
        HttpResponse.json({
          son:
            new URL(request.url).searchParams.get("senaryo") === "1" && geriAlindi === 0
              ? { id: 7, zaman: "2026-12-02T09:00:00", olusturan: "esma", ozet: "Ürün ağacından reçeteler: 12 ürün", kaynak_dosya: null }
              : null,
        }),
      ),
      http.post("*/api/v1/aktarim/recete-agaci/son-yuklemeyi-geri-al", () => {
        geriAlindi += 1;
        return HttpResponse.json({ mesaj: "Son yükleme geri alındı" });
      }),
    );
    kur();
    await agacAkisi(u);
    const serit = await screen.findByLabelText("Son yükleme");
    expect(serit).toHaveTextContent("Ürün ağacından reçeteler: 12 ürün");
    await u.click(within(serit).getByRole("button", { name: "Geri al" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Geri al" }));
    expect(await screen.findByText("Son yükleme geri alındı")).toBeInTheDocument();
    expect(geriAlindi).toBe(1);
  });
});
