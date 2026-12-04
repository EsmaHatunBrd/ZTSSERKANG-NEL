import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { sunucu } from "@/test/msw/sunucu";
import { kurSayfa } from "@/test/kur-ayarlar";
import SmmVeri from "./SmmVeri";

// jsdom + msw çok parçalı gövdeyi okuyamıyor (Premature close): gönderilen form alanları formVerisi çağrısından yakalanır.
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
afterEach(() => sunucu.resetHandlers());
afterAll(() => sunucu.close());

const T = "*/api/v1";
const donem = {
  ...{ id: 7, yil: 2026, ay: 10, ad: "Ekim 2026", kaynak_dosya: null, finansman: "0", kalem_sayisi: 10, olusturan: "Esma" },
  ...{ recete_kaynagi: "ana", devir_donem_id: 6, kilitli: false, kilitleyen: null, excel_kontrol: null },
};
const durum = {
  donem,
  donem_basi: { kaynak: "devir", dolu: 1, tutar: "480", hazir: true },
  kaynaklar: [
    { kaynak: "alim", ad: "Alımlar", zorunlu: true, yuklendi: false, dolu: 0, son: null, elle: 0, elle_uyari: null },
    {
      kaynak: "satis",
      ad: "Satışlar (hammadde / yarı mamul)",
      zorunlu: false,
      yuklendi: false,
      dolu: 0,
      son: null,
      elle: 0,
      elle_uyari: null,
    },
  ],
  eksik: ["Alımlar"],
  ayarlar: { finansman: "0", gider_720: "0", gider_730: "0" },
  turler: [],
};
const ozet = { okunan: 4, yeni: 3, degisen: 0, ayni: 0, silinecek: 0, atlanan: 0, sorunlu: [], donem, mevcut: 0, dosyadaki: 3 };

function kur(bicim: "alim_detay" | "alim_ozet", govdeler: string[]) {
  sunucu.use(
    http.get(`${T}/smm/donemler`, () => HttpResponse.json({ kayitlar: [donem] })),
    http.get(`${T}/smm/donemler/:id/veri`, () => HttpResponse.json(durum)),
    http.get(`${T}/smm/donemler/:id/veri/:kaynak/son-yukleme`, () => HttpResponse.json({ son: null })),
    http.post(`${T}/smm/donemler/:id/veri/:kaynak/onizle`, () =>
      HttpResponse.json({
        ...ozet,
        kaynak: "alim",
        ad: "Alımlar",
        uyarilar: ["A1 dışındaki fatura tipleri (D1, MT1) iade / masraf faturası olabilir — doğrulanmalı."],
        bicim,
        bicim_ad: bicim === "alim_detay" ? "Canias Alımlar Detay" : "Canias Alımlar Özet",
        masraf_secimi_gerekli: true,
        masraf_dahil_secilebilir: true,
        masraf_tutari: bicim === "alim_detay" ? "12.75" : "41",
        masraf_dahil: true,
      }),
    ),
    http.post(`${T}/smm/donemler/:id/veri/:kaynak`, ({ params }) => {
      govdeler.push(params.kaynak as string);
      return HttpResponse.json(durum);
    }),
  );
}

describe("SMM Veri Girişi — Canias raporları", () => {
  it("Canias açıklaması öne çıkar; masraf varsayılan 'Evet', Uygula hemen etkin ve dahil gönderilir", async () => {
    const govdeler: string[] = [];
    kur("alim_detay", govdeler);
    kurSayfa(<SmmVeri />);
    expect(await screen.findByText(/'Alımlar Detay' ya da 'Alımlar Özet' raporunu olduğu gibi yükleyin/)).toBeInTheDocument();
    expect(screen.getByText(/'Satış Raporu'nu olduğu gibi yükleyin/)).toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText("Alımlar dosyası"), new File(["x"], "Alımlar Detay.xlsx"));
    await userEvent.click(screen.getByRole("button", { name: "Önizle — Alımlar" }));
    const bolge = await screen.findByRole("region", { name: "Önizleme" });
    expect(bolge).toHaveTextContent("Canias Alımlar Detay");
    expect(bolge).toHaveTextContent("iade / masraf faturası olabilir — doğrulanmalı");
    const uygula = within(bolge).getByRole("button", { name: "Uygula" });
    const evet = within(bolge).getByRole("radio", { name: /Evet/ });
    expect(evet).toBeChecked(); // varsayılan: masraflar dahil (en olası kural; doğrulanmalı)
    expect(evet.closest("label")).toHaveTextContent("12,75 TL");
    expect(uygula).toBeEnabled();
    await userEvent.click(uygula);
    await waitFor(() => expect(govdeler).toHaveLength(1));
    expect(govdeler[0]).toBe("alim");
    expect(formlar.at(-1)?.masraf_dahil).toBe("true");
  });

  it("Özet raporunda da masraf seçilebilir; 'Hayır' seçilince hariç gönderilir", async () => {
    const govdeler: string[] = [];
    kur("alim_ozet", govdeler);
    kurSayfa(<SmmVeri />);
    await userEvent.upload(await screen.findByLabelText("Alımlar dosyası"), new File(["x"], "Alımlar Özet.xlsx"));
    await userEvent.click(screen.getByRole("button", { name: "Önizle — Alımlar" }));
    const bolge = await screen.findByRole("region", { name: "Önizleme" });
    expect(within(bolge).getByRole("radio", { name: /Evet/ })).toBeEnabled();
    expect(bolge).toHaveTextContent("Varsayılan: Evet");
    await userEvent.click(within(bolge).getByRole("radio", { name: "Hayır" }));
    // önizleme seçime göre yeniden istenir (ekrandaki rakamlar yazılacak olandır); kutu bu sırada kaybolmaz
    await waitFor(() => expect(formlar.filter((f) => f.masraf_dahil === "false")).toHaveLength(1));
    await userEvent.click(within(bolge).getByRole("button", { name: "Uygula" }));
    await waitFor(() => expect(govdeler).toHaveLength(1));
    expect(formlar.at(-1)?.masraf_dahil).toBe("false");
  });
});
