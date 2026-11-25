import type { BgAyristirma } from "@/api/tipler";
import { ParaHucresi } from "@/bilesenler/ParaHucresi";
import { cn } from "@/lib/utils";
import { D } from "@/yardimcilar/para";

/** Sapma / farkın kaynağı: yatay çubuklar (sıfırdan sağa artış, sola azalış), değer metni her zaman yanında.
 * Bütçe vs Gerçekleşen ürün detayı ve Geçmiş kayıtlar kıyası ortak kullanır. */
export function Ayristirma({ adimlar, toplam }: { adimlar: BgAyristirma[]; toplam: string | null }) {
  const enBuyuk = adimlar.reduce((m, x) => (D(x.fark).abs().greaterThan(m) ? D(x.fark).abs() : m), D(0));
  return (
    <div className="flex flex-col gap-1.5">
      <ul className="flex flex-col gap-1.5">
        {adimlar.map((x) => {
          const d = D(x.fark);
          const oran = enBuyuk.isZero() ? 0 : d.abs().div(enBuyuk).times(50).toNumber();
          return (
            <li key={x.kaynak} className="grid grid-cols-[minmax(10rem,16rem)_minmax(0,1fr)_7rem] items-center gap-3 text-sm">
              <span>{x.etiket}</span>
              <span className="relative h-4" aria-hidden>
                <span className="absolute inset-y-0 left-1/2 w-px bg-border" />
                {oran > 0 && (
                  <span
                    className={cn("absolute inset-y-0.5 rounded-sm", d.isNegative() ? "right-1/2 bg-chart-2" : "left-1/2 bg-chart-1")}
                    style={{ width: `${oran}%` }}
                  />
                )}
              </span>
              <ParaHucresi deger={x.fark} />
            </li>
          );
        })}
      </ul>
      <div className="grid grid-cols-[minmax(10rem,16rem)_minmax(0,1fr)_7rem] gap-3 border-t pt-1.5 text-sm font-semibold">
        <span>Toplam fark</span>
        <span />
        <ParaHucresi deger={toplam} />
      </div>
    </div>
  );
}
