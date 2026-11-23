import { useCallback } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { sayiApi } from "./sayi";

/**
 * Uygulama içi gezinti yardımcıları: ürün ekranına giderken nereden gelindiği router state ile taşınır
 * (`{ geldigi: { ad: "Ya olursa", yol: "/ya-olursa?kur=8&senaryo=1" } }`); ürün ekranı bunu "← Geri: Ya olursa" bağlantısına çevirir.
 * Doğrudan adresle açılan sayfada state yoktur, bağlantı görünmez.
 */
export interface GeldigiYer {
  /** Kaynak sayfanın ekrandaki adı ("Ya olursa", "Genel Bakış"). */
  ad: string;
  /** Kaynak sayfanın tam adresi (pathname + search): girdiler adreste olduğu için dönünce aynı sonuç gelir. */
  yol: string;
}

export interface GezintiDurumu {
  geldigi: GeldigiYer;
}

/** Ürün ekranı adresi; seçili senaryo varsa `?senaryo=` eklenir. */
export function urunYolu(kod: string, senaryoId: number | null | undefined): string {
  return `/urunler/${encodeURIComponent(kod)}${senaryoId === null || senaryoId === undefined ? "" : `?senaryo=${senaryoId}`}`;
}

/** Bulunulan sayfayı kaynak olarak işaretleyen router state'i. */
export function geldigiDurumu(ad: string, konum: { pathname: string; search: string }): GezintiDurumu {
  return { geldigi: { ad, yol: `${konum.pathname}${konum.search}` } };
}

/** `<Link state=...>` için: bulunulan sayfa kaynak olarak. */
export function useGeldigiDurumu(ad: string): GezintiDurumu {
  const konum = useLocation();
  return geldigiDurumu(ad, konum);
}

/** Ürün ekranına git, nereden gelindiğini taşı: `const urunaGit = useUrunaGit("Ya olursa"); urunaGit(kod, senaryoId)`. */
export function useUrunaGit(kaynakAd: string): (kod: string, senaryoId: number | null | undefined) => void {
  const gezin = useNavigate();
  const konum = useLocation();
  return useCallback(
    (kod: string, senaryoId: number | null | undefined) => gezin(urunYolu(kod, senaryoId), { state: geldigiDurumu(kaynakAd, konum) }),
    [gezin, konum, kaynakAd],
  );
}

/** Router state'inden kaynak sayfayı güvenle okur (biçim tutmazsa null; yalnız uygulama içi `/` ile başlayan yollar). */
export function geldigiOku(state: unknown): GeldigiYer | null {
  const g = (state as { geldigi?: unknown } | null)?.geldigi as Partial<GeldigiYer> | undefined;
  if (!g || typeof g.ad !== "string" || typeof g.yol !== "string" || !g.ad || !g.yol.startsWith("/") || g.yol.startsWith("//")) return null;
  return { ad: g.ad, yol: g.yol };
}

/**
 * Uygulama içinde geri gidilecek bir sayfa var mı: tarayıcı geçmişinde React Router'ın tuttuğu sıra (`idx`) 0'dan büyükse.
 * İlk açılan sayfada (ve senaryonun adrese `replace` ile yazılmasında) idx 0 kalır; giriş ekranı yerinde çizildiği için sayılmaz.
 * `location.key === "default"` ilk girdidir (bellek yönlendiricide de); o zaman geri yok.
 */
export function useGeriVar(): boolean {
  const konum = useLocation();
  if (konum.key === "default") return false;
  const idx = (window.history.state as { idx?: unknown } | null)?.idx;
  return typeof idx === "number" && idx > 0;
}

/**
 * Analiz girdileri adreste yüzde olarak durur (`?kur=8&ambalaj=-2,5` değil `-2.5`: nokta ondalık). Kutuya yazılan metin -> adres değeri;
 * boş -> "0", geçersiz -> null.
 */
export function yuzdeParami(metin: string): string | null {
  const t = metin.replace("%", "").trim();
  if (t === "") return "0";
  return sayiApi(t, true);
}

/** Adres değeri -> kutu metni ("12.5" -> "12,5"); yoksa boş. */
export function yuzdeKutusu(deger: string | null): string {
  return deger === null ? "" : deger.replace(".", ",");
}
