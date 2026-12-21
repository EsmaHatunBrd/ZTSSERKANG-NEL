import { useEffect, useId, useMemo, useRef, useState, type DragEvent } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { CircleCheck, Columns3, FileSpreadsheet, TriangleAlert, Upload, X } from "lucide-react";
import { kaliciKutu, useKaliciDurum } from "./kaliciDurum";
import { hataMetni, hataMetniVarsa } from "@/api/istemci";
import { useSmmReceteOnizle, useSmmReceteYukle, useSmmVeriOnizle, useSmmVeriYukle } from "@/api/sorgular/smm";
import { EN_COK_DOSYA, useTopluTani } from "@/api/sorgular/topluYukleme";
import type { SmmAnaReceteOnizleme, TanimaSonucu } from "@/api/tipler";
import { DUZENLEME_KILITLI_METNI, DuzenlemeKilidi, useDuzenlemeKilidi } from "@/bilesenler/DuzenlemeKilidi";
import { Girdi } from "@/bilesenler/Girdi";
import { useOturum } from "@/bilesenler/GirisKapisi";
import { OnayDiyalogu } from "@/bilesenler/OnayDiyalogu";
import { SatirKaybiOnayi, satirKaybi, type SatirKaybi } from "@/bilesenler/SatirKaybiOnayi";
import { SayfaBasligi } from "@/bilesenler/SayfaBasligi";
import { useSenaryo } from "@/bilesenler/SenaryoSecici";
import { MutabakatSatiri } from "@/bilesenler/MutabakatSatiri";
import { YuklemeOzetiKutusu, type YuklemeOzetiT } from "@/bilesenler/YuklemeOzetiKutusu";
import { Button } from "@/bilesenler/ui/button";
import { cn } from "@/lib/utils";
import { alanaYazabilir } from "@/yardimcilar/rolYetkisi";
import { senaryoEtiketi } from "@/yardimcilar/senaryo";
import { bugunIso } from "@/yardimcilar/tarih";
import {
  FIYAT_YAZMA_ALANI,
  SORUNLU_ONAYLI,
  TARIH_BICIMI,
  fiyatTipi,
  satirHatalari,
  useFiyatYukleme,
  type FiyatOnizlemeSonucu,
  type SatirHatasi,
} from "./dosyaYukleFiyat";
import { KayitliEslemeler } from "./KayitliEslemeler";
import { DonemSecici, SECIM_SINIFI, useSmmDonemSecimi } from "./ortak";
import { SmmDuzenlemeKilidi, useSmmYazabilir } from "./SmmDuzenlemeKilidi";
import { MasrafSecimi } from "./SmmVeri";
import { ESLEME_YETKI_METNI, SutunEslemeDiyalogu } from "./SutunEslemeDiyalogu";

type VeriOnizleme = Awaited<ReturnType<ReturnType<typeof useSmmVeriOnizle>["mutateAsync"]>>;

interface Satir {
  id: number;
  dosya: File;
  t: TanimaSonucu;
}

/** Bir dosyanın önizlemesi; `anahtar` hangi hedef için alındığını söyler (dönem, çalışma ya da tarih değişince eskisi geçersizdir). */
interface Onizleme {
  anahtar: string;
  recete?: SmmAnaReceteOnizleme;
  veri?: VeriOnizleme;
  fiyat?: FiyatOnizlemeSonucu;
  hata?: string;
}

type Sonuc =
  | { durum: "yukleniyor" }
  | { durum: "yuklendi"; metin: string; ozet: YuklemeOzetiT | null; uyarilar?: string[] }
  | { durum: "hata"; mesaj: string; satirHatalari?: SatirHatasi[] }
  | { durum: "vazgecildi" };

type Soru = { tur: "kayip"; dosya: string; kayip: SatirKaybi } | { tur: "elle"; dosya: string; ad: string; adet: number };

type Ton = "yesil" | "sari" | "gri" | "kirmizi";
const TON_SINIFI: Record<Ton, string> = {
  yesil: "bg-kart-yesil",
  sari: "bg-kart-sari",
  gri: "bg-muted text-muted-foreground",
  kirmizi: "bg-destructive/10 text-destructive",
};

/** Backend `ekran` anahtarı -> arayüz rotası. Veri Aktar'ın sekmeleri adreste taşınmadığı için hepsi aynı sayfaya gider. */
const EKRAN_ROTASI: Record<string, string> = {
  smm_receteler: "/smm/receteler",
  smm_veri: "/smm/veri",
  smm_donemler: "/smm",
  veri_aktar_kitap: "/recete-aktar",
  veri_aktar_satin_alma: "/recete-aktar",
  veri_aktar_uretim: "/recete-aktar",
  veri_aktar_gider: "/recete-aktar",
  veri_aktar_recete: "/recete-aktar",
  veri_aktar_stok: "/recete-aktar",
  malzeme_fiyatlari: "/fiyatlar",
  satis_gecmisi: "/satis-gecmisi",
  liste_calismasi: "/liste-calismasi",
};

function ekranYolu(ekran: string | null | undefined, donemId: number | null): string | null {
  const yol = ekran ? EKRAN_ROTASI[ekran] : undefined;
  if (!yol) return null;
  return ekran === "smm_veri" && donemId !== null ? `${yol}?donem=${donemId}` : yol;
}

/**
 * Yüklenen verinin sonradan GÖRÜLDÜĞÜ ekran (kontrol için). Backend `ekran_adi` Fiyat Çalışması türlerinde yükleme ekranını
 * (Veri Aktar › …) söyler; kullanıcı verinin nerede duracağını ve nereden kontrol edeceğini oradan çıkaramaz.
 */
const SONUC_EKRANI: Record<string, { ad: string; yol: string }> = {
  satin_alma: { ad: "Fiyat Çalışması › Malzeme Fiyatları", yol: "/fiyatlar" },
  fiyat_listesi: { ad: "Fiyat Çalışması › Malzeme Fiyatları", yol: "/fiyatlar" },
  uretim_adetleri: { ad: "Fiyat Çalışması › Üretim Adetleri", yol: "/uretim-adetleri" },
  gider_dagitim: { ad: "Fiyat Çalışması › Gider Dağıtım", yol: "/gider" },
  stokta_kalan: { ad: "Fiyat Çalışması › Genel Bakış", yol: "/genel-bakis" },
  satis_gecmisi: { ad: "Fiyat Çalışması › Satış Geçmişi", yol: "/satis-gecmisi" },
  liste_fiyatlari: { ad: "Fiyat Çalışması › Liste çalışması", yol: "/liste-calismasi" },
  smm_recete: { ad: "Maliyet Muhasebesi › Reçeteler", yol: "/smm/receteler" },
};

function sonucEkrani(t: TanimaSonucu, donemId: number | null): { ad: string; yol: string } | null {
  const tip = t.yukleme?.tip;
  if (!tip) return null;
  if (tip === "smm_kaynak")
    return { ad: t.ekran_adi ?? "Maliyet Muhasebesi › Veri Girişi", yol: donemId !== null ? `/smm/veri?donem=${donemId}` : "/smm/veri" };
  return SONUC_EKRANI[tip] ?? null;
}

const gerekir = (t: TanimaSonucu, ne: string) => Boolean(t.yukleme) && t.gereken.includes(ne);

/**
 * Dosyanın yazacağı yer: aynı yere iki dosya düşerse ikisi de yüklenmez. Fiyat Çalışması dosyalarında hedef tür + seçili çalışmadır.
 * Satış geçmişi ekleme yapar (yerine geçmez): iki satış dosyası çakışma sayılmaz.
 */
function hedefAnahtari(t: TanimaSonucu, senaryoId: number | null): string | null {
  if (!t.yukleme) return null;
  const ft = fiyatTipi(t);
  if (ft) return ft === "satis_gecmisi" ? null : `fiyat:${ft}:${gerekir(t, "calisma") ? (senaryoId ?? "") : ""}`;
  return t.yukleme.tip === "smm_recete" ? "recete" : `kaynak:${t.yukleme.kaynak ?? ""}`;
}

interface OnizlemeBaglami {
  donemId: number | null;
  senaryoId: number | null;
  calismaKilitli: boolean;
  neden: string;
  tarih: string;
  /** Canias Alımlar raporunda masraf seçimi (kullanıcı seçmediyse null: sunucu varsayılanı). Değişince önizleme yenilenir. */
  masraf: boolean | null;
}

/** Önizlemenin alındığı hedef; gerekenler (dönem, çalışma, neden, tarih) hazır değilse null: önizleme henüz çağrılmaz. */
function onizlemeAnahtari(t: TanimaSonucu, b: OnizlemeBaglami): string | null {
  if (!t.yukleme) return null;
  if (fiyatTipi(t)) {
    const calisma = gerekir(t, "calisma");
    if (calisma && (b.senaryoId === null || b.calismaKilitli)) return null;
    if (gerekir(t, "neden") && b.neden === "") return null;
    const tarihli = gerekir(t, "gecerlilik_basi");
    if (tarihli && !TARIH_BICIMI.test(b.tarih)) return null;
    return `fiyat:${calisma ? b.senaryoId : ""}:${tarihli ? b.tarih : ""}`;
  }
  if (t.yukleme.tip === "smm_recete") return "recete";
  return b.donemId === null ? null : `donem:${b.donemId}:${b.masraf === null ? "" : b.masraf ? "dahil" : "haric"}`;
}

function receteOzeti(o: SmmAnaReceteOnizleme): YuklemeOzetiT {
  return {
    okunan: o.okunan ?? 0,
    yeni: o.yeni ?? 0,
    degisen: o.degisen ?? 0,
    ayni: o.ayni ?? 0,
    silinecek: o.silinecek ?? 0,
    atlanan: o.atlanan ?? 0,
    sorunlu: o.sorunlu ?? [],
    uyarilar: o.uyarilar ?? [],
    mutabakat: o.mutabakat ?? null,
    okunmayan_sutunlar: o.okunmayan_sutunlar ?? [],
  };
}

const BAGLANTI = "font-medium text-primary underline underline-offset-4";

/** Dosya kullanıcının kaydettiği sütun eşlemesiyle mi okundu (sunucu bunu yalnız `notlar` metniyle bildirir). */
const kayitliEslemeyle = (t: TanimaSonucu) => t.taninan && t.notlar.some((n) => n.includes("kayıtlı eşlemeyle okundu"));

function Rozet({ ton, children }: { ton: Ton; children: string }) {
  return <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap", TON_SINIFI[ton])}>{children}</span>;
}

/**
 * Dosya Yükle: aylık Excel'ler birlikte bırakılır; uygulama her birini içeriğinden tanır, önizler ve "Hepsini yükle" ile sırayla
 * ilgili ekranın mevcut yükleme ucuna gönderir. Buradan yüklenemeyen dosyalar için gideceği ekran gösterilir.
 */
export default function SmmDosyaYukle() {
  const secim = useSmmDonemSecimi();
  const [params] = useSearchParams();
  // Varsayılan: en yeni AÇIK dönem (kapatılmış döneme yüklenemez); adreste ?donem= varsa o.
  const donemId = params.get("donem") ? secim.donemId : (secim.liste.find((d) => !d.kilitli)?.id ?? secim.donemId);
  const secili = secim.liste.find((d) => d.id === donemId) ?? null;
  const donemKilitli = Boolean(secili?.kilitli);

  const tani = useTopluTani();
  // Eşleme kaydedilince yalnız o dosya yeniden tanınır (ayrı istek durumu: bırakma alanı "tanınıyor" görünmez).
  const yenidenTani = useTopluTani().mutateAsync;
  const receteOnizle = useSmmReceteOnizle().mutateAsync;
  const veriOnizle = useSmmVeriOnizle(donemId).mutateAsync;
  const receteYukle = useSmmReceteYukle().mutateAsync;
  const veriYukle = useSmmVeriYukle(donemId).mutateAsync;

  // Fiyat Çalışması dosyaları: seçili çalışma uygulamanın her yerindeki kaynaktan (?senaryo= / son seçim) gelir.
  const { senaryoId, senaryo, senaryolar, kilitli: calismaKilitli, sec: calismaSec } = useSenaryo();
  const calismaAdi = senaryo ? `${senaryo.sezon_ad} · ${senaryo.ad}` : null;
  const { onizle: fiyatOnizle, yukle: fiyatYukle } = useFiyatYukleme(senaryoId);

  // Tek düzenleme kilidi (sekme genelinde); hangi dosyayı kimin yükleyebileceği role göre satır satır belirlenir.
  const { girisZorunlu, rol } = useOturum();
  const smmYazabilir = useSmmYazabilir();
  const yazmaKilitli = !useDuzenlemeKilidi("malzeme").acik;
  const kilitNedeni = yazmaKilitli ? DUZENLEME_KILITLI_METNI : undefined;
  const smmAlani = useLocation().pathname.startsWith("/smm");

  const kimlik = useId();
  const bugun = useMemo(() => bugunIso(), []);
  // Çalışma durumu sayfadan çıkınca silinmez (bkz. kaliciDurum): başka ekrana bakıp geri dönünce bırakılan dosyalar yerinde durur.
  const [ortakNeden, setOrtakNeden] = useKaliciDurum("dosya-yukle:ortak-neden", "");
  const [nedenler, setNedenler] = useKaliciDurum<Record<number, string>>("dosya-yukle:nedenler", {});
  const [tarihler, setTarihler] = useKaliciDurum<Record<number, string>>("dosya-yukle:tarihler", {});

  const girdi = useRef<HTMLInputElement>(null);
  const sayac = kaliciKutu("dosya-yukle:sayac", () => 0);
  const baslatilan = kaliciKutu("dosya-yukle:baslatilan", () => new Map<number, string>());
  const coz = kaliciKutu<((evet: boolean) => void) | null>("dosya-yukle:coz", () => null);
  const [satirlar, setSatirlar] = useKaliciDurum<Satir[]>("dosya-yukle:satirlar", []);
  const [onizlemeler, setOnizlemeler] = useKaliciDurum<Record<number, Onizleme>>("dosya-yukle:onizlemeler", {});
  const [sonuclar, setSonuclar] = useKaliciDurum<Record<number, Sonuc>>("dosya-yukle:sonuclar", {});
  const [masraflar, setMasraflar] = useKaliciDurum<Record<number, boolean>>("dosya-yukle:masraflar", {});
  /** Okunamayan satırı olan dosyada "bu satırlar olmadan yükle" onayı (dosya başına; sunucuya sorunlu_onay olarak gider). */
  const [sorunluOnaylari, setSorunluOnaylari] = useKaliciDurum<Record<number, boolean>>("dosya-yukle:sorunlu-onay", {});
  const [uzerinde, setUzerinde] = useState(false);
  const [girdiHatasi, setGirdiHatasi] = useState<string | null>(null);
  const [onayAcik, setOnayAcik] = useState(false);
  // Yükleme sürerken sayfadan çıkılırsa iş arka planda biter; geri dönülünce durum ve bekleyen onay sorusu yerinde olmalı.
  const [calisiyor, setCalisiyor] = useKaliciDurum("dosya-yukle:calisiyor", false);
  const [soru, setSoru] = useKaliciDurum<Soru | null>("dosya-yukle:soru", null);
  const [eslemeId, setEslemeId] = useState<number | null>(null);
  const [eslemeSonrasi, setEslemeSonrasi] = useKaliciDurum<Record<number, boolean>>("dosya-yukle:esleme-sonrasi", {});

  // Her dosyanın girdileri: neden (satırda yazılmadıysa sayfadaki ortak neden), geçerlilik tarihi (varsayılan bugün) ve önizleme hedefi.
  const girdiler = useMemo(
    () =>
      new Map(
        satirlar.map((s) => {
          const neden = (nedenler[s.id] ?? ortakNeden).trim();
          const tarih = tarihler[s.id] ?? bugun;
          const masraf = masraflar[s.id] ?? null;
          const anahtar = onizlemeAnahtari(s.t, { donemId, senaryoId, calismaKilitli, neden, tarih, masraf });
          return [s.id, { neden, tarih, masraf, anahtar }] as const;
        }),
      ),
    [satirlar, nedenler, ortakNeden, tarihler, bugun, donemId, senaryoId, calismaKilitli, masraflar],
  );

  // Buradan yüklenebilen her dosya için ilgili ekranın önizleme ucu, gerekenler hazır olunca kendiliğinden çağrılır;
  // dönem (aylık kaynaklar), çalışma ya da geçerlilik tarihi (Fiyat Çalışması dosyaları) değişince yeniden.
  useEffect(() => {
    for (const s of satirlar) {
      const y = s.t.yukleme;
      const g = girdiler.get(s.id);
      const anahtar = g?.anahtar;
      if (!y || !g || !anahtar || baslatilan.current.get(s.id) === anahtar || sonuclar[s.id]?.durum === "yuklendi") continue;
      baslatilan.current.set(s.id, anahtar);
      const ft = fiyatTipi(s.t);
      const istek: Promise<Onizleme> = ft
        ? fiyatOnizle(ft, { dosya: s.dosya, senaryo: senaryoId, tarih: g.tarih }).then((fiyat) => ({ anahtar, fiyat }))
        : y.tip === "smm_recete"
          ? receteOnizle(s.dosya).then((recete) => ({ anahtar, recete }))
          : veriOnizle({ kaynak: y.kaynak ?? "", dosya: s.dosya, masrafDahil: g.masraf }).then((veri) => ({ anahtar, veri }));
      void istek
        .catch((e: unknown): Onizleme => ({ anahtar, hata: hataMetni(e) }))
        .then((o) => {
          if (baslatilan.current.get(s.id) === anahtar) setOnizlemeler((m) => ({ ...m, [s.id]: o }));
        });
    }
  }, [satirlar, girdiler, senaryoId, sonuclar, receteOnizle, veriOnizle, fiyatOnizle]);

  function dosyalariEkle(liste: File[]) {
    if (liste.length === 0) return;
    if (liste.length > EN_COK_DOSYA) {
      setGirdiHatasi(`Bir seferde en çok ${EN_COK_DOSYA} dosya bırakılabilir.`);
      return;
    }
    setGirdiHatasi(null);
    tani.mutate(liste, {
      onSuccess: (v) => {
        if (v.dosyalar.length !== liste.length) {
          setGirdiHatasi("Sunucu dosyaların hepsi için yanıt vermedi. Lütfen tekrar deneyin.");
          return;
        }
        setSatirlar((eski) => [...eski, ...liste.map((dosya, i) => ({ id: ++sayac.current, dosya, t: v.dosyalar[i] }))]);
      },
    });
  }

  function birak(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setUzerinde(false);
    if (!tani.isPending && !calisiyor) dosyalariEkle(Array.from(e.dataTransfer.files));
  }

  function cikar(id: number) {
    baslatilan.current.delete(id);
    setSatirlar((eski) => eski.filter((s) => s.id !== id));
  }

  /** Listeyi boşaltır (yüklenmiş verilere dokunmaz): dosyalar, önizlemeler, sonuçlar ve satırlara yazılan neden / tarihler. */
  function listeyiTemizle() {
    baslatilan.current.clear();
    setSatirlar([]);
    setOnizlemeler({});
    setSonuclar({});
    setMasraflar({});
    setSorunluOnaylari({});
    setNedenler({});
    setTarihler({});
    setEslemeSonrasi({});
  }

  /** Sütun eşlemesi kaydedildi: yalnız o dosya yeniden tanınır; tanınırsa normal akışa (önizleme, Hazır, Hepsini yükle) girer. */
  async function eslemeKaydedildi(s: Satir) {
    const v = await yenidenTani([s.dosya]);
    const t = v.dosyalar[0];
    if (v.dosyalar.length !== 1 || !t) throw new Error("Sunucu dosya için yanıt vermedi. Lütfen tekrar deneyin.");
    baslatilan.current.delete(s.id);
    setSatirlar((eski) => eski.map((x) => (x.id === s.id ? { ...x, t } : x)));
    setEslemeSonrasi((m) => ({ ...m, [s.id]: true }));
    setEslemeId(null);
  }

  const yuklendi = (id: number) => sonuclar[id]?.durum === "yuklendi";
  const gecerliOnizleme = (s: Satir): Onizleme | null => {
    const o = onizlemeler[s.id];
    return o && o.anahtar === girdiler.get(s.id)?.anahtar ? o : null;
  };

  // Aynı yere (aynı aylık kaynak, reçeteler ya da aynı çalışmanın aynı verisi) düşen, henüz yüklenmemiş dosyalar.
  const hedefSayisi = new Map<string, number>();
  for (const s of satirlar) {
    const h = hedefAnahtari(s.t, senaryoId);
    if (h && !yuklendi(s.id)) hedefSayisi.set(h, (hedefSayisi.get(h) ?? 0) + 1);
  }
  const cakisir = (s: Satir) => !yuklendi(s.id) && (hedefSayisi.get(hedefAnahtari(s.t, senaryoId) ?? "") ?? 0) > 1;
  const cakismaVar = satirlar.some(cakisir);
  const donemGerekir = (s: Satir) => s.t.yukleme?.tip === "smm_kaynak" || s.t.gereken.includes("donem");
  const donemIsteyenVar = satirlar.some((s) => donemGerekir(s) && !yuklendi(s.id));
  const calismaGerekir = (s: Satir) => gerekir(s.t, "calisma");
  // Liste fiyatları çalışma gerektirmez ama bölenler seçili çalışmadan yazılır: seçim onda da görünür.
  const calismaIsteyenVar = satirlar.some((s) => (calismaGerekir(s) || fiyatTipi(s.t) === "liste_fiyatlari") && !yuklendi(s.id));
  const nedenIsteyenVar = satirlar.some((s) => gerekir(s.t, "neden") && !yuklendi(s.id));
  const fiyatDosyasiVar = satirlar.some((s) => fiyatTipi(s.t) !== null);
  const nedenEksik = (s: Satir) => gerekir(s.t, "neden") && (girdiler.get(s.id)?.neden ?? "") === "";
  const tarihEksik = (s: Satir) => gerekir(s.t, "gecerlilik_basi") && !TARIH_BICIMI.test(girdiler.get(s.id)?.tarih ?? "");
  /** Oturumdaki rol bu dosyanın yazdığı alana yazabilir mi (SMM: Genel Direktör ve Muhasebe; malzeme fiyatı: satın alma da). */
  const yetkili = (s: Satir) => {
    const ft = fiyatTipi(s.t);
    return ft ? alanaYazabilir(girisZorunlu, rol, FIYAT_YAZMA_ALANI[ft]) : smmYazabilir;
  };

  /** Okunamayan satırı atlayıp kalanını yazan tür mü (SMM dosyaları, üretim adetleri): öyleyse açık onay ister. */
  function sorunluOnayGerekir(s: Satir): boolean {
    const ft = fiyatTipi(s.t);
    return ft === null || SORUNLU_ONAYLI.includes(ft);
  }

  /** Satırın durumu: rozet ve "Hepsini yükle"ye girip girmeyeceği. */
  function durum(s: Satir): { etiket: string; ton: Ton; hazir: boolean; okunuyor?: boolean } {
    const sonuc = sonuclar[s.id];
    if (sonuc?.durum === "yuklendi") return { etiket: "Yüklendi", ton: "yesil", hazir: false };
    if (sonuc?.durum === "yukleniyor") return { etiket: "Yükleniyor…", ton: "gri", hazir: false };
    if (!s.t.taninan) return { etiket: "Tanınmadı", ton: "kirmizi", hazir: false };
    if (!s.t.yukleme) return { etiket: "Kendi ekranından yüklenir", ton: "gri", hazir: false };
    if (!yetkili(s)) return { etiket: "Yetkiniz yok", ton: "gri", hazir: false };
    // Sütunları tahminle tanınan dosya, kullanıcı eşlemeyi onaylayana kadar yüklenmez (sunucu da 422 `tahmin_onayi` döner).
    if (s.t.tahminli) return { etiket: "Onay gerekiyor", ton: "sari", hazir: false };
    if (cakisir(s)) return { etiket: "Aynı yere iki dosya", ton: "kirmizi", hazir: false };
    if (donemGerekir(s) && donemId === null) return { etiket: "Seçim gerekiyor", ton: "sari", hazir: false };
    if (donemGerekir(s) && donemKilitli) return { etiket: "Dönem kapalı", ton: "kirmizi", hazir: false };
    if (calismaGerekir(s) && senaryoId === null) return { etiket: "Seçim gerekiyor", ton: "sari", hazir: false };
    if (calismaGerekir(s) && calismaKilitli) return { etiket: "Çalışma kilitli", ton: "kirmizi", hazir: false };
    if (nedenEksik(s) || tarihEksik(s)) return { etiket: "Seçim gerekiyor", ton: "sari", hazir: false };
    const o = gecerliOnizleme(s);
    if (!o) return { etiket: "Okunuyor…", ton: "gri", hazir: false, okunuyor: true };
    if (o.hata) return { etiket: "Okunamadı", ton: "kirmizi", hazir: false };
    if (o.fiyat?.ozet.tahminli || o.veri?.tahminli || o.recete?.tahminli) return { etiket: "Onay gerekiyor", ton: "sari", hazir: false };
    // Dosyadaki toplam ile yazılacak + atlananlar tutmuyorsa (açıklanamayan fark) dosya yüklenmez; sunucu da 422 `mutabakat_farki` döner.
    const mutabakat = o.fiyat?.ozet.mutabakat ?? o.veri?.mutabakat ?? o.recete?.mutabakat;
    if (mutabakat && !mutabakat.tutuyor) return { etiket: "Fark var", ton: "kirmizi", hazir: false };
    // Sunucu tek hatalı satırda dosyanın tamamını reddeder (satış geçmişi, liste fiyatları, stokta kalan, satın alma): hazır sayılmaz.
    if (o.fiyat && o.fiyat.engelleyen > 0) return { etiket: `${o.fiyat.engelleyen} sorunlu satır`, ton: "kirmizi", hazir: false };
    if (o.fiyat && o.fiyat.yazilacak === 0) return { etiket: "Yazılacak değişiklik yok", ton: "gri", hazir: false };
    const yazilacak = o.fiyat ? o.fiyat.yazilacak : o.recete ? o.recete.satir_sayisi : (o.veri?.dosyadaki ?? 0);
    if (yazilacak === 0) return { etiket: "Yüklenecek satır yok", ton: "kirmizi", hazir: false };
    const sorunlu = (o.fiyat?.ozet.sorunlu ?? o.recete?.sorunlu ?? o.veri?.sorunlu ?? []).length;
    if (sonuc?.durum === "hata") return { etiket: "Yüklenemedi", ton: "kirmizi", hazir: true };
    if (sonuc?.durum === "vazgecildi") return { etiket: "Vazgeçildi", ton: "sari", hazir: true };
    // SMM dosyalarında ve üretim adetlerinde okunamayan satır atlanıp kalanı yazılır: açık onay olmadan yüklenmez (sunucu da 409 döner).
    if (sorunlu > 0 && sorunluOnayGerekir(s))
      return sorunluOnaylari[s.id]
        ? { etiket: `${sorunlu} satır atlanacak`, ton: "sari", hazir: true }
        : { etiket: `${sorunlu} satır okunamadı`, ton: "kirmizi", hazir: false };
    if (sorunlu > 0) return { etiket: `${sorunlu} sorunlu satır`, ton: "sari", hazir: true };
    return { etiket: "Hazır", ton: "yesil", hazir: true };
  }

  const durumlar = new Map(satirlar.map((s) => [s.id, durum(s)]));
  const hazirlar = satirlar.filter((s) => durumlar.get(s.id)?.hazir);
  const okunuyor = satirlar.some((s) => durumlar.get(s.id)?.okunuyor);

  const sor = (s: Soru) =>
    new Promise<boolean>((r) => {
      coz.current = r;
      setSoru(s);
    });
  function yanitla(evet: boolean) {
    setSoru(null);
    coz.current?.(evet);
    coz.current = null;
  }

  async function gonder(s: Satir, o: Onizleme, onay: boolean): Promise<Sonuc> {
    const ft = fiyatTipi(s.t);
    if (ft) {
      const g = girdiler.get(s.id);
      const r = await fiyatYukle(ft, {
        dosya: s.dosya,
        senaryo: senaryoId,
        tarih: g?.tarih ?? bugun,
        neden: g?.neden ?? "",
        onay,
        sorunluOnay: sorunluOnaylari[s.id] === true,
      });
      return { durum: "yuklendi", metin: r.metin, ozet: null, uyarilar: r.uyarilar };
    }
    if (s.t.yukleme?.tip === "smm_recete") {
      const r = await receteYukle({ dosya: s.dosya, onay, sorunluOnay: sorunluOnaylari[s.id] === true });
      return { durum: "yuklendi", metin: `${r.urun_sayisi} ürün, ${r.satir_sayisi} satır`, ozet: receteOzeti(r) };
    }
    const v = await veriYukle({
      kaynak: s.t.yukleme?.kaynak ?? "",
      dosya: s.dosya,
      onay,
      masrafDahil: o.veri?.masraf_secimi_gerekli ? (masraflar[s.id] ?? true) : null,
      sorunluOnay: sorunluOnaylari[s.id] === true,
    });
    const ozet = v.yukleme ?? null;
    return { durum: "yuklendi", metin: ozet ? `${ozet.yeni} yeni, ${ozet.degisen} değişen, ${ozet.ayni} aynı` : "", ozet };
  }

  /** Hazır dosyaları SIRAYLA yükler; birinin hatası diğerlerini durdurmaz. Satır kaybı (409) ve elle satır silme için dosya dosya sorar. */
  async function hepsiniYukle() {
    const sira = hazirlar.map((s) => ({ s, o: gecerliOnizleme(s) }));
    setOnayAcik(false);
    setCalisiyor(true);
    for (const { s, o } of sira) {
      if (!o) continue;
      const yaz = (sonuc: Sonuc) => setSonuclar((m) => ({ ...m, [s.id]: sonuc }));
      yaz({ durum: "yukleniyor" });
      try {
        // Elle satır sayısı önizleme anındaki değildir, ŞİMDİKİ değerdir: dosya bırakıldıktan sonra başka ekranda elle satır
        // eklenmiş olabilir (önizleme sayfaya dönüşte yenilenmez). Yüklemeden hemen önce yeniden sorulur.
        const elle = o.veri ? ((await veriOnizle({ kaynak: s.t.yukleme?.kaynak ?? "", dosya: s.dosya })).elle_silinecek ?? 0) : 0;
        if (elle > 0 && !(await sor({ tur: "elle", dosya: s.dosya.name, ad: s.t.ekran_adi ?? s.t.ad ?? "", adet: elle }))) {
          yaz({ durum: "vazgecildi" });
          continue;
        }
        try {
          yaz(await gonder(s, o, false));
        } catch (e) {
          const kayip = satirKaybi(e);
          if (!kayip) throw e;
          if (await sor({ tur: "kayip", dosya: s.dosya.name, kayip })) yaz(await gonder(s, o, true));
          else yaz({ durum: "vazgecildi" });
        }
      } catch (e) {
        yaz({ durum: "hata", mesaj: hataMetni(e), satirHatalari: satirHatalari(e) });
      }
    }
    setCalisiyor(false);
  }

  const yuklenenSayisi = satirlar.filter((s) => yuklendi(s.id)).length;
  const eslemeSatiri = satirlar.find((s) => s.id === eslemeId) ?? null;

  return (
    <section className="flex flex-col gap-5">
      <SayfaBasligi
        baslik="Dosya Yükle"
        altBaslik="Aylık Excel'leri birlikte bırakın. Uygulama her dosyayı içeriğinden tanır, nereye gideceğini gösterir ve önizler; siz onaylayınca yükler."
        eylemler={
          secim.liste.length > 0 || (calismaIsteyenVar && senaryolar.length > 0) ? (
            <fieldset disabled={calisiyor} className="contents">
              {secim.liste.length > 0 && <DonemSecici secim={{ ...secim, donemId }} />}
              {calismaIsteyenVar && senaryolar.length > 0 && (
                <label className="flex items-center gap-2 text-sm">
                  <span className="text-muted-foreground">Çalışma</span>
                  <select
                    aria-label="Çalışma"
                    className={cn(SECIM_SINIFI, "max-w-72 truncate")}
                    value={senaryoId ?? ""}
                    onChange={(e) => calismaSec(Number(e.target.value))}
                  >
                    {senaryolar.map((x) => (
                      <option key={x.id} value={x.id}>
                        {senaryoEtiketi(x)}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </fieldset>
          ) : undefined
        }
      />
      {/* Maliyet Muhasebesi'ne yazamayan rol (satın alma) Fiyat Çalışması alanından açtıysa malzeme alanının kilidini kullanır. */}
      {smmYazabilir || smmAlani ? (
        <SmmDuzenlemeKilidi donemKilitli={donemKilitli && donemIsteyenVar} />
      ) : (
        <DuzenlemeKilidi senaryosuz alan="malzeme" />
      )}
      {hataMetniVarsa(secim.donemler.error) && (
        <p role="alert" className="text-sm text-destructive">
          Dönemler okunamadı: {hataMetniVarsa(secim.donemler.error)}
        </p>
      )}
      {secim.bos && (
        <p className="flex flex-wrap items-center gap-2 rounded-xl bg-kart-sari px-4 py-3 text-sm">
          <TriangleAlert className="size-4 text-amber-700" aria-hidden />
          <span>
            Henüz dönem yok. Aylık dosyaları (alım, satış, sayım…) yüklemek için önce dönem açın:{" "}
            <Link to="/smm" className={BAGLANTI}>
              Dönemler
            </Link>
            . Reçete dosyaları dönemsiz de yüklenir.
          </span>
        </p>
      )}

      <div
        role="group"
        aria-label="Dosya bırakma alanı"
        onDragOver={(e) => {
          e.preventDefault();
          setUzerinde(true);
        }}
        onDragLeave={() => setUzerinde(false)}
        onDrop={birak}
        className={cn(
          "flex flex-col items-center gap-2 rounded-2xl border-2 border-dashed bg-card px-5 py-8 text-center transition-colors",
          uzerinde && "border-primary bg-kart-yesil",
        )}
      >
        <span className="flex size-10 items-center justify-center rounded-xl bg-kart-yesil text-primary" aria-hidden>
          <Upload className="size-5" />
        </span>
        <p className="font-medium">Excel dosyalarını buraya bırakın</p>
        <p className="text-sm text-muted-foreground">
          Birden çok dosyayı birlikte bırakabilirsiniz (.xlsx, en çok {EN_COK_DOSYA}). Bu adımda hiçbir şey yazılmaz.
        </p>
        <input
          ref={girdi}
          type="file"
          multiple
          accept=".xlsx"
          aria-label="Excel dosyaları"
          className="sr-only"
          tabIndex={-1}
          disabled={tani.isPending || calisiyor}
          onChange={(e) => {
            dosyalariEkle(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
        <Button type="button" variant="outline" disabled={tani.isPending || calisiyor} onClick={() => girdi.current?.click()}>
          {tani.isPending ? "Dosyalar tanınıyor…" : "Dosya seç"}
        </Button>
        {tani.isPending && (
          <p role="status" className="text-sm text-muted-foreground">
            Dosyalar okunuyor; büyük dosyalarda biraz sürebilir.
          </p>
        )}
      </div>
      {(girdiHatasi ?? hataMetniVarsa(tani.error)) && (
        <p role="alert" className="text-sm text-destructive">
          {girdiHatasi ?? hataMetniVarsa(tani.error)}
        </p>
      )}

      {satirlar.length === 0 ? (
        !tani.isPending && (
          <p className="rounded-2xl border border-dashed bg-card p-5 text-sm text-muted-foreground">
            Henüz dosya bırakılmadı. Canias raporlarını (Alımlar, Satış Raporu, Stok Raporu, ürün ağacı) ve şablonları olduğu gibi
            bırakabilirsiniz.
          </p>
        )
      ) : (
        <>
          {cakismaVar && (
            <p role="alert" className="flex flex-wrap items-center gap-2 rounded-xl bg-destructive/10 px-4 py-3 text-sm text-destructive">
              <TriangleAlert className="size-4" aria-hidden />
              Aynı yere iki dosya var; birini çıkarın. Çıkarılana kadar yükleme yapılmaz.
            </p>
          )}
          {nedenIsteyenVar && (
            <div className="flex flex-col gap-1 rounded-2xl border bg-card p-4 shadow-xs">
              <label htmlFor={`${kimlik}-neden`} className="text-sm font-medium">
                Değişiklik nedeni
              </label>
              <Girdi
                id={`${kimlik}-neden`}
                className="max-w-xl"
                value={ortakNeden}
                maxLength={300}
                disabled={calisiyor}
                placeholder="Örn. Aralık ayı fiyat güncellemesi"
                aria-describedby={`${kimlik}-neden-aciklama`}
                onChange={(e) => setOrtakNeden(e.target.value)}
              />
              <p id={`${kimlik}-neden-aciklama`} className="text-xs text-muted-foreground">
                Bir kez yazın: neden isteyen tüm dosyalara uygulanır ve Değişiklik Günlüğü'ne yazılır. Dosyanın satırında ayrıca
                değiştirebilirsiniz.
              </p>
            </div>
          )}
          <ul aria-label="Bırakılan dosyalar" className="flex flex-col gap-3">
            {satirlar.map((s) => {
              const d = durumlar.get(s.id)!;
              const t = s.t;
              const o = gecerliOnizleme(s);
              const sonuc = sonuclar[s.id];
              const ft = fiyatTipi(t);
              const ozet = o?.fiyat ? o.fiyat.ozet : o?.recete ? receteOzeti(o.recete) : (o?.veri ?? null);
              const uyarilar = ozet?.uyarilar ?? [];
              const engel = o?.fiyat?.engelleyen ?? 0;
              const bekliyor = Boolean(t.yukleme) && !yuklendi(s.id);
              const yol = ekranYolu(t.ekran, donemId);
              const gorunur = sonucEkrani(t, donemId);
              const hedefAdi = gorunur?.ad ?? t.ekran_adi;
              const hedefYolu = gorunur?.yol ?? yol;
              return (
                <li key={s.id} aria-label={s.dosya.name} className="flex flex-col gap-3 rounded-2xl border bg-card p-4 shadow-xs">
                  <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
                    <FileSpreadsheet className="mt-0.5 size-5 shrink-0 text-muted-foreground" aria-hidden />
                    <span className="min-w-48 flex-1 font-medium [overflow-wrap:anywhere]">{s.dosya.name}</span>
                    {kayitliEslemeyle(t) && <Rozet ton="gri">kayıtlı eşleme</Rozet>}
                    <Rozet ton={d.ton}>{d.etiket}</Rozet>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label={`Listeden çıkar — ${s.dosya.name}`}
                      disabled={calisiyor}
                      onClick={() => cikar(s.id)}
                    >
                      <X className="size-3.5" aria-hidden /> Çıkar
                    </Button>
                  </div>

                  {t.taninan ? (
                    <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
                      <div className="flex flex-col">
                        <dt className="text-xs text-muted-foreground">Ne olarak tanındı</dt>
                        <dd>{t.ad ?? "—"}</dd>
                      </div>
                      <div className="flex flex-col">
                        <dt className="text-xs text-muted-foreground">{gorunur ? "Veri nereye yazılacak" : "Nereye gidecek"}</dt>
                        <dd>
                          {hedefAdi ?? "—"}
                          {donemGerekir(s) && secili && <span className="text-muted-foreground"> · {secili.ad}</span>}
                          {calismaGerekir(s) && calismaAdi && <span className="text-muted-foreground"> · {calismaAdi}</span>}
                          {hedefYolu && (
                            <>
                              {" · "}
                              <Link
                                to={hedefYolu}
                                target="_blank"
                                rel="noreferrer"
                                aria-label={`Ekranı aç: ${hedefAdi ?? t.ad ?? ""}`}
                                className={BAGLANTI}
                              >
                                Ekranı aç
                              </Link>
                            </>
                          )}
                        </dd>
                      </div>
                    </dl>
                  ) : (
                    <div className="flex flex-col gap-1 text-sm">
                      {eslemeSonrasi[s.id] && <p className="font-medium">Eşleme kaydedildi ancak dosya yine tanınmadı:</p>}
                      <p>{t.neden ?? "Bu dosya biçimi henüz tanınmıyor."}</p>
                      {t.sayfalar.length > 0 && (
                        <p className="text-muted-foreground">
                          Görülen sayfalar: <span className="text-foreground">{t.sayfalar.join(", ")}</span>
                        </p>
                      )}
                      {t.basliklar.length > 0 && (
                        <p className="text-muted-foreground">
                          Görülen başlıklar: <span className="text-foreground">{t.basliklar.join(", ")}</span>
                        </p>
                      )}
                      {t.eslenebilir && (
                        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            aria-label={`Sütunları eşle — ${s.dosya.name}`}
                            disabled={calisiyor}
                            onClick={() => setEslemeId(s.id)}
                          >
                            <Columns3 className="size-3.5" aria-hidden /> Sütunları eşle
                          </Button>
                          <span className="text-muted-foreground">
                            Dosyanın ne olduğunu ve hangi sütunun ne anlama geldiğini siz söyleyebilirsiniz
                            {smmYazabilir ? "." : ` (${ESLEME_YETKI_METNI.toLocaleLowerCase("tr")}).`}
                          </span>
                        </div>
                      )}
                    </div>
                  )}

                  {/* tahmin tanımada (ad benzerliği / içerik) ya da önizlemede (konumdan okuma) ortaya çıkar; ikisinde de onay aynı penceredendir */}
                  {t.taninan && (t.tahminli || (ozet?.tahminli === true && Boolean(t.okuyucu))) && sonuclar[s.id]?.durum !== "yuklendi" && (
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        aria-label={`Sütunları onayla — ${s.dosya.name}`}
                        disabled={calisiyor}
                        onClick={() => setEslemeId(s.id)}
                      >
                        <Columns3 className="size-3.5" aria-hidden /> Sütunları onayla
                      </Button>
                      <span className="text-muted-foreground">
                        Bazı sütunlar tahminle tanındı. Bir kez onaylayın; aynı başlıklı dosyalar bir daha sorulmaz
                        {smmYazabilir ? "." : ` (${ESLEME_YETKI_METNI.toLocaleLowerCase("tr")}).`}
                      </span>
                    </div>
                  )}

                  {gorunur && !sonuc && (
                    <p className="text-sm text-muted-foreground">
                      Yükleyince bu dosyadaki veri <b className="text-foreground">{gorunur.ad}</b> ekranında görünür. Yüklemeden önce ve
                      sonra o ekranı açıp karşılaştırabilirsiniz.
                    </p>
                  )}

                  {t.taninan && !t.yukleme && (
                    <p className="text-sm">
                      Bu dosya buradan yüklenmez;{" "}
                      {yol ? (
                        <Link to={yol} target="_blank" rel="noreferrer" className={BAGLANTI}>
                          {t.ekran_adi}
                        </Link>
                      ) : (
                        <b>{t.ekran_adi}</b>
                      )}{" "}
                      ekranından yükleyin.
                    </p>
                  )}

                  {t.notlar.length > 0 && (
                    <ul aria-label="Notlar" className="list-disc rounded-md bg-muted/60 py-2 pr-3 pl-8 text-sm">
                      {t.notlar.map((n, i) => (
                        <li key={i}>{n}</li>
                      ))}
                    </ul>
                  )}

                  {t.secenekler.length > 0 && (
                    <p className="text-sm">
                      Şuraya da yüklenebilir:{" "}
                      {t.secenekler.map((sc, i) => {
                        const scYol = ekranYolu(sc.ekran, donemId);
                        return (
                          <span key={`${sc.ekran}-${i}`}>
                            {i > 0 && " · "}
                            {scYol ? (
                              <Link to={scYol} target="_blank" rel="noreferrer" title={sc.ekran_adi} className={BAGLANTI}>
                                {sc.ad}
                              </Link>
                            ) : (
                              <span title={sc.ekran_adi}>{sc.ad}</span>
                            )}
                          </span>
                        );
                      })}
                    </p>
                  )}

                  {bekliyor && (gerekir(t, "gecerlilik_basi") || gerekir(t, "neden")) && (
                    <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
                      {gerekir(t, "gecerlilik_basi") && (
                        <label className="flex flex-col gap-1 text-sm">
                          <span className="font-medium">Geçerlilik tarihi</span>
                          <Girdi
                            type="date"
                            className="w-44"
                            aria-label={`Geçerlilik tarihi — ${s.dosya.name}`}
                            aria-invalid={tarihEksik(s)}
                            disabled={calisiyor}
                            value={tarihler[s.id] ?? bugun}
                            onChange={(e) => setTarihler((m) => ({ ...m, [s.id]: e.target.value }))}
                          />
                          {tarihEksik(s) && <span className="text-destructive">Geçerlilik tarihini seçin.</span>}
                        </label>
                      )}
                      {gerekir(t, "neden") && (
                        <label className="flex min-w-64 flex-1 flex-col gap-1 text-sm">
                          <span className="font-medium">Değişiklik nedeni (bu dosya)</span>
                          <Girdi
                            className="max-w-xl"
                            aria-label={`Değişiklik nedeni — ${s.dosya.name}`}
                            aria-invalid={nedenEksik(s)}
                            maxLength={300}
                            disabled={calisiyor}
                            value={nedenler[s.id] ?? ortakNeden}
                            onChange={(e) => setNedenler((m) => ({ ...m, [s.id]: e.target.value }))}
                          />
                          {nedenEksik(s) && (
                            <span className="text-destructive">Değişiklik nedenini yazın (buraya ya da sayfanın üstündeki alana).</span>
                          )}
                        </label>
                      )}
                    </div>
                  )}
                  {bekliyor && !yetkili(s) && <p className="text-sm">Bu dosyayı yüklemek için rolünüzün yetkisi yok.</p>}
                  {bekliyor && calismaGerekir(s) && senaryoId === null && (
                    <p className="text-sm">
                      Önce bir çalışma açın: bu dosya bir Fiyat Çalışması'na yüklenir.{" "}
                      <Link to="/genel-bakis" className={BAGLANTI}>
                        Genel Bakış
                      </Link>
                    </p>
                  )}
                  {bekliyor && calismaGerekir(s) && calismaKilitli && (
                    <p className="text-sm text-destructive">
                      {calismaAdi} kilitli (onaylı); bu çalışmaya yüklenemez. Başka bir çalışma seçin.
                    </p>
                  )}
                  {bekliyor && ft === "liste_fiyatlari" && calismaAdi && (
                    <p className="text-sm text-muted-foreground">Satırlara seçili çalışmanın bugünkü bölenleri yazılır: {calismaAdi}.</p>
                  )}
                  {cakisir(s) && (
                    <p className="text-sm text-destructive">Aynı yere iki dosya var; birini çıkarın. İkisi de yüklenmeyecek.</p>
                  )}
                  {t.yukleme && donemGerekir(s) && donemId === null && !yuklendi(s.id) && (
                    <p className="text-sm">
                      Önce dönem açın: bu dosya bir aya yüklenir.{" "}
                      <Link to="/smm" className={BAGLANTI}>
                        Dönemler
                      </Link>
                    </p>
                  )}
                  {t.yukleme && donemGerekir(s) && donemKilitli && !yuklendi(s.id) && (
                    <p className="text-sm text-destructive">
                      {secili?.ad} kapatıldı; bu döneme yüklenemez. Başka bir dönem seçin ya da dönemin kilidini açın.
                    </p>
                  )}
                  {o?.hata && !yuklendi(s.id) && (
                    <p role="alert" className="text-sm text-destructive">
                      {o.hata}
                    </p>
                  )}

                  {ozet && !yuklendi(s.id) && (
                    <>
                      {uyarilar.length > 0 && (
                        <ul
                          aria-label="Uyarılar"
                          className="list-disc rounded-md bg-amber-50 py-2 pr-3 pl-8 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                        >
                          {uyarilar.map((u, i) => (
                            <li key={i}>{u}</li>
                          ))}
                        </ul>
                      )}
                      {o?.fiyat && o.fiyat.notlar.length > 0 && (
                        <ul aria-label="Önizleme notları" className="list-disc rounded-md border border-dashed py-2 pr-3 pl-8 text-sm">
                          {o.fiyat.notlar.map((n, i) => (
                            <li key={i}>{n}</li>
                          ))}
                        </ul>
                      )}
                      {engel > 0 && (
                        <p role="alert" className="text-sm text-destructive">
                          Dosyada {engel} hatalı satır var. Tek hatalı satırda dosyanın tamamı reddedilir; satırları düzeltip dosyayı
                          yeniden bırakın. Hatalı satırlar aşağıdaki önizlemede.
                        </p>
                      )}
                      {o?.recete?.kapsam === "kismi" && (
                        <p className="rounded-md border border-dashed px-3 py-2 text-sm">
                          Yalnız dosyadaki {o.recete.urun_sayisi} ürün güncellenecek; diğer reçetelere dokunulmaz.
                        </p>
                      )}
                      {o?.veri?.masraf_secimi_gerekli && (
                        <MasrafSecimi
                          ad={`masraf_dahil_${s.id}`}
                          secim={masraflar[s.id] ?? true}
                          dahilSecilebilir={o.veri.masraf_dahil_secilebilir}
                          tutar={o.veri.masraf_tutari ?? null}
                          onSec={(x) => setMasraflar((m) => ({ ...m, [s.id]: x }))}
                        />
                      )}
                      {ozet.mutabakat && <MutabakatSatiri mutabakat={ozet.mutabakat} okunmayan={ozet.okunmayan_sutunlar ?? []} />}
                      <details open={engel > 0} className="rounded-xl border border-dashed bg-muted/30 px-3 py-2">
                        <summary className="cursor-pointer text-sm font-medium text-primary">
                          Önizleme ayrıntısı
                          <span className="ml-2 font-normal text-muted-foreground">
                            {o?.fiyat
                              ? o.fiyat.ayrinti
                              : o?.recete
                                ? `${o.recete.urun_sayisi} ürün, ${o.recete.satir_sayisi} satır; mevcut ${o.recete.mevcut_urun} ürün`
                                : o?.veri
                                  ? `${o.veri.bicim_ad ? `${o.veri.bicim_ad}. ` : ""}Dosyada ${o.veri.dosyadaki} kayıt; dönemde şu an ${o.veri.mevcut}`
                                  : ""}
                          </span>
                        </summary>
                        <div className="mt-3 flex flex-col gap-2">
                          <p className="text-sm font-medium">Önizleme — henüz hiçbir şey yazılmadı.</p>
                          <YuklemeOzetiKutusu
                            ozet={{ ...ozet, uyarilar: [], mutabakat: null }}
                            baslik={`${s.dosya.name} — sorunlu satırlar`}
                          />
                        </div>
                      </details>
                      {o && sorunluOnayGerekir(s) && ozet.sorunlu.length > 0 && (
                        <label className="flex items-start gap-2 rounded-md border border-red-600/40 px-3 py-2 text-sm">
                          <input
                            type="checkbox"
                            className="mt-0.5 size-4"
                            checked={sorunluOnaylari[s.id] === true}
                            disabled={calisiyor}
                            onChange={(e) => setSorunluOnaylari((m) => ({ ...m, [s.id]: e.target.checked }))}
                          />
                          <span>
                            <b>Bu {ozet.sorunlu.length} satır olmadan yükle.</b> Bu satırlar okunamadı; işaretlerseniz yazılmazlar ve veri
                            eksik girer (satırlar yukarıdaki önizleme ayrıntısında). En güvenlisi dosyayı düzeltip yeniden bırakmaktır.
                            Onayınız değişiklik günlüğüne yazılır.
                          </span>
                        </label>
                      )}
                    </>
                  )}

                  {sonuc?.durum === "yuklendi" && (
                    <div role="status" className="flex flex-col gap-2 text-sm">
                      <p className="flex flex-wrap items-center gap-2">
                        <CircleCheck className="size-4 text-green-700 dark:text-green-400" aria-hidden />
                        <span>
                          Yüklendi{sonuc.metin ? `: ${sonuc.metin}` : ""}.
                          {sonuc.ozet && sonuc.ozet.sorunlu.length > 0 && <b> {sonuc.ozet.sorunlu.length} sorunlu satır yazılmadı.</b>}{" "}
                          Yanlış yüklediyseniz ilgili ekrandaki "Geri al" ile geri alabilirsiniz.
                        </span>
                      </p>
                      {gorunur && (
                        <p>
                          Sonucu görmek için:{" "}
                          <Link to={gorunur.yol} target="_blank" rel="noreferrer" className={BAGLANTI}>
                            {gorunur.ad} ekranını aç
                          </Link>
                        </p>
                      )}
                      {sonuc.ozet?.mutabakat && <MutabakatSatiri mutabakat={sonuc.ozet.mutabakat} yuklendi />}
                      {sonuc.ozet && (sonuc.ozet.sorunlu.length > 0 || sonuc.ozet.uyarilar.length > 0) && (
                        <YuklemeOzetiKutusu ozet={{ ...sonuc.ozet, mutabakat: null }} baslik={`${s.dosya.name} — yazılmayan satırlar`} />
                      )}
                      {(sonuc.uyarilar ?? []).length > 0 && (
                        <ul
                          aria-label="Yükleme uyarıları"
                          className="list-disc rounded-md bg-amber-50 py-2 pr-3 pl-8 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                        >
                          {(sonuc.uyarilar ?? []).map((u, i) => (
                            <li key={i}>{u}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                  {sonuc?.durum === "hata" && (
                    <div role="alert" className="flex flex-col gap-1 text-sm text-destructive">
                      <p>Yüklenemedi: {sonuc.mesaj}</p>
                      {(sonuc.satirHatalari ?? []).length > 0 && (
                        <>
                          <p className="font-medium">Dosyada hatalı satırlar var; hiçbir satır yazılmadı.</p>
                          <ul aria-label="Hatalı satırlar" className="max-h-48 list-disc overflow-auto pl-5">
                            {(sonuc.satirHatalari ?? []).map((h, i) => (
                              <li key={`${h.satir_no}-${i}`}>
                                Satır {h.satir_no}: {h.mesaj}
                              </li>
                            ))}
                          </ul>
                        </>
                      )}
                    </div>
                  )}
                  {sonuc?.durum === "vazgecildi" && (
                    <p role="status" className="text-sm text-muted-foreground">
                      Onay verilmedi; bu dosya yüklenmedi.
                    </p>
                  )}
                </li>
              );
            })}
          </ul>

          <div className="flex flex-wrap items-center justify-end gap-3">
            <span role="status" className="text-sm text-muted-foreground">
              {satirlar.length} dosya · {hazirlar.length} yüklenmeye hazır
              {yuklenenSayisi > 0 && ` · ${yuklenenSayisi} yüklendi`}
            </span>
            <Button
              type="button"
              variant="outline"
              disabled={calisiyor}
              title="Listeyi boşaltır; yüklenmiş verilere dokunmaz"
              onClick={listeyiTemizle}
            >
              Listeyi temizle
            </Button>
            <Button
              type="button"
              disabled={yazmaKilitli || calisiyor || okunuyor || cakismaVar || hazirlar.length === 0}
              title={kilitNedeni ?? (cakismaVar ? "Aynı yere iki dosya var" : undefined)}
              onClick={() => setOnayAcik(true)}
            >
              <Upload className="size-4" aria-hidden />
              {calisiyor ? "Yükleniyor…" : `Hepsini yükle (${hazirlar.length})`}
            </Button>
          </div>
        </>
      )}

      <KayitliEslemeler silebilir={smmYazabilir} />

      {eslemeSatiri && (
        <SutunEslemeDiyalogu
          key={eslemeSatiri.id}
          dosya={eslemeSatiri.dosya}
          okuyucu={eslemeSatiri.t.okuyucu}
          kaydedebilir={smmYazabilir}
          onKaydedildi={() => eslemeKaydedildi(eslemeSatiri)}
          onKapat={() => setEslemeId(null)}
        />
      )}
      {onayAcik && !yazmaKilitli && (
        <OnayDiyalogu
          baslik={`${hazirlar.length} dosya yüklensin mi?`}
          onayMetni="Evet, yükle"
          onOnayla={() => void hepsiniYukle()}
          onVazgec={() => setOnayAcik(false)}
        >
          <ul className="flex flex-col gap-1">
            {hazirlar.map((s) => (
              <li key={s.id}>
                <b className="break-all">{s.dosya.name}</b> → {s.t.ekran_adi}
                {donemGerekir(s) && secili ? ` · ${secili.ad}` : ""}
                {calismaGerekir(s) && calismaAdi ? ` · ${calismaAdi}` : ""}
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground">
            Dosyalar sırayla yüklenir. Aylık kaynaklar o kaynağın dönemdeki verisinin yerine geçer; ürün ağacı raporu yalnız dosyadaki
            ürünleri günceller (ayrıntı dosyanın önizlemesinde). Son yükleme, ilgili ekrandaki "Geri al" ile geri alınabilir.
          </p>
          {fiyatDosyasiVar && (
            <p className="text-muted-foreground">
              Fiyat Çalışması dosyaları seçili çalışmaya yazılır ve yazdığınız nedenle Değişiklik Günlüğü'ne kaydedilir; satış geçmişi
              mevcut kayıtlara eklenir (aynı satırlar atlanır).
            </p>
          )}
        </OnayDiyalogu>
      )}
      {soru?.tur === "kayip" && (
        <SatirKaybiOnayi kayip={soru.kayip} dosyaAdi={soru.dosya} onOnayla={() => yanitla(true)} onVazgec={() => yanitla(false)} />
      )}
      {soru?.tur === "elle" && (
        <OnayDiyalogu
          baslik={`${soru.adet} elle satır silinecek. Emin misiniz?`}
          onayMetni="Yükle ve elle satırları sil"
          onOnayla={() => yanitla(true)}
          onVazgec={() => yanitla(false)}
        >
          <p>
            Dosya: <b>{soru.dosya}</b> ({soru.ad})
          </p>
          <p>
            Yükleme bu veriyi dosyadakilerle baştan yazar; elle girdiğiniz ya da düzelttiğiniz satırlar kaybolur (eski değerler günlükte
            kalır).
          </p>
        </OnayDiyalogu>
      )}
    </section>
  );
}
