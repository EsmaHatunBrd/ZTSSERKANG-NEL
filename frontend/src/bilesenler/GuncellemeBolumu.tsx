import { useEffect, useState } from "react";
import { CircleCheck, RefreshCw } from "lucide-react";
import { hataMetniVarsa } from "@/api/istemci";
import { calisanSurumuSor, useGuncellemeBaslat, useGuncellemeDurumu, useSurum } from "@/api/sorgular/sistem";
import { Button } from "@/bilesenler/ui/button";

const SORMA_ARALIGI_MS = 5000;
const EN_UZUN_BEKLEME_MS = 20 * 60 * 1000;

type Asama = "bos" | "onay" | "suruyor" | "bitti" | "gecikti";

/**
 * Hesabım penceresinde, yalnız Genel Direktör'e: kurulu sürüm, "Güncellemeleri denetle" ve "Şimdi güncelle".
 * Güncelleme sunucuda ayrı bir pencerede çalışır (yedek, kod, derleme, yeniden başlatma); uygulama birkaç dakika kapanır.
 * Bu bileşen çalışan sürüm değişene kadar bekler, sonra sayfayı yeniler.
 */
export function GuncellemeBolumu({
  yenile = () => window.location.reload(),
  aralikMs = SORMA_ARALIGI_MS,
}: {
  yenile?: () => void;
  /** Yeni sürümün açılıp açılmadığını sorma aralığı (testlerde kısaltılır). */
  aralikMs?: number;
}) {
  const surum = useSurum();
  const durum = useGuncellemeDurumu();
  const baslat = useGuncellemeBaslat();
  const [asama, setAsama] = useState<Asama>("bos");
  const [eskiSurum, setEskiSurum] = useState<string | null>(null);

  useEffect(() => {
    if (asama !== "suruyor") return;
    const basladi = Date.now();
    const zamanlayici = window.setInterval(async () => {
      const simdiki = await calisanSurumuSor();
      if (simdiki !== null && simdiki !== eskiSurum) {
        window.clearInterval(zamanlayici);
        setAsama("bitti");
        window.setTimeout(yenile, Math.min(2500, aralikMs));
      } else if (Date.now() - basladi > EN_UZUN_BEKLEME_MS) {
        window.clearInterval(zamanlayici);
        setAsama("gecikti");
      }
    }, aralikMs);
    return () => window.clearInterval(zamanlayici);
  }, [asama, eskiSurum, yenile, aralikMs]);

  const d = durum.data;
  const hata = hataMetniVarsa(durum.error) ?? hataMetniVarsa(baslat.error);

  function guncelle() {
    baslat.mutate(undefined, {
      onSuccess: (s) => {
        setEskiSurum(s.kurulu ?? null);
        setAsama("suruyor");
      },
      onError: () => setAsama("bos"),
    });
  }

  return (
    <section aria-label="Uygulama sürümü" className="flex flex-col gap-2 border-t pt-3">
      <h3 className="text-sm font-medium">Uygulama sürümü</h3>
      <p className="text-sm text-muted-foreground">
        Kurulu sürüm: <span className="font-mono text-foreground">{surum.data?.surum ?? "bilinmiyor"}</span>
        {surum.data?.tarih ? ` (${surum.data.tarih})` : ""}
      </p>

      {asama === "suruyor" && (
        <p role="status" className="flex items-start gap-2 rounded-md bg-muted px-3 py-2 text-sm">
          <RefreshCw className="mt-0.5 size-4 shrink-0 animate-spin" aria-hidden />
          <span>
            Güncelleniyor… Uygulama birkaç dakika kapalı kalacak. Bu sayfayı kapatmayın; yeni sürüm açılınca sayfa kendiliğinden
            yenilenecek.
          </span>
        </p>
      )}
      {asama === "bitti" && (
        <p role="status" className="flex items-center gap-2 text-sm">
          <CircleCheck className="size-4 text-green-700 dark:text-green-400" aria-hidden />
          Güncellendi. Sayfa yenileniyor…
        </p>
      )}
      {asama === "gecikti" && (
        <p role="alert" className="text-sm text-destructive">
          Güncelleme 20 dakikada tamamlanmadı. Sunucudaki "Fiyat Calismasi - guncelleme" penceresine ya da veri\gunluk klasöründeki son
          güncelleme günlüğüne bakın.
        </p>
      )}

      {(asama === "bos" || asama === "onay") && (
        <>
          {hata && (
            <p role="alert" className="text-sm text-destructive">
              {hata}
            </p>
          )}
          {d?.engel && (
            <p role="alert" className="text-sm text-destructive">
              {d.engel}
            </p>
          )}
          {d?.guncel === true && (
            <p role="status" className="flex items-center gap-2 text-sm">
              <CircleCheck className="size-4 text-green-700 dark:text-green-400" aria-hidden />
              Uygulama güncel; yeni sürüm yok.
            </p>
          )}
          {d?.guncel === false && (
            <div className="flex flex-col gap-1 rounded-md border px-3 py-2 text-sm">
              <p>
                Yeni sürüm var: <span className="font-mono">{d.son}</span> ({d.yenilik_sayisi} değişiklik)
              </p>
              <ul className="max-h-32 list-disc overflow-auto pl-5 text-muted-foreground" aria-label="Yenilikler">
                {d.yenilikler.map((y, i) => (
                  <li key={i}>
                    {y.tarih} · {y.baslik}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {asama === "onay" ? (
            <div role="group" aria-label="Güncelleme onayı" className="flex flex-col gap-2 rounded-md border border-amber-400/60 px-3 py-2">
              <p className="text-sm">
                Uygulama herkes için birkaç dakika kapanacak; o sırada kaydedilmemiş işler kaybolur. Önce veritabanı yedeklenir.
                Güncellensin mi?
              </p>
              <div className="flex gap-2">
                <Button type="button" size="sm" onClick={guncelle} disabled={baslat.isPending}>
                  {baslat.isPending ? "Başlatılıyor…" : "Evet, güncelle"}
                </Button>
                <Button type="button" size="sm" variant="outline" onClick={() => setAsama("bos")} disabled={baslat.isPending}>
                  Vazgeç
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              <Button type="button" size="sm" variant="outline" onClick={() => durum.refetch()} disabled={durum.isFetching}>
                <RefreshCw className={durum.isFetching ? "animate-spin" : undefined} aria-hidden />
                {durum.isFetching ? "Denetleniyor…" : "Güncellemeleri denetle"}
              </Button>
              {d?.guncel === false && !d.engel && (
                <Button type="button" size="sm" onClick={() => setAsama("onay")}>
                  Şimdi güncelle
                </Button>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}
