import { useState } from "react";
import { ApiHatasi } from "@/api/istemci";
import { OnayDiyalogu } from "@/bilesenler/OnayDiyalogu";

/** Backend `excel_ortak.sorunlu_onayi_denetle` 409 yanıtı: dosyada okunamayan satır var; açık onay olmadan yazılmaz. */
export const SORUNLU_SATIR_KODU = "sorunlu_satir_onayi";

/** Hata sorunlu satır onayı istiyorsa okunamayan satır sayısı; değilse null. Sayfalar bu durumda kendi hata kutusunu göstermez. */
export function sorunluSatirOnayi(e: unknown): number | null {
  if (!(e instanceof ApiHatasi) || e.durum !== 409 || e.kod !== SORUNLU_SATIR_KODU) return null;
  return typeof e.alanlar.sorunlu === "number" ? e.alanlar.sorunlu : Number(e.alanlar.sorunlu) || 0;
}

/**
 * Ortak 409 akışı (satır kaybı onayıyla aynı düzen). Kullanım:
 *   const sorunlu = useSorunluSatirOnayi();
 *   yukle.mutate(d, { onError: (e) => sorunlu.yakala(e, () => yukle.mutate({ ...d, sorunluOnay: true })) });
 *   ...{sorunlu.diyalog}
 * `yakala` hata sorunlu satır onayıysa diyaloğu açar ve true döner; onaylanınca `yenidenGonder` çağrılır.
 */
export function useSorunluSatirOnayi() {
  const [bekleyen, setBekleyen] = useState<{ adet: number; hucre: boolean; gonder: () => void } | null>(null);

  function yakala(e: unknown, yenidenGonder: () => void): boolean {
    const adet = sorunluSatirOnayi(e);
    if (adet === null) return false;
    // `alanlar.hucre`: SMM dönem kitabı — satır atlanmaz, sayı yerine metin yazılmış hücreler 0 okunur.
    setBekleyen({ adet, hucre: e instanceof ApiHatasi && e.alanlar.hucre === true, gonder: yenidenGonder });
    return true;
  }

  const diyalog = bekleyen ? (
    <OnayDiyalogu
      baslik={bekleyen.hucre ? `${bekleyen.adet} hücre 0 okunacak. Emin misiniz?` : `${bekleyen.adet} satır yazılmayacak. Emin misiniz?`}
      onayMetni={bekleyen.hucre ? "Evet, 0 sayarak yükle" : "Evet, bu satırlar olmadan yükle"}
      onOnayla={() => {
        const g = bekleyen.gonder;
        setBekleyen(null);
        g();
      }}
      onVazgec={() => setBekleyen(null)}
    >
      {bekleyen.hucre ? (
        <p>
          Dosyada {bekleyen.adet} sayı hücresi metin olarak yazılmış (önizlemedeki sorunlu satırlar). Yüklerseniz bu hücreler 0 okunur ve
          tutarlar eksik girebilir.
        </p>
      ) : (
        <p>
          Dosyada {bekleyen.adet} satır okunamadı (önizlemedeki sorunlu satırlar). Yüklerseniz bu satırlar yazılmaz ve veri eksik girer.
        </p>
      )}
      <p className="text-muted-foreground">
        En güvenlisi dosyayı düzeltip yeniden yüklemektir. Onaylarsanız onayınız değişiklik günlüğüne yazılır.
      </p>
    </OnayDiyalogu>
  ) : null;

  return { yakala, diyalog, acik: bekleyen !== null };
}
