import { useCallback, useState, useSyncExternalStore, type Dispatch, type SetStateAction } from "react";

/**
 * Sayfadan çıkıp geri dönünce kaybolmaması gereken çalışma durumu (Dosya Yükle: bırakılan dosyalar, önizlemeler, sonuçlar).
 *
 * `useState` gibi kullanılır; fark: değer bileşenle birlikte silinmez, uygulama açık kaldığı sürece bellekte durur. Sayfadan
 * ayrıldıktan sonra biten işler (süren yükleme) de sonucunu buraya yazar; geri dönülünce güncel hâli görünür.
 * Yalnız BELLEKTE tutulur: tarayıcı deposuna (localStorage vb.) yazılmaz, sayfa yenilenince / sekme kapanınca silinir
 * (dosya içerikleri şirket verisidir; KVKK).
 */
const depo = new Map<string, unknown>();
const dinleyiciler = new Map<string, Set<() => void>>();

function duyur(anahtar: string): void {
  dinleyiciler.get(anahtar)?.forEach((f) => f());
}

export function useKaliciDurum<T>(anahtar: string, ilk: T): [T, Dispatch<SetStateAction<T>>] {
  // İlk değer depoya bir kez yazılır; böylece okunan değer her çizimde aynı nesnedir.
  useState(() => {
    if (!depo.has(anahtar)) depo.set(anahtar, ilk);
  });
  const abone = useCallback(
    (cb: () => void) => {
      const k = dinleyiciler.get(anahtar) ?? new Set<() => void>();
      dinleyiciler.set(anahtar, k);
      k.add(cb);
      return () => {
        k.delete(cb);
      };
    },
    [anahtar],
  );
  const oku = useCallback(() => {
    if (!depo.has(anahtar)) depo.set(anahtar, ilk); // temizlendikten sonra ilk okuma
    return depo.get(anahtar) as T;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `ilk` yalnız depo boşken kullanılır
  }, [anahtar]);
  const deger = useSyncExternalStore(abone, oku);
  const yaz = useCallback<Dispatch<SetStateAction<T>>>(
    (v) => {
      const onceki = oku();
      const yeni = typeof v === "function" ? (v as (o: T) => T)(onceki) : v;
      if (Object.is(onceki, yeni)) return;
      depo.set(anahtar, yeni);
      duyur(anahtar);
    },
    [anahtar, oku],
  );
  return [deger, yaz];
}

/** Bileşenle birlikte silinmeyen değiştirilebilir kutu (sayaç, başlatılan işler); `useRef` yerine. */
export function kaliciKutu<T>(anahtar: string, ilk: () => T): { current: T } {
  if (!depo.has(anahtar)) depo.set(anahtar, { current: ilk() });
  return depo.get(anahtar) as { current: T };
}

/** `onek` ile başlayan kayıtları siler ve dinleyenlere haber verir (testler arasında; `onek` verilmezse hepsini). */
export function kaliciDurumuTemizle(onek = ""): void {
  for (const k of [...depo.keys()]) {
    if (!k.startsWith(onek)) continue;
    depo.delete(k);
    duyur(k);
  }
}
