import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";

// findBy*/waitFor varsayılanı 1 sn; tam süit yükünde (20 dosya, lazy import + MSW) ilk render bunu aşabiliyor.
configure({ asyncUtilTimeout: 5000 });
import { afterEach, beforeEach } from "vitest";
import { kaliciDurumuTemizle } from "@/sayfalar/smm/kaliciDurum";

// Dosya Yükle sayfasının bellekteki çalışma durumu testler arasında sızmasın.
afterEach(() => kaliciDurumuTemizle());

const KULLANICI_ANAHTARI = "fiyat-calismasi.kullanici";

// Yazma istekleri kullanıcı adı ister (api/istemci): testlerde varsayılan olarak bir ad kayıtlıdır.
// Birçok test `localStorage.clear()` çağırır; temizlik kullanıcı adını silmesin diye clear() adı yeniden yazar.
// Adsız durumu denemek için `localStorage.removeItem(...)` kullanılır.
const gercekClear = Storage.prototype.clear;
Storage.prototype.clear = function clear(this: Storage) {
  gercekClear.call(this);
  if (this === globalThis.localStorage) this.setItem(KULLANICI_ANAHTARI, "Test Kullanıcı");
};

beforeEach(() => {
  try {
    localStorage.setItem(KULLANICI_ANAHTARI, "Test Kullanıcı");
  } catch {
    /* localStorage yok */
  }
});

// Düzenleme kilidi (bilesenler/DuzenlemeKilidi) uygulamada varsayılan KİLİTLİ başlar. Mevcut testler alanların düzenlenebilir
// olduğunu varsayar: testlerde kilit varsayılan AÇIK (çok uzak bitiş zamanı). Kilit davranışını sınayan testler
// `sessionStorage.removeItem("fiyat-calismasi.duzenleme-acik-bitis")` ile kilitli duruma döner.
const DUZENLEME_ANAHTARI = "fiyat-calismasi.duzenleme-acik-bitis";
beforeEach(() => {
  try {
    sessionStorage.setItem(DUZENLEME_ANAHTARI, String(Date.UTC(2999, 0, 1)));
  } catch {
    /* sessionStorage yok */
  }
});

// jsdom'da ResizeObserver yok; grafik (recharts ResponsiveContainer) içeren sayfalar onsuz çizilemez. Testlerin kendi sahtesi
// varsa o kullanılır; yoksa sabit boyut bildiren bu varsayılan.
if (!("ResizeObserver" in globalThis)) {
  globalThis.ResizeObserver = class {
    cb: ResizeObserverCallback;
    constructor(cb: ResizeObserverCallback) {
      this.cb = cb;
    }
    observe(hedef: Element) {
      this.cb(
        [{ target: hedef, contentRect: { width: 600, height: 300 } } as unknown as ResizeObserverEntry],
        this as unknown as ResizeObserver,
      );
    }
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}

// globals: false oldugu icin otomatik temizlik yok.
// Testler arası tarayıcı belleği sızmasın (favoriler, son açılanlar, menü tercihi); clear() kullanıcı adını yeniden yazar.
afterEach(() => {
  cleanup();
  try {
    sessionStorage.removeItem(DUZENLEME_ANAHTARI);
    localStorage.clear();
  } catch {
    /* localStorage yok */
  }
});
