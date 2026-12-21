import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { sunucu } from "@/test/msw/sunucu";
import { GuncellemeBolumu } from "./GuncellemeBolumu";

beforeAll(() => sunucu.listen({ onUnhandledFrame: "error" }));
afterEach(() => sunucu.resetHandlers());
afterAll(() => sunucu.close());

const T = "*/api/v1";
const yeniVar = {
  kurulu: "aaa1111",
  kurulu_tarih: "15.12.2026",
  son: "bbb2222",
  guncel: false,
  yenilik_sayisi: 1,
  yenilikler: [{ tarih: "21.12.2026", baslik: "Tek tıkla güncelleme" }],
  engel: null,
};

function kur(yenile = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <GuncellemeBolumu yenile={yenile} aralikMs={20} />
    </QueryClientProvider>,
  );
  return yenile;
}

describe("GuncellemeBolumu", () => {
  it("kurulu sürümü gösterir; denetleyince güncelse yalnız bilgi verir", async () => {
    sunucu.use(
      http.get(`${T}/sistem/surum`, () => HttpResponse.json({ surum: "aaa1111", tarih: "15.12.2026" })),
      http.get(`${T}/sistem/guncelleme`, () =>
        HttpResponse.json({ ...yeniVar, son: "aaa1111", guncel: true, yenilikler: [], yenilik_sayisi: 0 }),
      ),
    );
    kur();
    expect(await screen.findByText("aaa1111")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Şimdi güncelle" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Güncellemeleri denetle" }));
    expect(await screen.findByText("Uygulama güncel; yeni sürüm yok.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Şimdi güncelle" })).not.toBeInTheDocument();
  });

  it("engel varsa nedeni gösterir ve güncelleme düğmesi çıkmaz", async () => {
    sunucu.use(
      http.get(`${T}/sistem/surum`, () => HttpResponse.json({ surum: "aaa1111", tarih: "15.12.2026" })),
      http.get(`${T}/sistem/guncelleme`, () =>
        HttpResponse.json({ ...yeniVar, guncel: null, yenilikler: [], engel: "GitHub'a ulaşılamadı." }),
      ),
    );
    kur();
    await userEvent.click(await screen.findByRole("button", { name: "Güncellemeleri denetle" }));
    expect(await screen.findByText("GitHub'a ulaşılamadı.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Şimdi güncelle" })).not.toBeInTheDocument();
  });

  it("yeni sürüm varsa onay ister; onaydan sonra başlatır, sürüm değişince sayfayı yeniler", async () => {
    let calisan = "aaa1111";
    let baslatma = 0;
    sunucu.use(
      http.get(`${T}/sistem/surum`, () => HttpResponse.json({ surum: calisan, tarih: "15.12.2026" })),
      http.get(`${T}/sistem/guncelleme`, () => HttpResponse.json(yeniVar)),
      http.post(`${T}/sistem/guncelleme`, () => {
        baslatma += 1;
        return HttpResponse.json({ baslatildi: true, kurulu: "aaa1111", son: "bbb2222", gunluk: "veri\\gunluk\\x.txt" }, { status: 202 });
      }),
    );
    const yenile = kur();
    await userEvent.click(await screen.findByRole("button", { name: "Güncellemeleri denetle" }));
    expect(await screen.findByText(/Tek tıkla güncelleme/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Şimdi güncelle" }));
    expect(baslatma).toBe(0); // onay verilmeden hiçbir şey başlamaz
    expect(screen.getByRole("group", { name: "Güncelleme onayı" })).toHaveTextContent("birkaç dakika kapanacak");
    await userEvent.click(screen.getByRole("button", { name: "Evet, güncelle" }));
    expect(await screen.findByText(/Güncelleniyor…/)).toBeInTheDocument();
    expect(baslatma).toBe(1);
    expect(yenile).not.toHaveBeenCalled(); // eski sürüm hâlâ çalışıyor: beklenir
    calisan = "bbb2222";
    expect(await screen.findByText("Güncellendi. Sayfa yenileniyor…")).toBeInTheDocument();
    await waitFor(() => expect(yenile).toHaveBeenCalledTimes(1));
  });

  it("sunucu başlatmayı reddederse mesajı gösterir, bekleme ekranına geçmez", async () => {
    sunucu.use(
      http.get(`${T}/sistem/surum`, () => HttpResponse.json({ surum: "aaa1111", tarih: null })),
      http.get(`${T}/sistem/guncelleme`, () => HttpResponse.json(yeniVar)),
      http.post(`${T}/sistem/guncelleme`, () =>
        HttpResponse.json({ hata: "catisma", mesaj: "Güncelleme zaten sürüyor.", alanlar: {}, kod: "guncelleme_suruyor" }, { status: 409 }),
      ),
    );
    kur();
    await userEvent.click(await screen.findByRole("button", { name: "Güncellemeleri denetle" }));
    await userEvent.click(await screen.findByRole("button", { name: "Şimdi güncelle" }));
    await userEvent.click(screen.getByRole("button", { name: "Evet, güncelle" }));
    expect(await screen.findByText("Güncelleme zaten sürüyor.")).toBeInTheDocument();
    expect(screen.queryByText(/Güncelleniyor…/)).not.toBeInTheDocument();
  });
});
