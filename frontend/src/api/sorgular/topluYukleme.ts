import { useMutation } from "@tanstack/react-query";
import { api, cagir } from "../istemci";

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
