import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, cagir } from "../istemci";
import type { components } from "../sema";
import { formVerisi } from "./aktar";

type Sema = components["schemas"];
export type OkuyucuTanimi = Sema["OkuyucuTanimi"];
export type EslemeOnerisi = Sema["EslemeOnerisi"];
export type OneriSutunu = Sema["OneriSutunu"];
export type OneriAlani = Sema["OneriAlani"];
export type EslemeGiris = Sema["EslemeGiris"];
export type KayitliEsleme = Sema["EslemeCikis"];

const OKUYUCULAR_ANAHTARI = ["toplu-yukleme", "okuyucular"] as const;
const ESLEMELER_ANAHTARI = ["toplu-yukleme", "eslemeler"] as const;

/** Bir seferde tanınabilecek en çok dosya (backend `toplu_yukleme.EN_COK_DOSYA`). */
export const EN_COK_DOSYA = 30;

/** Birlikte bırakılan dosyaları tanır (yazmaz): her dosya için ne olduğu, hangi ekrana gideceği ve buradan yüklenip yüklenemeyeceği. */
export function useTopluTani() {
  return useMutation({
    mutationFn: (dosyalar: File[]) =>
      cagir(
        api.POST("/api/v1/toplu-yukleme/tani", {
          body: {} as never,
          bodySerializer: () => {
            const f = new FormData();
            for (const d of dosyalar) f.append("dosyalar", d);
            return f;
          },
        }),
      ),
  });
}

/** Sütun eşlemesi yapılabilecek dosya türleri ve bekledikleri alanlar; `etkin` olunca (eşleme penceresi açılınca) okunur. */
export function useOkuyucular(etkin = true) {
  return useQuery({
    queryKey: OKUYUCULAR_ANAHTARI,
    enabled: etkin,
    staleTime: Infinity,
    queryFn: () => cagir(api.GET("/api/v1/toplu-yukleme/okuyucular")),
  });
}

export interface EslemeOnerDegiskenleri {
  dosya: File;
  okuyucu: string;
  /** 1 tabanlı; verilmezse sunucu başlık satırını tahmin eder. */
  baslik_satiri?: number;
}

/**
 * Dosyanın sütunları (başlık, birkaç örnek değer) ve her alan için önerilen sütun; hiçbir şey yazmaz.
 * KVKK: yanıttaki `ornekler` yalnız ekranda gösterilir; önbelleğe, tarayıcı belleğine ya da günlüğe yazılmaz (mutation: sorgu önbelleği yok).
 */
export function useEslemeOner() {
  return useMutation({
    gcTime: 0,
    mutationFn: ({ dosya, okuyucu, baslik_satiri }: EslemeOnerDegiskenleri) =>
      cagir(
        api.POST("/api/v1/toplu-yukleme/esleme/oner", {
          body: {} as never,
          bodySerializer: () => formVerisi({ dosya, okuyucu, baslik_satiri }),
        }),
      ),
  });
}

/** Kayıtlı sütun eşlemeleri (yalnız başlık adları saklanır). */
export function useEslemeler() {
  return useQuery({
    queryKey: ESLEMELER_ANAHTARI,
    queryFn: () => cagir(api.GET("/api/v1/toplu-yukleme/eslemeler")),
  });
}

/** Eşlemeyi kaydeder (aynı okuyucu + başlıklar için varsa günceller); kayıtlı eşlemeler listesi yenilenir. */
export function useEslemeKaydet() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (govde: EslemeGiris) => cagir(api.POST("/api/v1/toplu-yukleme/eslemeler", { body: govde })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ESLEMELER_ANAHTARI }),
  });
}

export function useEslemeSil() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (kimlik: number) => {
      await cagir(api.DELETE("/api/v1/toplu-yukleme/eslemeler/{kimlik}", { params: { path: { kimlik } } }));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ESLEMELER_ANAHTARI }),
  });
}
