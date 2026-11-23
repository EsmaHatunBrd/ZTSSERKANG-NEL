import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createBrowserRouter, createMemoryRouter, Outlet, RouterProvider } from "react-router-dom";
import { http, HttpResponse } from "msw";
import type { AnalizSatiri } from "@/api/tipler";
import { Kabuk } from "@/bilesenler/Kabuk";
import { SenaryoSaglayici } from "@/bilesenler/SenaryoSecici";
import { TooltipProvider } from "@/bilesenler/ui/tooltip";
import { urunIsleyicileri } from "@/test/msw/isleyiciler-urun";
import { urunExcelIsleyicileri } from "@/test/msw/isleyiciler-urun-excel";
import { sunucu } from "@/test/msw/sunucu";
import KurRiski from "./KurRiski";
import UrunMaliyeti from "./UrunMaliyeti";
import YaOlursa from "./YaOlursa";
import ZamEtkisi from "./ZamEtkisi";

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  sunucu.listen({ onUnhandledFrame: "error" });
});
afterEach(() => sunucu.resetHandlers());
afterAll(() => sunucu.close());
beforeEach(() => localStorage.clear());

const T = "*/api/v1";

const qcYeni = () => new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });

function satir(kod: string, ad: string): AnalizSatiri {
  return {
    kod,
    ad,
    hat: "Niko",
    hata: null,
    maliyet_once: "30",
    maliyet_sonra: "32",
    fark_tl: "2",
    fark_yuzde: "0.0667",
    satis_once: "36",
    satis_sonra: "38",
    kar_orani: "0.2",
    mevcut_fiyatla_kar: "0.12",
    esik_alti: false,
  };
}
const ozet = { urun_sayisi: 1, etkilenen: 1, ort_fark_yuzde: "0.06", en_yuksek_fark_yuzde: "0.06", esik_alti: 0, hatali: 0 };

/** Ya olursa isteklerinin sorgu parametreleri (sırayla). */
function yaOlursaIsleyicisi(istekler: URLSearchParams[]) {
  return http.get(`${T}/analiz/ya-olursa`, ({ request }) => {
    istekler.push(new URL(request.url).searchParams);
    return HttpResponse.json({
      varsayimlar: {},
      marj_esigi: "0.10",
      ozet,
      kayitlar: [satir("URUN-001", "Biber Turşusu")],
    });
  });
}

/** Analiz sayfası + ürün ekranı, bellek yönlendiricisinde (ürün ekranının ayrılma engeli veri yönlendiricisi ister). */
function kurAnaliz(yol: string) {
  const { isleyiciler } = urunIsleyicileri({});
  sunucu.use(...isleyiciler, ...urunExcelIsleyicileri({}).isleyiciler);
  const yon = createMemoryRouter(
    [
      {
        element: (
          <SenaryoSaglayici>
            <Outlet />
          </SenaryoSaglayici>
        ),
        children: [
          { path: "/ya-olursa", element: <YaOlursa /> },
          { path: "/zam-etkisi", element: <ZamEtkisi /> },
          { path: "/kur-riski", element: <KurRiski /> },
          { path: "/urunler/:kod", element: <UrunMaliyeti /> },
        ],
      },
    ],
    { initialEntries: [yol] },
  );
  render(
    <QueryClientProvider client={qcYeni()}>
      <RouterProvider router={yon} />
    </QueryClientProvider>,
  );
  return yon;
}

describe("Üst çubukta Geri düğmesi", () => {
  it("ilk sayfada yok; uygulama içinde gezinince görünür, tıklayınca önceki ekrana döner", async () => {
    // Uygulamadaki gibi tarayıcı geçmişi (history.state.idx) kullanılır.
    window.history.replaceState(null, "", "/parametreler?senaryo=1");
    const yon = createBrowserRouter([
      {
        path: "/",
        element: <Kabuk />,
        children: [
          { path: "parametreler", element: <div>Parametreler sayfası</div> },
          { path: "smm", element: <div>SMM sayfası</div> },
        ],
      },
    ]);
    render(
      <QueryClientProvider client={qcYeni()}>
        <TooltipProvider>
          <RouterProvider router={yon} />
        </TooltipProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Parametreler sayfası")).toBeInTheDocument();
    // Senaryo seçici yüklenip adrese ?senaryo= yazsa da (replace) ilk sayfa sayılır.
    await screen.findByLabelText("Senaryo");
    expect(screen.queryByRole("button", { name: "Geri" })).not.toBeInTheDocument();

    const kenar = screen.getByRole("complementary");
    await userEvent.click(within(kenar).getByRole("link", { name: "Maliyet Muhasebesi" }));
    expect(await screen.findByText("SMM sayfası")).toBeInTheDocument();
    const geri = screen.getByRole("button", { name: "Geri" });
    expect(geri).toHaveAttribute("title", "Önceki ekrana dön (Alt+←)");

    await userEvent.click(geri);
    expect(await screen.findByText("Parametreler sayfası")).toBeInTheDocument();
    expect(yon.state.location.pathname).toBe("/parametreler");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Geri" })).not.toBeInTheDocument());
  });
});

describe("Ürün ekranında nereden gelindiği", () => {
  it("Ya olursa'dan gelince 'Geri: Ya olursa' bağlantısı girdili adrese döner; kutular dolu, sonuç gelir", async () => {
    const istekler: URLSearchParams[] = [];
    sunucu.use(yaOlursaIsleyicisi(istekler));
    const yon = kurAnaliz("/ya-olursa?senaryo=1&kur=8&ambalaj=0&hammadde=0&adet=0");
    await userEvent.click(await screen.findByText("Biber Turşusu"));
    await waitFor(() => expect(yon.state.location.pathname).toBe("/urunler/URUN-001"));
    const baglanti = await screen.findByRole("link", { name: "Geri: Ya olursa" });
    expect(baglanti).toHaveAttribute("href", "/ya-olursa?senaryo=1&kur=8&ambalaj=0&hammadde=0&adet=0");

    await userEvent.click(baglanti);
    expect(await screen.findByLabelText("Döviz kuru değişimi (%)")).toHaveValue("8");
    expect(await screen.findByText("Biber Turşusu")).toBeInTheDocument();
    expect(istekler.at(-1)?.get("kur")).toBe("0.08");
  });

  it("ürün ekranı doğrudan adresle açılınca bağlantı yok", async () => {
    kurAnaliz("/urunler/URUN-001?senaryo=1");
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Geri:/ })).not.toBeInTheDocument();
  });
});

describe("Analiz girdileri adreste", () => {
  it("Ya olursa: adresten açılınca kutular dolu ve sonuç istenir; Hesapla adrese yazar, Temizle adresi temizler", async () => {
    const istekler: URLSearchParams[] = [];
    sunucu.use(yaOlursaIsleyicisi(istekler));
    const yon = kurAnaliz("/ya-olursa?senaryo=1&kur=8&ambalaj=-2.5&hammadde=0&adet=0");
    expect(screen.getByLabelText("Döviz kuru değişimi (%)")).toHaveValue("8");
    expect(screen.getByLabelText("Ambalaj fiyatları değişimi (%)")).toHaveValue("-2,5");
    expect(await screen.findByText("Biber Turşusu")).toBeInTheDocument();
    const ilk = istekler[0];
    expect(["senaryo", "kur", "ambalaj", "hammadde", "adet"].map((k) => ilk.get(k))).toEqual(["1", "0.08", "-0.025", "0", "0"]);

    const hammadde = screen.getByLabelText("Hammadde fiyatları değişimi (%)");
    await userEvent.clear(hammadde);
    await userEvent.type(hammadde, "12,5");
    await userEvent.click(screen.getByRole("button", { name: "Hesapla" }));
    await waitFor(() => expect(istekler.at(-1)?.get("hammadde")).toBe("0.125"));
    const p = new URLSearchParams(yon.state.location.search);
    expect(["senaryo", "kur", "ambalaj", "hammadde", "adet"].map((k) => p.get(k))).toEqual(["1", "8", "-2.5", "12.5", "0"]);
    expect(hammadde).toHaveValue("12,5");

    await userEvent.click(screen.getByRole("button", { name: "Temizle" }));
    await waitFor(() => expect(yon.state.location.search).toBe("?senaryo=1"));
    expect(screen.getByLabelText("Döviz kuru değişimi (%)")).toHaveValue("");
    expect(screen.getByText(/Varsayımları yazıp Hesapla'ya basın/)).toBeInTheDocument();
  });

  it("Zam etkisi: adresten açılınca malzeme (adı sorgudan) ve oran dolu, sonuç istenir; Hesapla adrese yazar", async () => {
    const istekler: URLSearchParams[] = [];
    sunucu.use(
      http.get(`${T}/analiz/zam-etkisi`, ({ request }) => {
        const p = new URL(request.url).searchParams;
        istekler.push(p);
        return HttpResponse.json({
          malzeme: {
            kod: "M-001",
            ad: "Pet Şişe 500 ml",
            tip: "ambalaj",
            birim: "adet",
            fiyat: "5.9",
            para_birimi: "TL",
            yeni_fiyat: "6.8",
          },
          oran: p.get("oran"),
          marj_esigi: "0.10",
          ozet,
          kayitlar: [satir("URUN-001", "Biber Turşusu")],
        });
      }),
    );
    const yon = kurAnaliz("/zam-etkisi?senaryo=1&malzeme=M-001&zam=15");
    expect(screen.getByLabelText("Zam oranı (%)")).toHaveValue("15");
    expect(await screen.findByText("Biber Turşusu")).toBeInTheDocument();
    expect(istekler[0].get("malzeme")).toBe("M-001");
    expect(istekler[0].get("oran")).toBe("0.15");
    // Seçili malzeme kartı sorgudan gelir: adı kutuda ve "Seçili" satırında
    await waitFor(() => expect(screen.getByLabelText("Malzeme")).toHaveValue("Pet Şişe 500 ml"));
    expect(screen.getByText(/Seçili:/)).toHaveTextContent("Pet Şişe 500 ml (M-001)");

    const kutu = screen.getByLabelText("Zam oranı (%)");
    await userEvent.clear(kutu);
    await userEvent.type(kutu, "20");
    await userEvent.click(screen.getByRole("button", { name: "Hesapla" }));
    await waitFor(() => expect(istekler.at(-1)?.get("oran")).toBe("0.2"));
    const p = new URLSearchParams(yon.state.location.search);
    expect([p.get("senaryo"), p.get("malzeme"), p.get("zam")]).toEqual(["1", "M-001", "20"]);
  });

  it("Kur riski: adresten açılınca oran dolu ve o oranla istenir; Hesapla adrese yazar", async () => {
    const oranlar: (string | null)[] = [];
    sunucu.use(
      http.get(`${T}/analiz/kur-riski`, ({ request }) => {
        const p = new URL(request.url).searchParams;
        oranlar.push(p.get("oran"));
        return HttpResponse.json({
          oran: p.get("oran"),
          kurlar: { USD: "41.5" },
          ozet: { urun_sayisi: 0, doviz_payi_ort: null, yillik_maliyet: "0", yillik_etki: "0", adetsiz_urun: 0, hatali: 0 },
          para_birimleri: [],
          kayitlar: [],
        });
      }),
    );
    const yon = kurAnaliz("/kur-riski?senaryo=1&oran=15");
    expect(screen.getByLabelText("Kur artış oranı (%)")).toHaveValue("15");
    await waitFor(() => expect(oranlar[0]).toBe("0.15"));

    const kutu = screen.getByLabelText("Kur artış oranı (%)");
    await userEvent.clear(kutu);
    await userEvent.type(kutu, "7,5");
    await userEvent.click(screen.getByRole("button", { name: "Hesapla" }));
    await waitFor(() => expect(oranlar.at(-1)).toBe("0.075"));
    expect(new URLSearchParams(yon.state.location.search).get("oran")).toBe("7.5");
    expect(kutu).toHaveValue("7,5");
  });
});
