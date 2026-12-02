import { useState } from "react";
import { Trash2 } from "lucide-react";
import { hataMetni, hataMetniVarsa } from "@/api/istemci";
import { useEslemeSil, useEslemeler, type KayitliEsleme } from "@/api/sorgular/topluYukleme";
import { OnayDiyalogu } from "@/bilesenler/OnayDiyalogu";
import { Button } from "@/bilesenler/ui/button";

/** Sunucunun UTC zamanı -> yerel "GG.AA.YYYY". Saat dilimi eki yoksa UTC sayılır. */
function tarihGoster(iso: string): string {
  const t = new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`);
  if (Number.isNaN(t.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(t.getDate())}.${p(t.getMonth() + 1)}.${t.getFullYear()}`;
}

/**
 * Dosya Yükle'nin altındaki açılır bölüm: kullanıcıların kaydettiği sütun eşlemeleri (yalnız başlık adları saklanır) ve silme.
 * `silebilir` yanlışsa (satın alma, izleyici) "Sil" görünmez.
 */
export function KayitliEslemeler({ silebilir }: { silebilir: boolean }) {
  const eslemeler = useEslemeler();
  const sil = useEslemeSil();
  const [silinecek, setSilinecek] = useState<KayitliEsleme | null>(null);
  const kayitlar = eslemeler.data?.kayitlar ?? [];

  function vazgec() {
    setSilinecek(null);
    sil.reset();
  }

  return (
    <details className="rounded-2xl border bg-card px-4 py-3 shadow-xs">
      <summary className="cursor-pointer text-sm font-medium">
        Kayıtlı sütun eşlemeleri{eslemeler.data ? ` (${kayitlar.length})` : ""}
        <span className="ml-2 font-normal text-muted-foreground">Bu başlıklarla gelen dosyalar sormadan okunur.</span>
      </summary>
      <div className="mt-3 flex flex-col gap-3 text-sm">
        {eslemeler.isPending ? (
          <p role="status" className="text-muted-foreground">
            Kayıtlı eşlemeler okunuyor…
          </p>
        ) : eslemeler.error ? (
          <p role="alert" className="text-destructive">
            Kayıtlı eşlemeler okunamadı: {hataMetni(eslemeler.error)}
          </p>
        ) : kayitlar.length === 0 ? (
          <p className="text-muted-foreground">
            Henüz kayıtlı eşleme yok. Tanınmayan bir dosyada "Sütunları eşle" ile yaptığınız seçim burada görünür.
          </p>
        ) : (
          <ul aria-label="Kayıtlı sütun eşlemeleri" className="flex flex-col divide-y">
            {kayitlar.map((k) => (
              <li
                key={k.kimlik}
                aria-label={k.okuyucu_adi}
                className="flex flex-wrap items-start gap-x-4 gap-y-2 py-3 first:pt-0 last:pb-0"
              >
                <div className="flex min-w-56 flex-1 flex-col gap-1">
                  <p className="font-medium">{k.okuyucu_adi}</p>
                  {k.ekran_adi && <p className="text-xs text-muted-foreground">{k.ekran_adi}</p>}
                  <ul aria-label="Eşlenen alanlar" className="flex flex-col gap-0.5">
                    {Object.entries(k.basliklar).map(([alan, baslik]) => (
                      <li key={alan} className="[overflow-wrap:anywhere]">
                        {k.gorunen[alan] ?? alan} <span aria-hidden>←</span>
                        <span className="sr-only"> sütunu: </span> <span className="font-medium">{baslik}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="text-xs text-muted-foreground">
                    Kaydeden: {k.olusturan} · {tarihGoster(k.tarih)}
                  </p>
                </div>
                {silebilir && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="text-destructive"
                    aria-label={`Eşlemeyi sil — ${k.okuyucu_adi}`}
                    onClick={() => setSilinecek(k)}
                  >
                    <Trash2 className="size-3.5" aria-hidden /> Sil
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {silinecek && (
        <OnayDiyalogu
          baslik="Bu eşleme silinsin mi?"
          onayMetni="Evet, sil"
          bekliyor={sil.isPending}
          hata={hataMetniVarsa(sil.error)}
          onOnayla={() => sil.mutate(silinecek.kimlik, { onSuccess: vazgec })}
          onVazgec={vazgec}
        >
          <p>
            <b>{silinecek.okuyucu_adi}</b>:{" "}
            {Object.entries(silinecek.basliklar)
              .map(([alan, baslik]) => `${silinecek.gorunen[alan] ?? alan} ← ${baslik}`)
              .join(", ")}
          </p>
          <p className="text-muted-foreground">
            Silindikten sonra bu başlıklarla gelen dosya yeniden "Tanınmadı" olur ve sütunları tekrar eşlemeniz gerekir. Daha önce yüklenmiş
            veriler etkilenmez.
          </p>
        </OnayDiyalogu>
      )}
    </details>
  );
}
