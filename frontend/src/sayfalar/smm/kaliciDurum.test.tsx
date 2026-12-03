import { describe, expect, it } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { kaliciDurumuTemizle, kaliciKutu, useKaliciDurum } from "./kaliciDurum";

// Dosya Yükle: sayfadan çıkıp geri dönünce bırakılan dosyalar kaybolmamalı (03.12.2026'da görülen hata).
describe("useKaliciDurum", () => {
  it("bileşen sayfadan ayrılıp geri gelince değer yerinde durur", () => {
    const ilk = renderHook(() => useKaliciDurum<string[]>("t:liste", []));
    act(() => ilk.result.current[1](["a.xlsx", "b.xlsx"]));
    expect(ilk.result.current[0]).toEqual(["a.xlsx", "b.xlsx"]);
    ilk.unmount();
    const ikinci = renderHook(() => useKaliciDurum<string[]>("t:liste", []));
    expect(ikinci.result.current[0]).toEqual(["a.xlsx", "b.xlsx"]);
  });

  it("işlevle güncelleme önceki değerden hesaplanır ve çizimler arasında aynı nesne döner", () => {
    const h = renderHook(() => useKaliciDurum<Record<number, string>>("t:sozluk", {}));
    const bos = h.result.current[0];
    h.rerender();
    expect(h.result.current[0]).toBe(bos);
    act(() => h.result.current[1]((m) => ({ ...m, 1: "x" })));
    act(() => h.result.current[1]((m) => ({ ...m, 2: "y" })));
    expect(h.result.current[0]).toEqual({ 1: "x", 2: "y" });
  });

  it("sayfadan ayrılmış eski bileşenin süren işi sonucu yazınca yeni açılan sayfa bunu görür", () => {
    const eski = renderHook(() => useKaliciDurum("t:sonuc", "bekliyor"));
    const eskiYaz = eski.result.current[1];
    eski.unmount();
    const yeni = renderHook(() => useKaliciDurum("t:sonuc", "bekliyor"));
    expect(yeni.result.current[0]).toBe("bekliyor");
    act(() => eskiYaz("yüklendi"));
    expect(yeni.result.current[0]).toBe("yüklendi");
  });

  it("temizlenince ilk değere döner; kutu da sıfırlanır", () => {
    const h = renderHook(() => useKaliciDurum("t:sayi", 0));
    const kutu = kaliciKutu("t:kutu", () => 5);
    kutu.current = 9;
    act(() => h.result.current[1](7));
    expect(kaliciKutu("t:kutu", () => 5).current).toBe(9);
    act(() => kaliciDurumuTemizle("t:"));
    expect(h.result.current[0]).toBe(0);
    expect(kaliciKutu("t:kutu", () => 5).current).toBe(5);
  });
});

// 03.12.2026 inceleme: çıkışta liste temizlenmiyor, sonraki kullanıcı öncekinin bıraktığı dosyaları görüyordu.
describe("çıkışta kalıcı durum", () => {
  it("useCikis bitince bellekteki çalışma durumu silinir", async () => {
    const { http, HttpResponse } = await import("msw");
    const { sunucu } = await import("@/test/msw/sunucu");
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const { createElement } = await import("react");
    const { waitFor } = await import("@testing-library/react");
    const { useCikis } = await import("@/api/sorgular/kimlik");
    sunucu.listen({ onUnhandledRequest: "bypass" });
    sunucu.use(
      http.post("*/api/v1/kimlik/cikis", () => new HttpResponse(null, { status: 204 })),
      http.get("*/api/v1/kimlik/ben", () => new HttpResponse(null, { status: 401 })),
    );
    try {
      const durum = renderHook(() => useKaliciDurum<string[]>("t:cikis", []));
      act(() => durum.result.current[1](["maliyet dosyası"]));
      const qc = new QueryClient();
      const cikis = renderHook(() => useCikis(), {
        wrapper: ({ children }: { children: React.ReactNode }) => createElement(QueryClientProvider, { client: qc }, children),
      });
      act(() => cikis.result.current.mutate());
      await waitFor(() => expect(durum.result.current[0]).toEqual([]));
    } finally {
      sunucu.resetHandlers();
      sunucu.close();
    }
  });
});
