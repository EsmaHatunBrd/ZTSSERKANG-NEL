import { useEffect, useId, useState } from "react";
import { hataMetni, hataMetniVarsa } from "@/api/istemci";
import {
  useEslemeKaydet,
  useEslemeOner,
  useOkuyucular,
  type EslemeOnerisi,
  type OkuyucuTanimi,
  type OneriAlani,
} from "@/api/sorgular/topluYukleme";
import { Girdi } from "@/bilesenler/Girdi";
import { Button } from "@/bilesenler/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/bilesenler/ui/dialog";
import { cn } from "@/lib/utils";
import { SECIM_SINIFI } from "./ortak";

/** Kaydetme yetkisi olmayan rolde düğmenin yanında yazan neden (sunucu: yalnız Genel Direktör ve Muhasebe). */
export const ESLEME_YETKI_METNI = "Eşlemeyi muhasebe ya da genel direktör kaydedebilir";

const TUR_ADI: Record<OneriAlani["tur"], string> = {
  kod: "kod",
  sayi: "sayı",
  tarih: "tarih",
  para: "para birimi",
  birim: "birim",
  yil: "yıl",
  metin: "metin",
};

const NEDEN_ADI: Record<NonNullable<OneriAlani["oneri_nedeni"]>, string> = {
  tam: "adı aynı",
  kayitli: "kayıtlı eşleme",
  benzer_ad: "adı benziyor",
  icerik: "içeriğinden",
  konum: "bilinen yerinden",
};

const AYRAC = " › ";

/** Okuyucuları gidecekleri alana göre gruplar: ekran adının ilk parçası ("Fiyat Çalışması", "Maliyet Muhasebesi"). */
function grupla(okuyucular: OkuyucuTanimi[]): [string, OkuyucuTanimi[]][] {
  const gruplar = new Map<string, OkuyucuTanimi[]>();
  for (const o of okuyucular) {
    const grup = o.ekran_adi.split(AYRAC)[0] || "Diğer";
    gruplar.set(grup, [...(gruplar.get(grup) ?? []), o]);
  }
  return [...gruplar.entries()];
}

/** Seçenek metni: ad ve gideceği ekran (grup adı başlıkta olduğu için ekran yolundan düşülür). */
function secenekMetni(o: OkuyucuTanimi): string {
  const yol = o.ekran_adi.split(AYRAC).slice(1).join(AYRAC);
  return yol && yol !== o.ad ? `${o.ad} → ${yol}` : o.ad;
}

/** Önerilen sütunlar önceden seçili gelir; aynı sütun iki alana önerildiyse yalnız ilki alınır. */
function ilkSecim(oneri: EslemeOnerisi): Record<string, number | null> {
  const var_ = new Set(oneri.sutunlar.map((s) => s.sira));
  const kullanilan = new Set<number>();
  const secim: Record<string, number | null> = {};
  for (const a of oneri.alanlar) {
    const sira = a.onerilen_sira ?? null;
    const uygun = sira !== null && var_.has(sira) && !kullanilan.has(sira);
    secim[a.ad] = uygun ? sira : null;
    if (uygun) kullanilan.add(sira);
  }
  return secim;
}

interface Props {
  dosya: File;
  /** Dosya tahminle tanındıysa okuyucu kimliği: "Bu dosya ne?" seçimi bununla başlar (kullanıcı değiştirebilir). */
  okuyucu?: string | null;
  /** Oturumdaki rol eşleme kaydedebilir mi. */
  kaydedebilir: boolean;
  /** Eşleme kaydedildikten sonra çağrılır: sayfa dosyayı yeniden tanır. Hata fırlatırsa pencere açık kalır ve mesajı gösterir. */
  onKaydedildi: () => Promise<void>;
  onKapat: () => void;
}

/**
 * Tanınmayan dosya için "Sütunları eşle" penceresi: önce dosyanın ne olduğu seçilir, sonra her alan için dosyadaki sütun.
 * Kaydedilen eşleme (yalnız başlık adları) aynı başlıklarla gelen dosyada sormadan uygulanır.
 * KVKK: örnek hücre değerleri yalnız bu pencerede gösterilir; hiçbir yere yazılmaz.
 */
export function SutunEslemeDiyalogu({ dosya, okuyucu: baslangicOkuyucu, kaydedebilir, onKaydedildi, onKapat }: Props) {
  const kimlik = useId();
  const okuyucular = useOkuyucular();
  const oner = useEslemeOner();
  const kaydet = useEslemeKaydet();

  const [okuyucu, setOkuyucu] = useState(baslangicOkuyucu ?? "");
  const [secim, setSecim] = useState<Record<string, number | null>>({});
  const [satirGirdisi, setSatirGirdisi] = useState("");
  const [taniyor, setTaniyor] = useState(false);
  const [taniHatasi, setTaniHatasi] = useState<string | null>(null);

  const oneri = !oner.isPending && !oner.isError ? oner.data : undefined;
  const secilenOkuyucu = okuyucular.data?.okuyucular.find((o) => o.kimlik === okuyucu) ?? null;
  const mesgul = kaydet.isPending || taniyor;

  function onerCagir(okuyucuKimligi: string, baslikSatiri?: number) {
    kaydet.reset();
    setTaniHatasi(null);
    oner.mutate(
      { dosya, okuyucu: okuyucuKimligi, baslik_satiri: baslikSatiri },
      {
        onSuccess: (v) => {
          setSecim(ilkSecim(v));
          setSatirGirdisi(String(v.baslik_satiri));
        },
      },
    );
  }

  // Tahminle tanınan dosyada tür bellidir: pencere açılır açılmaz öneri istenir (yalnız ilk açılışta).
  useEffect(() => {
    if (baslangicOkuyucu) onerCagir(baslangicOkuyucu);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function okuyucuSec(yeni: string) {
    setOkuyucu(yeni);
    setSecim({});
    setSatirGirdisi("");
    if (yeni) onerCagir(yeni);
    else oner.reset();
  }

  const satirNo = /^\d+$/.test(satirGirdisi.trim()) ? Number(satirGirdisi.trim()) : null;
  const satirGecerli = satirNo !== null && satirNo >= 1;
  const satirDegisti = satirGecerli && satirNo !== oneri?.baslik_satiri;
  function satiriUygula() {
    if (okuyucu && satirGecerli && satirDegisti && !oner.isPending) onerCagir(okuyucu, satirNo);
  }

  const sutunlar = oneri?.sutunlar ?? [];
  const sutun = (sira: number | null | undefined) => (sira == null ? undefined : sutunlar.find((s) => s.sira === sira));
  /** Sütun başka bir alanda seçili mi (bir sütun yalnız bir alana eşlenir). */
  const baskaAlanda = (sira: number, alan: string) => Object.entries(secim).some(([ad, s]) => ad !== alan && s === sira);
  const eksikZorunlu = (oneri?.alanlar ?? []).filter((a) => a.zorunlu && secim[a.ad] == null);
  const secilenSayisi = (oneri?.alanlar ?? []).filter((a) => secim[a.ad] != null).length;
  const kaydedilebilir = Boolean(oneri) && eksikZorunlu.length === 0 && secilenSayisi > 0;

  async function kaydetVeTani() {
    if (!oneri || !kaydedilebilir || !kaydedebilir || mesgul) return;
    setTaniHatasi(null);
    const harita: Record<string, string> = {};
    for (const a of oneri.alanlar) {
      const s = sutun(secim[a.ad]);
      if (s) harita[a.ad] = s.baslik;
    }
    try {
      await kaydet.mutateAsync({ okuyucu: oneri.okuyucu, harita, basliklar: oneri.sutunlar.map((s) => s.baslik) });
    } catch {
      return; // mesaj kaydet.error ile pencerede görünür
    }
    setTaniyor(true);
    try {
      await onKaydedildi();
    } catch (e) {
      setTaniHatasi(`Eşleme kaydedildi ancak dosya yeniden okunamadı: ${hataMetni(e)}`);
    } finally {
      setTaniyor(false);
    }
  }

  return (
    <Dialog open onOpenChange={(a) => !a && !mesgul && onKapat()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle className="pr-8 leading-snug [overflow-wrap:anywhere]">Sütunları eşle — {dosya.name}</DialogTitle>
          <DialogDescription>
            Dosyanın ne olduğunu ve hangi sütunun ne anlama geldiğini seçin. Seçiminiz kaydedilir; aynı başlıklarla gelen dosya bir daha
            sormadan okunur. Bu adımda dosyadaki veriler yazılmaz.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-col gap-1">
          <label htmlFor={`${kimlik}-okuyucu`} className="font-medium">
            1. Bu dosya ne?
          </label>
          {okuyucular.isPending ? (
            <p role="status" className="text-muted-foreground">
              Dosya türleri okunuyor…
            </p>
          ) : okuyucular.error ? (
            <p role="alert" className="text-destructive">
              Dosya türleri okunamadı: {hataMetni(okuyucular.error)}
            </p>
          ) : (
            <select
              id={`${kimlik}-okuyucu`}
              className={cn(SECIM_SINIFI, "h-9 w-full")}
              value={okuyucu}
              disabled={mesgul}
              onChange={(e) => okuyucuSec(e.target.value)}
            >
              <option value="">— Seçin —</option>
              {grupla(okuyucular.data.okuyucular).map(([grup, liste]) => (
                <optgroup key={grup} label={grup}>
                  {liste.map((o) => (
                    <option key={o.kimlik} value={o.kimlik}>
                      {secenekMetni(o)}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          )}
          {secilenOkuyucu && (
            <p className="text-muted-foreground">
              Gideceği ekran: <span className="text-foreground">{secilenOkuyucu.ekran_adi}</span>
            </p>
          )}
        </div>

        {okuyucu !== "" && (
          <div className="flex flex-col gap-3">
            <p className="font-medium">2. Hangi sütun ne?</p>

            <div className="flex flex-wrap items-end gap-x-3 gap-y-1">
              <label className="flex flex-col gap-1">
                <span className="text-xs text-muted-foreground">Başlık satırı (sütun adlarının yazdığı satır)</span>
                <Girdi
                  type="number"
                  min={1}
                  inputMode="numeric"
                  className="w-24"
                  aria-label="Başlık satırı"
                  aria-invalid={satirGirdisi !== "" && !satirGecerli}
                  disabled={oner.isPending || mesgul}
                  value={satirGirdisi}
                  onChange={(e) => setSatirGirdisi(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      satiriUygula();
                    }
                  }}
                />
              </label>
              <Button type="button" variant="outline" size="sm" disabled={!satirDegisti || oner.isPending || mesgul} onClick={satiriUygula}>
                Yeniden oku
              </Button>
              {oneri?.sayfa && <span className="pb-1.5 text-muted-foreground">Sayfa: {oneri.sayfa}</span>}
              {satirGirdisi !== "" && !satirGecerli && (
                <span className="w-full text-destructive">Satır numarası 1 ya da daha büyük olmalı.</span>
              )}
            </div>

            {oner.isPending && (
              <p role="status" className="text-muted-foreground">
                Dosyanın sütunları okunuyor…
              </p>
            )}
            {oner.error && (
              <p role="alert" className="text-destructive">
                {hataMetni(oner.error)}
              </p>
            )}

            {oneri && sutunlar.length === 0 && (
              <p className="text-muted-foreground">Bu satırda sütun başlığı bulunamadı. Başlık satırını değiştirin.</p>
            )}

            {oneri && sutunlar.length > 0 && (
              <>
                <p className="text-xs text-muted-foreground">
                  <span className="text-destructive">*</span> işaretli alanlar zorunludur. Örnek değerler dosyanızın ilk satırlarından
                  gelir; doğru sütunu seçtiğinizi kontrol etmek içindir.
                </p>
                <ul aria-label="Alanlar" className="flex flex-col divide-y rounded-xl border">
                  {oneri.alanlar.map((a) => {
                    const secili = sutun(secim[a.ad]);
                    const onerilenSecili = a.oneri_nedeni && a.onerilen_sira != null && secim[a.ad] === a.onerilen_sira;
                    const eksik = a.zorunlu && !secili;
                    return (
                      <li
                        key={a.ad}
                        aria-label={a.gorunen}
                        className="grid gap-x-4 gap-y-1.5 px-3 py-2.5 sm:grid-cols-[minmax(0,13rem)_minmax(0,15rem)_minmax(0,1fr)] sm:items-start"
                      >
                        <div className="flex flex-col">
                          <label htmlFor={`${kimlik}-alan-${a.ad}`} className="font-medium">
                            {a.gorunen}
                            {a.zorunlu && (
                              <span className="text-destructive" title="Zorunlu">
                                {" "}
                                *<span className="sr-only"> (zorunlu)</span>
                              </span>
                            )}
                          </label>
                          <span className="text-xs text-muted-foreground">
                            {TUR_ADI[a.tur] ?? a.tur}
                            {!a.zorunlu && " · isteğe bağlı"}
                          </span>
                        </div>
                        <div className="flex flex-col gap-1">
                          <select
                            id={`${kimlik}-alan-${a.ad}`}
                            className={cn(SECIM_SINIFI, "h-9 w-full", eksik && "border-destructive")}
                            aria-invalid={eksik}
                            disabled={mesgul}
                            value={secim[a.ad] ?? ""}
                            onChange={(e) => setSecim((m) => ({ ...m, [a.ad]: e.target.value === "" ? null : Number(e.target.value) }))}
                          >
                            <option value="">{a.zorunlu ? "— sütun seçin —" : "— yok —"}</option>
                            {sutunlar.map((s) => {
                              const dolu = baskaAlanda(s.sira, a.ad);
                              const adsiz = s.baslik.trim() === "";
                              return (
                                <option key={s.sira} value={s.sira} disabled={dolu || adsiz}>
                                  {adsiz ? `(başlıksız, ${s.sira + 1}. sütun)` : s.baslik}
                                  {dolu ? " (başka alanda seçili)" : ""}
                                </option>
                              );
                            })}
                          </select>
                          {onerilenSecili && a.oneri_nedeni && (
                            <span className="w-fit rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                              Öneri: {NEDEN_ADI[a.oneri_nedeni] ?? a.oneri_nedeni}
                            </span>
                          )}
                          {eksik && <span className="text-xs text-destructive">Bu alan için sütun seçin.</span>}
                        </div>
                        <p className="text-xs text-muted-foreground [overflow-wrap:anywhere] sm:pt-2">
                          {secili ? (
                            secili.ornekler.length > 0 ? (
                              <>
                                Örnek: <span className="text-foreground">{secili.ornekler.join(" · ")}</span>
                              </>
                            ) : (
                              "Bu sütunda dolu değer görülmedi."
                            )
                          ) : (
                            ""
                          )}
                        </p>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
          </div>
        )}

        {hataMetniVarsa(kaydet.error) && (
          <p role="alert" className="text-destructive">
            {hataMetniVarsa(kaydet.error)}
          </p>
        )}
        {taniHatasi && (
          <p role="alert" className="text-destructive">
            {taniHatasi}
          </p>
        )}

        <DialogFooter className="sm:items-center">
          <p className="text-xs text-muted-foreground sm:mr-auto">
            {!kaydedebilir
              ? `${ESLEME_YETKI_METNI}.`
              : oneri && eksikZorunlu.length > 0
                ? `Seçilmeyen zorunlu alanlar: ${eksikZorunlu.map((a) => a.gorunen).join(", ")}.`
                : oneri && secilenSayisi === 0
                  ? "En az bir sütun eşleyin."
                  : ""}
          </p>
          <Button type="button" variant="outline" disabled={mesgul} onClick={onKapat}>
            Vazgeç
          </Button>
          <Button
            type="button"
            disabled={!kaydedebilir || !kaydedilebilir || oner.isPending || mesgul}
            title={!kaydedebilir ? ESLEME_YETKI_METNI : undefined}
            onClick={() => void kaydetVeTani()}
          >
            {kaydet.isPending ? "Kaydediliyor…" : taniyor ? "Dosya yeniden okunuyor…" : "Kaydet ve tanı"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
