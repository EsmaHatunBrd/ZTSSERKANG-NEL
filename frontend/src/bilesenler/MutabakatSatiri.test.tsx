import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MutabakatSatiri, type MutabakatT } from "./MutabakatSatiri";

const mutabakat: MutabakatT = {
  birim: "satir",
  dosyada: { satir: 5, toplam: null, kalem: null },
  yazilacak: { satir: 3, toplam: null, kalem: 3 },
  atlanan: [{ neden: "kodu_bos", etiket: "kodu boş (toplam / ara satır olabilir)", satir: 2, toplam: null }],
  fark: { satir: 0, toplam: null, kalem: null },
  tutuyor: true,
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
