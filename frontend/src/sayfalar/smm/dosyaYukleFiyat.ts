import { useCallback } from "react";
import { ApiHatasi } from "@/api/istemci";
import { useImportFiyatOnizle, useImportFiyatUygula } from "@/api/sorgular/aktar";
import { useAktarimOnizle, useAktarimUygula } from "@/api/sorgular/aktarim";
import { useListeOnizle, useListeYukle } from "@/api/sorgular/liste";
import { useSatisOnizle, useSatisYukle } from "@/api/sorgular/satis";
import type { TanimaSonucu } from "@/api/tipler";
import type { SorunluSatirT, YuklemeOzetiT } from "@/bilesenler/YuklemeOzetiKutusu";
import type { YazmaAlani } from "@/yardimcilar/rolYetkisi";

/**
 * Dosya Yükle sayfasının Fiyat Çalışması tarafı: her tür, kendi ekranının MEVCUT önizleme / yükleme kancasını kullanır
 * (Veri Aktar sekmeleri, Malzeme Fiyatları › Fiyat listesi yükle, Satış Geçmişi, Liste Çalışması). Burada yalnız yanıtlar
 * ortak bir biçime indirgenir; yeni uç ya da alan yoktur.
 */
export type FiyatTipi =
  "satin_alma" | "fiyat_listesi" | "uretim_adetleri" | "gider_dagitim" | "stokta_kalan" | "satis_gecmisi" | "liste_fiyatlari";

const TIPLER: readonly string[] = [
  "satin_alma",
  "fiyat_listesi",
  "uretim_adetleri",
  "gider_dagitim",
  "stokta_kalan",
  "satis_gecmisi",
  "liste_fiyatlari",
];

/** Tanıma sonucu bir Fiyat Çalışması yüklemesiyse türü; SMM yüklemesi ya da buradan yüklenmeyen dosyaysa null. */
export function fiyatTipi(t: TanimaSonucu): FiyatTipi | null {
  const tip = t.yukleme?.tip;
  return tip && TIPLER.includes(tip) ? (tip as FiyatTipi) : null;
}

/** Türün yazma alanı (rol yetkisi): malzeme fiyatı yazan iki tür satın alma rolüne de açıktır (mevcut ekranlarla aynı). */
export const FIYAT_YAZMA_ALANI: Record<FiyatTipi, YazmaAlani> = {
  satin_alma: "malzeme",
  fiyat_listesi: "malzeme",
  uretim_adetleri: "genel",
  gider_dagitim: "genel",
  stokta_kalan: "genel",
  satis_gecmisi: "genel",
  liste_fiyatlari: "genel",
};

export const TARIH_BICIMI = /^\d{4}-\d{2}-\d{2}$/;

export interface FiyatOnizlemeSonucu {
  ozet: YuklemeOzetiT;
  /** Sunucunun dosyanın TAMAMINI reddedeceği hatalı satır sayısı (0 değilse dosya yüklenmeye hazır sayılmaz). */
  engelleyen: number;
  /** Yüklenirse yazılacak kayıt sayısı (0 ise yüklenecek bir şey yok). */
  yazilacak: number;
  /** "Önizleme ayrıntısı" başlığındaki tek satırlık özet. */
  ayrinti: string;
  /** Satırda her zaman görünen ek bilgiler (korunan elle fiyatlar, yazılmayacak kodlar…). */
  notlar: string[];
}

export interface FiyatYuklemeSonucu {
  metin: string;
  uyarilar: string[];
}

export interface FiyatGirdisi {
  dosya: File;
  /** Seçili çalışma; çalışma gerektirmeyen türlerde (satış geçmişi) kullanılmaz. */
  senaryo: number | null;
  /** Geçerlilik tarihi (YYYY-MM-DD); yalnız satın alma ve fiyat listesinde gönderilir. */
  tarih: string;
}

export interface FiyatYuklemeGirdisi extends FiyatGirdisi {
  neden: string;
  /** Satır kaybı onayı (409 sonrası true). */
  onay: boolean;
  /** Okunamayan satırlar olmadan yükleme onayı (yalnız üretim adetlerinde gönderilir; bkz. SORUNLU_ONAYLI). */
  sorunluOnay?: boolean;
}

/** Okunamayan satırı atlayıp kalanı yazan türler: sunucu açık onay (sorunlu_onay) olmadan 409 döner. */
export const SORUNLU_ONAYLI: readonly FiyatTipi[] = ["uretim_adetleri"];

export interface SatirHatasi {
  satir_no: number;
  mesaj: string;
}

/** 422 gövdesindeki `alanlar.hatalar` ([{satir_no, mesaj}]): tek hatalı satır tüm dosyayı reddeder. Yoksa boş. */
export function satirHatalari(e: unknown): SatirHatasi[] {
  if (!(e instanceof ApiHatasi) || !Array.isArray(e.alanlar.hatalar)) return [];
  return (e.alanlar.hatalar as SatirHatasi[]).filter((h) => typeof h?.satir_no === "number");
}

/** Standart özet; türe özel hata listesi özetin sorunlu satırlarında yoksa oraya, türe özel uyarılar da uyarılara eklenir. */
function ozetle(ozet: YuklemeOzetiT, ek: { hatalar?: SorunluSatirT[]; uyarilar?: string[] } = {}): YuklemeOzetiT {
  return {
    ...ozet,
    sorunlu: ozet.sorunlu.length > 0 ? ozet.sorunlu : (ek.hatalar ?? []),
    uyarilar: [...new Set([...ozet.uyarilar, ...(ek.uyarilar ?? [])])],
  };
}

const satirdan = (hatalar: SatirHatasi[]): SorunluSatirT[] => hatalar.map((h) => ({ satir: h.satir_no, neden: h.mesaj }));

function calisma(senaryo: number | null): number {
  if (senaryo === null) throw new Error("Çalışma seçilmedi.");
  return senaryo;
}

/** Türe göre önizleme ve yükleme: ilgili ekranın kancaları, o ekranın gönderdiği alanlarla çağrılır. */
export function useFiyatYukleme(senaryoId: number | null) {
  const satinAlmaOnizle = useAktarimOnizle("satin-alma").mutateAsync;
  const satinAlmaUygula = useAktarimUygula("satin-alma").mutateAsync;
  const uretimOnizle = useAktarimOnizle("uretim-adetleri").mutateAsync;
  const uretimUygula = useAktarimUygula("uretim-adetleri").mutateAsync;
  const giderOnizle = useAktarimOnizle("gider-dagitim").mutateAsync;
  const giderUygula = useAktarimUygula("gider-dagitim").mutateAsync;
  const stokOnizle = useAktarimOnizle("stok-devri").mutateAsync;
  const stokUygula = useAktarimUygula("stok-devri").mutateAsync;
  const fiyatOnizle = useImportFiyatOnizle().mutateAsync;
  const fiyatUygula = useImportFiyatUygula().mutateAsync;
  const satisOnizle = useSatisOnizle().mutateAsync;
  const satisYukle = useSatisYukle().mutateAsync;
  const listeOnizle = useListeOnizle().mutateAsync;
  const listeYukle = useListeYukle(senaryoId).mutateAsync;

  const onizle = useCallback(
    async (tip: FiyatTipi, { dosya, senaryo, tarih }: FiyatGirdisi): Promise<FiyatOnizlemeSonucu> => {
      switch (tip) {
        case "satin_alma": {
          const o = await satinAlmaOnizle({ dosya, senaryo: calisma(senaryo), gecerlilik_basi: tarih });
          const notlar: string[] = [];
          if (o.kart_farki.length > 0)
            notlar.push(
              `${o.kart_farki.length} malzeme kartında fark var; kartlar buradan güncellenmez (Veri Aktar › Satın alma fiyat listesi › "Kartları güncelle").`,
            );
          if (o.revize_sayisi > 0) notlar.push(`${o.revize_sayisi} kalemde revize fiyat (S.ALMA BF I) geçerli olacak.`);
          return {
            ozet: ozetle(o.ozet, { hatalar: o.hatali.map((kod) => ({ kod, neden: "Fiyat sayı değil veya negatif" })) }),
            engelleyen: o.hatali.length,
            yazilacak: o.yeni_malzeme.length + o.fiyat_yeni.length + o.fiyat_degisen.length,
            ayrinti: `${o.yeni_malzeme.length} yeni malzeme, ${o.fiyat_yeni.length} yeni fiyat, ${o.fiyat_degisen.length} değişen fiyat, ${o.ayni} aynı`,
            notlar,
          };
        }
        case "fiyat_listesi": {
          const o = await fiyatOnizle({ dosya, senaryo: calisma(senaryo), gecerlilik_basi: tarih, elle_ustune_yaz: false });
          const notlar: string[] = [];
          if (o.yeni.length > 0)
            notlar.push(`Sistemde fiyatı olmayan ${o.yeni.length} kod yazılmaz (Veri Aktar › Satın alma fiyat listesi).`);
          if ((o.elle?.length ?? 0) > 0)
            notlar.push(
              `Elle girilmiş ${o.elle?.length} fiyat korunur; üzerine yazmak için Malzeme Fiyatları › "Fiyat listesi yükle" ekranını kullanın.`,
            );
          return {
            ozet: ozetle(o.ozet, { hatalar: o.hatali.map((neden) => ({ neden })) }),
            engelleyen: 0,
            yazilacak: o.degisen.length,
            ayrinti: `${o.degisen.length} değişen fiyat yazılacak, ${o.ayni} aynı`,
            notlar,
          };
        }
        case "uretim_adetleri": {
          const o = await uretimOnizle({ dosya, senaryo: calisma(senaryo) });
          return {
            ozet: ozetle(o.ozet, { uyarilar: o.uyarilar }),
            engelleyen: 0,
            yazilacak: o.yeni.length + o.degisen.length,
            ayrinti: `${o.yeni.length} yeni ürün, ${o.degisen.length} değişen alan, ${o.ayni} aynı`,
            notlar: [],
          };
        }
        case "gider_dagitim": {
          const o = await giderOnizle({ dosya, senaryo: calisma(senaryo) });
          const havuz = o.havuz.filter((h) => h.degisti).length;
          const ambalaj = o.ambalaj.degisen.length;
          return {
            ozet: o.ozet,
            engelleyen: 0,
            yazilacak: havuz + ambalaj,
            ayrinti: `${havuz} gider havuzu değişecek (${o.havuz.length} havuz okundu), ambalaj sınıfı ${o.ambalaj.eski_adet} → ${o.ambalaj.yeni_adet}`,
            notlar: havuz + ambalaj > 0 ? ["Gider oranları değişeceği için ürün maliyetleri yeniden hesaplanır."] : [],
          };
        }
        case "stokta_kalan": {
          const o = await stokOnizle({ dosya, senaryo: calisma(senaryo) });
          return {
            ozet: ozetle(o.ozet, { hatalar: satirdan(o.hatalar) }),
            engelleyen: o.hatalar.length,
            yazilacak: o.yeni + o.degisen,
            ayrinti: `${o.yeni} yeni, ${o.degisen} değişen, ${o.ayni} aynı`,
            notlar: o.canias ? [`Canias ${o.canias.rapor} raporu okundu: ürün kartı olmayan ${o.canias.kartsiz_kod} kod atlandı.`] : [],
          };
        }
        case "satis_gecmisi": {
          const o = await satisOnizle(dosya);
          return {
            ozet: ozetle(o.ozet, { hatalar: satirdan(o.hatalar) }),
            engelleyen: o.hatalar.length,
            yazilacak: o.eklenecek,
            ayrinti: `${o.eklenecek} satır eklenecek${o.kayitli > 0 ? `, ${o.kayitli} satır zaten kayıtlı (atlanacak)` : ""}`,
            notlar: [],
          };
        }
        case "liste_fiyatlari": {
          const o = await listeOnizle(dosya);
          return {
            ozet: ozetle(o.ozet, { hatalar: satirdan(o.hatalar) }),
            engelleyen: o.hatalar.length,
            yazilacak: o.yeni + o.degisen,
            ayrinti: `${o.yeni} yeni, ${o.degisen} değişen, ${o.ayni} aynı`,
            notlar: [],
          };
        }
      }
    },
    [satinAlmaOnizle, fiyatOnizle, uretimOnizle, giderOnizle, stokOnizle, satisOnizle, listeOnizle],
  );

  const yukle = useCallback(
    async (tip: FiyatTipi, { dosya, senaryo, tarih, neden, onay, sorunluOnay }: FiyatYuklemeGirdisi): Promise<FiyatYuklemeSonucu> => {
      // `onay` yalnız 409 sonrası eklenir (mevcut ekranlardaki gibi; ilk istekte alan gönderilmez).
      const onayAlani = onay ? { onay: true } : {};
      switch (tip) {
        case "satin_alma": {
          const u = await satinAlmaUygula({
            dosya,
            senaryo: calisma(senaryo),
            neden,
            gecerlilik_basi: tarih,
            kartlari_guncelle: false,
            ...onayAlani,
          });
          const revize = u.revize_yazilan > 0 ? `, ${u.revize_yazilan} revize fiyat` : "";
          return { metin: `${u.malzeme_eklenen} yeni malzeme, ${u.fiyat_yazilan} fiyat yazıldı${revize}`, uyarilar: [] };
        }
        case "fiyat_listesi": {
          const u = await fiyatUygula({ dosya, senaryo: calisma(senaryo), gecerlilik_basi: tarih, neden, elle_ustune_yaz: false });
          const korunan = u.korunan_elle ? `; elle girilmiş ${u.korunan_elle} fiyat korundu` : "";
          return { metin: `${u.yazilan} fiyat yazıldı${korunan}`, uyarilar: [] };
        }
        case "uretim_adetleri": {
          const u = await uretimUygula({
            dosya,
            senaryo: calisma(senaryo),
            neden,
            ...onayAlani,
            ...(sorunluOnay ? { sorunlu_onay: true } : {}),
          });
          return { metin: `${u.eklenen} eklenen, ${u.guncellenen} güncellenen`, uyarilar: u.uyarilar };
        }
        case "gider_dagitim": {
          const u = await giderUygula({ dosya, senaryo: calisma(senaryo), neden, ...onayAlani });
          return { metin: `${u.havuz} gider havuzu, ${u.ambalaj} ambalaj sınıfı yazıldı`, uyarilar: [] };
        }
        case "stokta_kalan": {
          const u = await stokUygula({ dosya, senaryo: calisma(senaryo), neden, ...onayAlani });
          return { metin: `${u.eklenen} eklenen, ${u.guncellenen} güncellenen, ${u.ayni} aynı`, uyarilar: [] };
        }
        case "satis_gecmisi": {
          const u = await satisYukle(dosya);
          const atlanan = (u.atlanan_kayitli ?? 0) > 0 ? `; ${u.atlanan_kayitli} satır zaten kayıtlı olduğu için atlandı` : "";
          return { metin: `${u.eklenen} satır eklendi${atlanan}`, uyarilar: u.uyarilar ?? [] };
        }
        case "liste_fiyatlari": {
          const u = await listeYukle(dosya);
          return { metin: `${u.yazilan} satır yazıldı`, uyarilar: [] };
        }
      }
    },
    [satinAlmaUygula, fiyatUygula, uretimUygula, giderUygula, stokUygula, satisYukle, listeYukle],
  );

  return { onizle, yukle };
}
