import type { components } from "@/api/sema";
import { D, paraBicimle } from "@/yardimcilar/para";

export type MutabakatT = components["schemas"]["Mutabakat"];

const SAYI = new Intl.NumberFormat("tr-TR");
const OKUNMAYAN_GOSTERILEN = 10;

/** Toplamı birimine göre yazar: TL "1.234,56 TL"; miktar en çok 3 ondalık; birim "satir" ise boş. */
function toplamMetni(m: MutabakatT, toplam: string | null | undefined): string {
  if (m.birim === "satir" || toplam == null) return "";
  if (m.birim === "TL") return paraBicimle(toplam, "TL");
  return paraBicimle(toplam, "", Math.min(3, D(toplam).decimalPlaces()));
}

const ekle = (metin: string) => (metin === "" ? "" : ` · ${metin}`);

/** Yükleme sonrası tek cümle (bildirim metni için): "Dosyada 8 satır: 1 yazıldı, 7 atlandı." */
export function mutabakatCumlesi(m: MutabakatT): string {
  const atlanan = m.atlanan.reduce((t, a) => t + a.satir, 0);
  return `Dosyada ${SAYI.format(m.dosyada.satir)} satır: ${SAYI.format(m.yazilacak.satir)} yazıldı, ${SAYI.format(atlanan)} atlandı.`;
}

/**
 * Risksiz yükleme, kural 4: "Dosyada N satır · X → yazılacak M kalem · Y" ve atlananların nedenleri. Açıklanamayan fark varsa kırmızı
 * uyarı (sunucu böyle bir dosyayı 422 `mutabakat_farki` ile reddeder).
 */
export function MutabakatSatiri({
  mutabakat: m,
  yuklendi = false,
  okunmayan = [],
}: {
  mutabakat: MutabakatT;
  yuklendi?: boolean;
  /** Başlığı dolu olup okunmayan sütunların adları: bilgi notu, onay istemez. */
  okunmayan?: string[];
}) {
  const y = m.yazilacak;
  const gosterilen = okunmayan.slice(0, OKUNMAYAN_GOSTERILEN);
  const yazilan = y.kalem != null ? `${SAYI.format(y.kalem)} kalem (${SAYI.format(y.satir)} satır)` : `${SAYI.format(y.satir)} satır`;
  const miktarNotu = m.birim === "miktar" ? " (miktar toplamı)" : "";
  return (
    <div className="flex flex-col gap-1 rounded-md border bg-muted/30 px-3 py-2 text-sm" role="group" aria-label="Mutabakat">
      <p className="tabular-nums">
        <span className="text-muted-foreground">Dosyada</span> {SAYI.format(m.dosyada.satir)} satır{ekle(toplamMetni(m, m.dosyada.toplam))}
        <span aria-hidden> → </span>
        <span className="text-muted-foreground">{yuklendi ? "yazıldı" : "yazılacak"}</span> {yazilan}
        {ekle(toplamMetni(m, y.toplam))}
        {miktarNotu}
      </p>
      {m.atlanan.length > 0 && (
        <p className="tabular-nums text-muted-foreground">
          Atlanan:{" "}
          {m.atlanan.map((a, i) => {
            const t = toplamMetni(m, a.toplam);
            return (
              <span key={a.neden}>
                {i > 0 && " · "}
                {SAYI.format(a.satir)} satır {a.etiket}
                {t !== "" && ` (${t})`}
              </span>
            );
          })}
        </p>
      )}
      {(m.veri_disi_satir ?? 0) > 0 && (
        <p className="tabular-nums text-muted-foreground" aria-label="Veri içermeyen satırlar">
          {SAYI.format(m.veri_disi_satir ?? 0)} satır veri içermediği için sayılmadı (başlık, birim ya da ürün başlığı satırı).
        </p>
      )}
      {okunmayan.length > 0 && (
        <p className="text-muted-foreground" aria-label="Okunmayan sütunlar">
          Okunmayan sütunlar: {gosterilen.join(", ")}
          {okunmayan.length > gosterilen.length && ` ve ${okunmayan.length - gosterilen.length} sütun daha`} (bu sütunlar kullanılmadı)
        </p>
      )}
      {!m.tutuyor && (
        <p role="alert" className="font-medium text-destructive">
          Açıklanamayan fark: {SAYI.format(m.fark.satir)} satır{ekle(toplamMetni(m, m.fark.toplam))}. Dosyadaki toplam ile yazılacak ve
          atlanan satırların toplamı tutmuyor; bu dosya yüklenemez. Lütfen bildirin.
        </p>
      )}
    </div>
  );
}
