import { useMutation, useQuery } from "@tanstack/react-query";
import { api, cagir } from "../istemci";
import type { Sema } from "../tipler";

export type Surum = Sema["SurumCikis"];
export type GuncellemeDurumu = Sema["GuncellemeDurumu"];

/** Çalışan uygulamanın sürümü (her rol okuyabilir). */
export function useSurum() {
  return useQuery({
    queryKey: ["sistem", "surum"],
    queryFn: () => cagir(api.GET("/api/v1/sistem/surum")),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
}

/** GitHub'daki son sürümle karşılaştırma: yalnız istenince çalışır (sunucu internete çıkar). Yalnız Genel Direktör. */
export function useGuncellemeDurumu() {
  return useQuery({
    queryKey: ["sistem", "guncelleme"],
    queryFn: () => cagir(api.GET("/api/v1/sistem/guncelleme")),
    enabled: false,
    retry: false,
    gcTime: 0,
  });
}

/** Güncellemeyi sunucuda başlatır; yanıt hemen döner, uygulama birkaç dakika sonra yeni sürümle açılır. */
export function useGuncellemeBaslat() {
  return useMutation({ mutationFn: () => cagir(api.POST("/api/v1/sistem/guncelleme")) });
}

/**
 * Güncelleme sürerken çalışan sürümü sorar. Sunucu kapalıyken (yeniden başlarken) hata normaldir: null döner, hata fırlatmaz ve
 * istemcinin genel hata / oturum dinleyicilerini tetiklemez (bu yüzden düz `fetch`).
 */
export async function calisanSurumuSor(): Promise<string | null> {
  try {
    const r = await fetch("/api/v1/sistem/surum", { credentials: "same-origin", cache: "no-store" });
    if (!r.ok) return null;
    const g = (await r.json()) as Surum;
    return g.surum ?? null;
  } catch {
    return null;
  }
}
