import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MutabakatSatiri, mutabakatCumlesi, type MutabakatT } from "./MutabakatSatiri";

const mutabakat: MutabakatT = {
  birim: "satir",
  dosyada: { satir: 5, toplam: null, kalem: null },
  yazilacak: { satir: 3, toplam: null, kalem: 3 },
  atlanan: [{ neden: "kodu_bos", etiket: "kodu boş (toplam / ara satır olabilir)", satir: 2, toplam: null }],
  fark: { satir: 0, toplam: null, kalem: null },
  tutuyor: true,
  veri_disi_satir: 0,
};

describe("MutabakatSatiri", () => {
  it("okunmayan sütunları bilgi notu olarak gösterir; onay ya da uyarı çıkarmaz", () => {
    render(<MutabakatSatiri mutabakat={mutabakat} okunmayan={["Not", "Ambar Çıkan"]} />);
    expect(screen.getByLabelText("Okunmayan sütunlar")).toHaveTextContent(
      "Okunmayan sütunlar: Not, Ambar Çıkan (bu sütunlar kullanılmadı)",
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("on sütundan fazlasını sayıyla özetler; okunmayan sütun yoksa not çıkmaz", () => {
    const adlar = Array.from({ length: 13 }, (_, i) => `S${i + 1}`);
    const { rerender } = render(<MutabakatSatiri mutabakat={mutabakat} okunmayan={adlar} />);
    expect(screen.getByLabelText("Okunmayan sütunlar")).toHaveTextContent("S10 ve 3 sütun daha");
    expect(screen.getByLabelText("Okunmayan sütunlar")).not.toHaveTextContent("S11");
    rerender(<MutabakatSatiri mutabakat={mutabakat} />);
    expect(screen.queryByLabelText("Okunmayan sütunlar")).not.toBeInTheDocument();
  });
});

describe("MutabakatSatiri — veri içermeyen satırlar (Plan 2g)", () => {
  const taban: MutabakatT = {
    birim: "satir",
    dosyada: { satir: 4, toplam: null },
    yazilacak: { satir: 3, kalem: 3, toplam: null },
    atlanan: [{ neden: "kodu_bos", etiket: "kodu boş", satir: 1, toplam: null }],
    fark: { satir: 0, toplam: null },
    tutuyor: true,
    veri_disi_satir: 0,
  };

  it("sayı sıfırdan büyükse bilgi satırı çıkar, sıfırsa çıkmaz", () => {
    const { rerender } = render(<MutabakatSatiri mutabakat={{ ...taban, veri_disi_satir: 2 }} />);
    expect(screen.getByLabelText("Veri içermeyen satırlar")).toHaveTextContent("2 satır veri içermediği için sayılmadı");
    rerender(<MutabakatSatiri mutabakat={{ ...taban, veri_disi_satir: 0 }} />);
    expect(screen.queryByLabelText("Veri içermeyen satırlar")).toBeNull();
  });

  it("yükleme sonrası tek cümle: dosyada, yazılan, atlanan", () => {
    expect(mutabakatCumlesi(taban)).toBe("Dosyada 4 satır: 3 yazıldı, 1 atlandı.");
  });
});
