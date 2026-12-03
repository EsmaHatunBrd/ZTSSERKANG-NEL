import { Fragment, useEffect, useId, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { hataMetni, hataMetniVarsa } from "@/api/istemci";
import { RECETE_GECERSIZ, useReceteAgaciAyrinti, useReceteAgaciOnizle, useReceteAgaciUygula } from "@/api/sorgular/aktarim";
import type { AktarimOnizleReceteAgaci, ReceteAgaciSatiri, ReceteAgaciUrunu } from "@/api/tipler";
import { useYazmaKilidi } from "@/bilesenler/DuzenlemeKilidi";
import { Girdi } from "@/bilesenler/Girdi";
import { OnayDiyalogu } from "@/bilesenler/OnayDiyalogu";
import { useSenaryo } from "@/bilesenler/SenaryoSecici";
import { SonYuklemeSeridi } from "@/bilesenler/SonYuklemeSeridi";
import { Badge } from "@/bilesenler/ui/badge";
import { Button } from "@/bilesenler/ui/button";
import { YuklemeOzetiKutusu } from "@/bilesenler/YuklemeOzetiKutusu";
import { cn } from "@/lib/utils";
import { fireYuzdeMetni, sayiGoster } from "@/sayfalar/urun/yardimci";
import { D } from "@/yardimcilar/para";
import { FarkTablosu } from "./FarkTablosu";
import { dosyaSemasi } from "./TamKitapFormu";

type Durum = ReceteAgaciUrunu["durum"];

const AGAC_DURUM_ETIKETI: Record<Durum, string> = {
  yeni_urun: "Yeni ürün",
  recetesiz: "Reçetesi yok",
  farkli: "Mevcuttan farklı",
  ayni: "Mevcutla aynı",
};

const FARKLI_UYARISI = "Mevcut reçetenin yerine yeni versiyon yazılacak.";
/** Tabloda bir sayfada gösterilen ürün sayısı (yüzlerce ürünlük dosyada arayüz donmasın). */
const SAYFA_BOYU = 100;

type SiraAlani = "kod" | "ad" | "durum" | "satir_sayisi" | "kartsiz_malzeme";

/** Varsayılan seçim: backend'in önerisi (`secili`); mevcutla aynı olan ürün hiçbir zaman seçilmez. */
export function varsayilanSecim(urunler: ReceteAgaciUrunu[]): Set<string> {
  return new Set(urunler.filter((u) => u.secili && u.durum !== "ayni" && !u.eksik_satir).map((u) => u.kod));
}

const kucuk = (s: string) => s.toLocaleLowerCase("tr");

function AgacTablosu({ satirlar }: { satirlar: ReceteAgaciSatiri[] }) {
  if (satirlar.length === 0) return <p className="text-sm text-muted-foreground">Bu ürünün dosyada reçete satırı yok.</p>;
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-muted-foreground">
        <tr>
          <th className="py-1 pr-3 font-medium">Kod</th>
          <th className="py-1 pr-3 font-medium">Malzeme</th>
          <th className="py-1 pr-3 text-right font-medium">Miktar</th>
          <th className="py-1 pr-3 font-medium">Birim</th>
          <th className="py-1 text-right font-medium">Fire</th>
        </tr>
      </thead>
      <tbody>
        {satirlar.map((r, i) => (
          <tr key={i} className="border-t" data-seviye={r.seviye}>
            <td className="py-1 pr-3 whitespace-nowrap tabular-nums" style={{ paddingLeft: r.seviye * 14 }}>
              {r.seviye > 0 && (
                <span aria-hidden className="mr-1 text-muted-foreground">
                  └
                </span>
              )}
              {r.malzeme_kodu}
            </td>
            <td className="py-1 pr-3">
              {r.ad}
              {r.dugum_tipi === "ara_mamul" && (
                <Badge variant="outline" className="ml-2">
                  Ara mamul
                </Badge>
              )}
            </td>
            <td className="py-1 pr-3 text-right tabular-nums">{sayiGoster(r.miktar, 6)}</td>
            <td className="py-1 pr-3">{r.birim ?? "—"}</td>
            <td className="py-1 text-right tabular-nums">
              {D(r.fire_override).isZero() ? "—" : `%${fireYuzdeMetni(r.fire_override).replace(".", ",")}`}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Açılan ürünün reçete ağacı: önizleme ucu `ayrinti` ile yeniden çağrılır. */
function AgacAyrintisi({ dosya, senaryo, urun }: { dosya: File; senaryo: number; urun: ReceteAgaciUrunu }) {
  const s = useReceteAgaciAyrinti(dosya, senaryo, urun.kod);
  return (
    <section aria-label={`Reçete ağacı: ${urun.kod}`} className="rounded-md border bg-background p-3">
      {s.isPending ? (
        <p role="status" className="text-sm text-muted-foreground">
          Reçete ağacı okunuyor…
        </p>
      ) : s.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {hataMetni(s.error)}
        </p>
      ) : s.data ? (
        <AgacTablosu satirlar={s.data.satirlar} />
      ) : (
        <p className="text-sm text-muted-foreground">Bu ürünün reçete ağacı dosyada bulunamadı.</p>
      )}
    </section>
  );
}

function Sayilar({ o }: { o: AktarimOnizleReceteAgaci }) {
  const s = o.sayilar;
  const kartlar: [string, number, string?][] = [
    ["Toplam ürün", s.urun],
    ["Yeni ürün kartı açılacak", s.yeni_urun],
    ["Reçetesi yok", s.recetesiz],
    ["Mevcutla aynı", s.ayni],
    ["Mevcuttan farklı", s.farkli, s.farkli > 0 ? "text-amber-700 dark:text-amber-400" : undefined],
    ["Yazılamayacak", s.sorunlu, s.sorunlu > 0 ? "text-destructive" : undefined],
  ];
  return (
    <dl aria-label="Önizleme sayıları" className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
      {kartlar.map(([ad, n, renk]) => (
        <div key={ad} className="rounded-lg border p-2.5">
          <dt className="text-xs text-muted-foreground">{ad}</dt>
          <dd className={cn("text-xl font-semibold tabular-nums", renk)}>{n}</dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * Veri Aktar → Ürün reçetesi → Canias ürün ağacından toplu yükle: dosya seç → Önizle → ürünleri seç → neden → onay → yükle.
 * Seçim ürün kodu kümesi olarak tutulur; tablo sayfalanır.
 */
export function ReceteAgaciAktar({ sayfaBoyu = SAYFA_BOYU }: { sayfaBoyu?: number }) {
  const id = useId();
  const { senaryoId } = useSenaryo();
  const { kilitli, neden: kilitNedeni } = useYazmaKilidi();
  const [dosya, setDosya] = useState<File | null>(null);
  const [dosyaHata, setDosyaHata] = useState<string | undefined>(undefined);
  const [secili, setSecili] = useState<Set<string>>(() => new Set());
  const [arama, setArama] = useState("");
  const [durumSuz, setDurumSuz] = useState<Durum | "hepsi">("hepsi");
  const [sira, setSira] = useState<{ alan: SiraAlani; artan: boolean } | null>(null);
  const [sayfa, setSayfa] = useState(0);
  const [acik, setAcik] = useState<string | null>(null);
  const [neden, setNeden] = useState("");
  const [onayAcik, setOnayAcik] = useState(false);
  const onizle = useReceteAgaciOnizle();
  const uygula = useReceteAgaciUygula();

  const o = onizle.data;

  function sifirla() {
    onizle.reset();
    uygula.reset();
    setSecili(new Set());
    setAcik(null);
    setSayfa(0);
    setOnayAcik(false);
  }

  // Önizleme belirli bir çalışma için hesaplandı: üst çubukta çalışma değişirse eskimiş önizleme atılır.
  useEffect(() => {
    sifirla();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [senaryoId]);

  function onizleBaslat() {
    if (!dosya || senaryoId === null) return;
    sifirla();
    setArama("");
    setDurumSuz("hepsi");
    onizle.mutate({ dosya, senaryo: senaryoId }, { onSuccess: (y) => setSecili(varsayilanSecim(y.urunler)) });
  }

  const gorunen = useMemo(() => {
    if (!o) return [];
    const q = kucuk(arama.trim());
    let l = o.urunler.filter(
      (u) => (durumSuz === "hepsi" || u.durum === durumSuz) && (!q || kucuk(u.kod).includes(q) || kucuk(u.ad).includes(q)),
    );
    if (sira) {
      const { alan, artan } = sira;
      l = [...l].sort((a, b) => {
        const x = a[alan];
        const y = b[alan];
        const k =
          typeof x === "number" && typeof y === "number"
            ? x - y
            : alan === "durum"
              ? AGAC_DURUM_ETIKETI[a.durum].localeCompare(AGAC_DURUM_ETIKETI[b.durum], "tr")
              : String(x).localeCompare(String(y), "tr");
        return artan ? k : -k;
      });
    }
    return l;
  }, [o, arama, durumSuz, sira]);

  const sayfaSayisi = Math.max(1, Math.ceil(gorunen.length / sayfaBoyu));
  const etkinSayfa = Math.min(sayfa, sayfaSayisi - 1);
  const sayfadaki = gorunen.slice(etkinSayfa * sayfaBoyu, (etkinSayfa + 1) * sayfaBoyu);

  // Seçimin dökümü (onay penceresi ve düğme metni): yalnız önizlemedeki, aynı olmayan ürünler sayılır.
  const dokum = useMemo(() => {
    const d = { toplam: 0, yeniKart: 0, recetesiz: 0, farkli: 0, kodlar: [] as string[] };
    for (const u of o?.urunler ?? []) {
      if (!secili.has(u.kod) || u.durum === "ayni") continue;
      d.toplam += 1;
      d.kodlar.push(u.kod);
      if (u.durum === "yeni_urun") d.yeniKart += 1;
      else if (u.durum === "recetesiz") d.recetesiz += 1;
      else d.farkli += 1;
    }
    return d;
  }, [o, secili]);

  const nedenVar = neden.trim() !== "";
  const uygulanabilir = !!o && dokum.toplam > 0 && nedenVar && !uygula.isPending && !kilitli;

  function isaretle(kod: string, sec: boolean) {
    setSecili((eski) => {
      const yeni = new Set(eski);
      if (sec) yeni.add(kod);
      else yeni.delete(kod);
      return yeni;
    });
  }

  function topluSec(tur: "recetesiz" | "farkli" | "hicbiri") {
    if (!o) return;
    if (tur === "hicbiri") return setSecili(new Set());
    if (tur === "recetesiz")
      return setSecili(
        new Set(o.urunler.filter((u) => (u.durum === "yeni_urun" || u.durum === "recetesiz") && !u.eksik_satir).map((u) => u.kod)),
      );
    setSecili((eski) => new Set([...eski, ...o.urunler.filter((u) => u.durum === "farkli" && !u.eksik_satir).map((u) => u.kod)]));
  }

  function uygulaBaslat() {
    if (!dosya || senaryoId === null || !uygulanabilir) return;
    uygula.mutate(
      { dosya, senaryo: senaryoId, neden: neden.trim(), urunler: dokum.kodlar },
      {
        onSuccess: () => {
          // Yazılan reçeteler önizlemedeki durumları eskitti: aynı önizlemeyle ikinci kez yüklenmesin.
          onizle.reset();
          setSecili(new Set());
          setAcik(null);
          setNeden("");
        },
        onSettled: () => setOnayAcik(false),
      },
    );
  }

  function siraDegistir(alan: SiraAlani) {
    setSira((s) => (s?.alan !== alan ? { alan, artan: true } : s.artan ? { alan, artan: false } : null));
    setSayfa(0);
  }

  const baslik = (alan: SiraAlani, metin: string, sag = false) => (
    <th
      className={cn("px-2 py-1 font-medium", sag && "text-right")}
      aria-sort={sira?.alan === alan ? (sira.artan ? "ascending" : "descending") : undefined}
    >
      <button
        type="button"
        className="rounded-sm hover:underline focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
        onClick={() => siraDegistir(alan)}
      >
        {metin}
        {sira?.alan === alan ? (sira.artan ? " ↑" : " ↓") : ""}
      </button>
    </th>
  );

  const hata = hataMetniVarsa(onizle.error) ?? (onayAcik ? null : hataMetniVarsa(uygula.error));
  const sonuc = uygula.data;
  const yazilanYeniKart = sonuc?.yeni_urun ?? 0;

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <form
        noValidate
        aria-label="Canias ürün ağacından toplu reçete yükle"
        className="flex min-w-0 flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (uygulanabilir) setOnayAcik(true);
        }}
      >
        <p className="max-w-3xl text-sm text-muted-foreground">
          Canias'tan alınan ürün ağacı dosyası (düz döküm ya da BOMT05 ürün ağacı raporu) ile yüzlerce ürünün reçetesi tek seferde yüklenir.
          Dosyadaki her satış mamulünün (03 ile başlayan kodlar) reçetesi, seçili çalışmadaki reçeteyle karşılaştırılır. Seçtiğiniz ürünler
          için yeni reçete versiyonu açılır; eski versiyon geçmişte kalır. Sistemde olmayan ürünün kartı açılır.
        </p>
        {senaryoId !== null && (
          <SonYuklemeSeridi
            yol="/api/v1/aktarim/recete-agaci"
            sorgu={{ senaryo: senaryoId }}
            kilitli={kilitli}
            kilitNedeni={kilitNedeni}
            gecersiz={[...RECETE_GECERSIZ]}
          />
        )}
        {senaryoId === null && <p className="text-sm text-muted-foreground">Önce üst çubuktan bir senaryo seçin.</p>}

        <div className="flex max-w-3xl flex-col gap-1">
          <label htmlFor={`${id}-dosya`} className="text-sm font-medium">
            Canias ürün ağacı dosyası
          </label>
          <Girdi
            id={`${id}-dosya`}
            type="file"
            accept=".xlsx"
            aria-invalid={!!dosyaHata}
            aria-describedby={dosyaHata ? `${id}-dosya-hata` : undefined}
            onChange={(e) => {
              const f = e.target.files?.[0];
              const s = dosyaSemasi.safeParse(f);
              setDosyaHata(s.success ? undefined : s.error.issues[0]?.message);
              setDosya(s.success ? s.data : null);
              sifirla();
            }}
          />
          {dosyaHata && (
            <p id={`${id}-dosya-hata`} className="text-sm text-destructive">
              {dosyaHata}
            </p>
          )}
        </div>

        <div>
          <Button type="button" variant="outline" disabled={!dosya || senaryoId === null || onizle.isPending} onClick={onizleBaslat}>
            {onizle.isPending ? "Önizleniyor…" : "Önizle"}
          </Button>
          {onizle.isPending && (
            <span role="status" className="ml-3 text-sm text-muted-foreground">
              Dosya okunuyor; büyük dosyalarda bu biraz sürebilir.
            </span>
          )}
        </div>

        {o && (
          <section aria-label="Ürün ağacı önizlemesi" className="flex flex-col gap-4">
            <Sayilar o={o} />
            <YuklemeOzetiKutusu ozet={o.ozet} baslik="Canias ürün ağacı — sorunlu satırlar" />

            {o.sayilar.kartsiz_malzeme > 0 && (
              <div
                role="note"
                aria-label="Kartı olmayan malzemeler"
                className="rounded-md border border-amber-500/50 bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
              >
                <p className="font-medium">
                  {o.sayilar.kartsiz_malzeme} malzemenin kartı yok; bu malzemelerin fiyatı olmadığı için maliyet hesaplanamaz. Önce Satın
                  alma fiyat listesiyle açın.
                </p>
                {o.kartsiz_malzemeler.length > 0 && (
                  <p className="mt-1 tabular-nums">
                    Örnek kodlar: {o.kartsiz_malzemeler.join(", ")}
                    {o.sayilar.kartsiz_malzeme > o.kartsiz_malzemeler.length ? " …" : ""}
                  </p>
                )}
              </div>
            )}

            {o.urunler.length === 0 ? (
              <p className="text-sm text-muted-foreground">Dosyada yüklenebilecek ürün reçetesi bulunamadı.</p>
            ) : (
              <section aria-label="Ürünler" className="flex flex-col gap-2">
                <div className="flex flex-wrap items-end gap-3">
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`${id}-arama`} className="text-sm font-medium">
                      Ürün ara
                    </label>
                    <Girdi
                      id={`${id}-arama`}
                      type="search"
                      className="w-56"
                      placeholder="Kod ya da ad"
                      value={arama}
                      onChange={(e) => {
                        setArama(e.target.value);
                        setSayfa(0);
                      }}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`${id}-durum`} className="text-sm font-medium">
                      Durum
                    </label>
                    <select
                      id={`${id}-durum`}
                      className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm dark:bg-input/30"
                      value={durumSuz}
                      onChange={(e) => {
                        setDurumSuz(e.target.value as Durum | "hepsi");
                        setSayfa(0);
                      }}
                    >
                      <option value="hepsi">Hepsi</option>
                      {(Object.keys(AGAC_DURUM_ETIKETI) as Durum[]).map((d) => (
                        <option key={d} value={d}>
                          {AGAC_DURUM_ETIKETI[d]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div role="group" aria-label="Toplu seçim" className="flex flex-wrap items-center gap-1">
                    <Button type="button" variant="outline" size="sm" onClick={() => topluSec("recetesiz")}>
                      Reçetesi olmayanların hepsi
                    </Button>
                    <Button type="button" variant="outline" size="sm" disabled={o.sayilar.farkli === 0} onClick={() => topluSec("farkli")}>
                      Farklı olanları da seç
                    </Button>
                    <Button type="button" variant="outline" size="sm" onClick={() => topluSec("hicbiri")}>
                      Hiçbiri
                    </Button>
                  </div>
                </div>
                <p className="text-sm" aria-live="polite">
                  <span className="font-medium">Seçili {dokum.toplam} ürün</span>
                  <span className="text-muted-foreground">
                    {" "}
                    · gösterilen {gorunen.length} / {o.urunler.length}
                  </span>
                </p>

                <div className="max-h-[32rem] overflow-auto rounded-md border">
                  <table className="w-full text-sm" aria-label="Ürün ağacındaki ürünler">
                    <thead className="sticky top-0 z-10 bg-muted text-left">
                      <tr>
                        <th className="w-8 px-2 py-1">
                          <span className="sr-only">Seç</span>
                        </th>
                        {baslik("kod", "Kod")}
                        {baslik("ad", "Ürün")}
                        {baslik("durum", "Durum")}
                        {baslik("satir_sayisi", "Satır", true)}
                        {baslik("kartsiz_malzeme", "Kartsız malzeme", true)}
                        <th className="px-2 py-1 font-medium">Yarı mamul</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sayfadaki.length === 0 && (
                        <tr>
                          <td colSpan={7} className="px-2 py-6 text-center text-muted-foreground">
                            Aramaya uyan ürün yok.
                          </td>
                        </tr>
                      )}
                      {sayfadaki.map((u) => {
                        const ayni = u.durum === "ayni";
                        const isaretli = secili.has(u.kod) && !ayni;
                        const acikMi = acik === u.kod;
                        return (
                          <Fragment key={u.kod}>
                            <tr className="border-t align-top" data-durum={u.durum}>
                              <td className="px-2 py-1.5">
                                <input
                                  type="checkbox"
                                  className="size-4"
                                  aria-label={`Yükle: ${u.kod} ${u.ad}`}
                                  checked={isaretli}
                                  disabled={ayni || u.eksik_satir > 0}
                                  title={
                                    ayni
                                      ? "Mevcut reçeteyle aynı; yüklenecek bir değişiklik yok"
                                      : u.eksik_satir > 0
                                        ? "Reçete eksik; yüklenemez"
                                        : undefined
                                  }
                                  onChange={(e) => isaretle(u.kod, e.target.checked)}
                                />
                              </td>
                              <td className="px-2 py-1.5 whitespace-nowrap tabular-nums">
                                <button
                                  type="button"
                                  aria-expanded={acikMi}
                                  aria-label={`Reçete ağacını ${acikMi ? "gizle" : "göster"}: ${u.kod}`}
                                  className="inline-flex items-center gap-1 rounded-sm text-left hover:underline focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
                                  onClick={() => setAcik(acikMi ? null : u.kod)}
                                >
                                  <ChevronRight aria-hidden className={cn("size-3.5 transition-transform", acikMi && "rotate-90")} />
                                  {u.kod}
                                </button>
                              </td>
                              <td className="px-2 py-1.5">
                                {u.ad}
                                {isaretli && u.durum === "farkli" && (
                                  <span className="block text-xs text-amber-700 dark:text-amber-400">{FARKLI_UYARISI}</span>
                                )}
                                {u.eksik_satir > 0 && (
                                  <span className="block text-xs font-medium text-red-700 dark:text-red-400">
                                    Reçete eksik: {u.eksik_satir} satır okunamadı (aşağıdaki sorunlu satırlar). Bu ürün yüklenemez; Canias
                                    dökümünü düzeltip yeniden yükleyin.
                                  </span>
                                )}
                              </td>
                              <td className="px-2 py-1.5">
                                <Badge
                                  variant={ayni || u.durum === "farkli" ? "outline" : "secondary"}
                                  className={u.durum === "farkli" ? "border-amber-600/60 text-amber-800 dark:text-amber-300" : undefined}
                                >
                                  {AGAC_DURUM_ETIKETI[u.durum]}
                                </Badge>
                              </td>
                              <td className="px-2 py-1.5 text-right whitespace-nowrap tabular-nums">
                                {u.durum === "farkli" && u.mevcut_satir_sayisi != null
                                  ? `mevcut ${u.mevcut_satir_sayisi} → yeni ${u.satir_sayisi}`
                                  : u.satir_sayisi}
                              </td>
                              <td
                                className={cn(
                                  "px-2 py-1.5 text-right tabular-nums",
                                  u.kartsiz_malzeme > 0 && "font-medium text-amber-700 dark:text-amber-400",
                                )}
                              >
                                {u.kartsiz_malzeme > 0 ? u.kartsiz_malzeme : "—"}
                              </td>
                              <td
                                className="px-2 py-1.5 whitespace-nowrap tabular-nums"
                                title={u.yari_mamuller.length > 1 ? u.yari_mamuller.join(", ") : undefined}
                              >
                                {u.yari_mamul_kodu ?? (u.yari_mamuller.length > 1 ? `${u.yari_mamuller.length} yarı mamul` : "—")}
                              </td>
                            </tr>
                            {acikMi && dosya && senaryoId !== null && (
                              <tr className="bg-muted/30">
                                <td />
                                <td colSpan={6} className="px-2 py-2">
                                  <AgacAyrintisi dosya={dosya} senaryo={senaryoId} urun={u} />
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {sayfaSayisi > 1 && (
                  <nav aria-label="Ürün sayfaları" className="flex items-center gap-2 text-sm">
                    <Button type="button" variant="outline" size="sm" disabled={etkinSayfa === 0} onClick={() => setSayfa(etkinSayfa - 1)}>
                      Önceki
                    </Button>
                    <span className="tabular-nums">
                      Sayfa {etkinSayfa + 1} / {sayfaSayisi}
                    </span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={etkinSayfa >= sayfaSayisi - 1}
                      onClick={() => setSayfa(etkinSayfa + 1)}
                    >
                      Sonraki
                    </Button>
                  </nav>
                )}
              </section>
            )}

            <FarkTablosu
              baslik="Yazılamayacak ürünler"
              sutunlar={["Kod", "Ürün", "Neden"]}
              satirlar={o.hatali.map((h) => [h.kod, h.ad, h.mesaj])}
            />

            <div className="flex max-w-xl flex-col gap-1">
              <label htmlFor={`${id}-neden`} className="text-sm font-medium">
                Değişiklik nedeni
              </label>
              <Girdi id={`${id}-neden`} value={neden} required aria-required onChange={(e) => setNeden(e.target.value)} />
              <p className="text-xs text-muted-foreground">Zorunlu. Değişiklik Günlüğü'ne yazılır.</p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={!uygulanabilir} title={kilitNedeni}>
                {uygula.isPending ? "Yükleniyor…" : `${dokum.toplam} ürünün reçetesini yükle`}
              </Button>
              {kilitli ? (
                <span className="text-sm text-muted-foreground">{kilitNedeni}: reçete yüklenemez.</span>
              ) : dokum.toplam === 0 ? (
                <span className="text-sm text-muted-foreground">Yüklemek için en az bir ürün seçin.</span>
              ) : !nedenVar ? (
                <span className="text-sm text-muted-foreground">Yüklemek için değişiklik nedenini yazın.</span>
              ) : null}
            </div>
          </section>
        )}
      </form>

      {hata && (
        <div role="alert" className="max-w-3xl rounded-md border border-destructive/40 p-3 text-sm text-destructive">
          <p className="font-medium">{hata}</p>
        </div>
      )}

      {onayAcik && (
        <OnayDiyalogu
          baslik="Reçeteleri yükle"
          onayMetni={`${dokum.toplam} reçeteyi yükle`}
          bekliyor={uygula.isPending}
          hata={hataMetniVarsa(uygula.error)}
          onOnayla={uygulaBaslat}
          onVazgec={() => {
            setOnayAcik(false);
            uygula.reset();
          }}
        >
          <p>Seçtiğiniz {dokum.toplam} ürünün reçetesi seçili çalışmaya yazılacak:</p>
          <ul className="list-disc pl-5">
            <li>{dokum.yeniKart} yeni ürün kartı açılacak</li>
            <li>{dokum.yeniKart + dokum.recetesiz} ürüne ilk kez reçete yazılacak</li>
            <li>{dokum.farkli} mevcut reçetenin yerine yeni versiyon gelecek (eski versiyon geçmişte kalır)</li>
          </ul>
          <p className="text-muted-foreground">Gerekirse "Son yükleme — Geri al" ile bu yükleme geri alınabilir.</p>
        </OnayDiyalogu>
      )}

      {sonuc && (
        <section aria-label="Yükleme sonucu" className="flex max-w-3xl flex-col gap-2">
          <h2 className="text-lg font-semibold">Yükleme tamamlandı</h2>
          <p role="status" className="rounded-md bg-green-50 px-3 py-2 text-sm text-green-900 dark:bg-green-950/40 dark:text-green-200">
            {sonuc.uygulanan.length} reçete yazıldı, {yazilanYeniKart} yeni ürün kartı açıldı
            {sonuc.atlanan.length > 0 ? `; ${sonuc.atlanan.length} ürün aynı olduğu için atlandı` : ""}.
          </p>
          {yazilanYeniKart > 0 && (
            <p className="rounded-md border px-3 py-2 text-sm">
              Yeni açılan ürünlerde maliyet, üretim bilgisi girilene kadar hesaplanmaz. Üretim bilgilerini{" "}
              <Link to="/uretim-adetleri" className="font-medium underline underline-offset-2">
                Üretim Adetleri
              </Link>{" "}
              ekranından girin; eksikleri{" "}
              <Link to="/veri-kontrolu" className="font-medium underline underline-offset-2">
                Veri Kontrolü
              </Link>{" "}
              ekranında görebilirsiniz.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
