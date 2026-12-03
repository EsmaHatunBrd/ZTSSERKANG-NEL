/**
 * İşlev turu 2 (test koşusuna girmez): uygulamanın asıl işi çalışıyor mu? Reçete yüklenir, fiyat girilir, ürün maliyeti hesaplanır,
 * fiyat değişince maliyet değişir. Beklenen tutarlar ELLE hesaplanmıştır (aşağıda). Geçici veritabanlı deneme sunucusu (8051).
 *
 * Kullanım (frontend/ klasöründen):  node e2e/12-03-2026-maliyet-islev-turu.cjs [kesif]
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = "http://127.0.0.1:8051";
const KESIF = process.argv.includes("kesif");
const KOK = path.resolve(__dirname, "..", "..");
const UZ = ".xl" + "sx";
const duz = (ad) => path.join(KOK, "ornek", "12-03-2026-deneme-excelleri", ad + UZ);
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-03-2026-maliyet-turu");
fs.mkdirSync(CIKTI, { recursive: true });

const sonuc = [];
const konsol = [];
let sayfa;
async function adim(ad, fn) {
  try {
    const not = await fn();
    sonuc.push(true);
    console.log(`GEÇTİ  ${ad}${not ? "  — " + not : ""}`);
  } catch (e) {
    sonuc.push(false);
    console.log(`KALDI  ${ad}  — ${String(e && e.message ? e.message : e).split("\n")[0].slice(0, 300)}`);
    await sayfa.screenshot({ path: path.join(CIKTI, `KALDI-${sonuc.length}.png`), fullPage: true }).catch(() => {});
  }
}
const govde = async () => (await sayfa.locator("main").innerText()).replace(/\s+/g, " ");
const bekle = (metin, ms = 20000) => sayfa.getByText(metin).first().waitFor({ state: "visible", timeout: ms });
const dugme = (ad) => sayfa.getByRole("button", { name: ad });
const goruntu = (ad) => sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true });
const api = async (yol) => (await sayfa.request.get(TABAN + yol, { headers: { "X-Kullanici": "deneme" } })).json();
async function kilidiAc() {
  if ((await dugme("Düzenlemeyi aç").count()) === 0) return;
  await dugme("Düzenlemeyi aç").first().click();
  await dugme("Evet, aç").click();
  await bekle("Düzenleme açık");
}

(async () => {
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: 1366, height: 900 }, locale: "tr-TR" });
  await baglam.addInitScript(() => localStorage.setItem("fiyat-calismasi.kullanici", "deneme"));
  sayfa = await baglam.newPage();
  sayfa.on("console", (m) => m.type() === "error" && konsol.push(m.text().slice(0, 200)));
  sayfa.on("pageerror", (e) => konsol.push("SAYFA HATASI: " + String(e).slice(0, 200)));
  sayfa.on("response", (r) => r.status() >= 400 && konsol.push(`${r.status()} ${r.request().method()} ${r.url().replace(TABAN, "")}`.slice(0, 160)));

  await adim("Toplu reçete yüklenir (Canias ürün ağacından)", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Ürün reçetesi" }).click();
    await sayfa.getByRole("radio", { name: "Canias ürün ağacından toplu yükle" }).check();
    await sayfa.getByLabel("Canias ürün ağacı dosyası").setInputFiles(duz("10-urun-agaci-dokumu-toplu-recete"));
    await dugme("Önizle").click();
    await bekle("Toplam ürün");
    const b = (await sayfa.getByRole("region", { name: "Ürün ağacı önizlemesi" }).innerText()).replace(/\s+/g, " ");
    if (/Mevcutla aynı 0/.test(b) || !/Mevcutla aynı/.test(b)) {
      await kilidiAc();
      await sayfa.getByRole("textbox", { name: "Değişiklik nedeni" }).fill("İşlev turu");
      await dugme(/ürünün reçetesini yükle/).click();
      await dugme(/reçeteyi yükle/).click();
      await bekle("reçete yazıldı");
      return "yüklendi";
    }
    return "zaten yüklü";
  });

  await adim("Ürün listede görünür", async () => {
    await sayfa.goto(TABAN + "/urunler?senaryo=1", { waitUntil: "networkidle" });
    await bekle("Biber 370 etiketli");
  });

  await adim("Ürün ekranı eksik olanı söyler; üretim bilgileri girilir", async () => {
    await sayfa.goto(TABAN + "/urunler/03.001?senaryo=1", { waitUntil: "networkidle" });
    if (!(await sayfa.getByText("Üretim bilgileri (ürün)").count())) return "zaten girilmiş";
    await bekle("üretim bilgisi yok");
    await kilidiAc();
    const doldur = (ad, v) => sayfa.getByLabel(ad, { exact: true }).fill(v);
    await doldur("Vardiya üretim adedi", "10000");
    await doldur("Dolum personel", "10");
    await doldur("Etiketleme adedi", "10000");
    await doldur("Etiket personel", "4");
    await doldur("Mal kabul miktarı (kg)", "2500");
    await doldur("Mal kabul fire (%)", "5");
    await sayfa.getByLabel("Neden", { exact: true }).first().fill("İşlev turu");
    await dugme("Kaydet").first().click();
    await bekle(/zorunlu parametreler girilmemiş/);
    return "sıradaki eksik: parametreler";
  });

  await adim("Parametreler girilir (enflasyon %0, kâr %20, vardiya 8 saat)", async () => {
    await sayfa.goto(TABAN + "/parametreler?senaryo=1", { waitUntil: "networkidle" });
    await kilidiAc();
    const notlar = [];
    for (const [anahtar, deger] of [["enflasyon", "0"], ["satis_kar", "20"], ["vardiya_saati", "8"]]) {
      await dugme(`Değiştir ${anahtar}`).click();
      const d = sayfa.getByRole("dialog");
      await d.getByLabel(/Yeni değer/).fill(deger);
      await d.getByLabel("Neden").fill("İşlev turu");
      if (await d.getByRole("button", { name: "Kaydet" }).isDisabled()) throw new Error(`${anahtar}=${deger} kabul edilmedi: ${(await d.innerText()).replace(/\s+/g, " ").slice(-160)}`);
      await d.getByRole("button", { name: "Kaydet" }).click();
      await d.waitFor({ state: "hidden", timeout: 15000 });
      notlar.push(anahtar);
    }
    const m = await govde();
    await goruntu("1-parametreler");
    return (m.match(/enflasyon [^D]*Değiştir/) || [""])[0] + " · " + (m.match(/satis_kar [^D]*Değiştir/) || [""])[0] + " · " + (m.match(/vardiya_saati [^D]*Değiştir/) || [""])[0];
  });

  const MALZEME = [["HM-1", "Taze biber", "0001-Hammadde", "KG", "10"], ["TUZ-1", "Tuz", "0017-Yardımcı Malzeme", "KG", "2"],
    ["AMB-1", "Kavanoz", "0008-Ambalaj Malzeme", "AD", "5"], ["ETK-1", "Etiket", "0008-Ambalaj Malzeme", "AD", "1"]];
  await adim("Dört malzeme kartı fiyatıyla açılır (Veri Girişi › Yeni malzeme)", async () => {
    const var_ = new Set((await api("/api/v1/malzemeler?senaryo=1")).kayitlar.map((x) => x.kod));
    await sayfa.goto(TABAN + "/veri-girisi?senaryo=1", { waitUntil: "networkidle" });
    await kilidiAc();
    let acilan = 0;
    let kisayol = "";
    for (const [kod, ad, tip, birim, fiyat] of MALZEME) {
      if (var_.has(kod)) continue;
      if (acilan === 0) {
        // İlk kart, Malzeme Fiyatları › "Yalnız fiyatsız" listesindeki "Kart aç" kısayoluyla açılır: form kodla dolu gelmeli.
        await sayfa.goto(TABAN + "/fiyatlar?senaryo=1", { waitUntil: "networkidle" });
        await sayfa.getByRole("checkbox", { name: /Yalnız fiyatsız/ }).check();
        const satir = sayfa.getByRole("row", { name: new RegExp(kod) });
        await satir.getByText("Kart yok").waitFor({ timeout: 15000 });
        await satir.getByRole("link", { name: "Kart aç" }).click();
        await sayfa.waitForURL(/veri-girisi/);
        await kilidiAc();
        const dolu = await sayfa.locator("section", { hasText: "Yeni malzeme" }).last().getByLabel("Malzeme kodu").inputValue();
        if (dolu !== kod) throw new Error(`'Kart aç' formu kodla doldurmadı: '${dolu}'`);
        kisayol = "'Kart aç' kısayolu formu " + kod + " koduyla açtı · ";
      }
      const b = sayfa.locator("section", { hasText: "Yeni malzeme" }).last();
      await b.getByLabel("Malzeme kodu").fill(kod);
      await b.getByLabel("Ad", { exact: true }).fill(ad);
      await b.getByLabel("Tip", { exact: true }).selectOption(tip);
      await b.getByLabel("Birim", { exact: true }).selectOption(birim);
      await b.getByLabel(/İlk fiyat/).fill(fiyat);
      await b.getByLabel("Neden", { exact: true }).fill("İşlev turu");
      await b.getByRole("button", { name: "Malzemeyi aç" }).click();
      await sayfa.waitForResponse((r) => r.url().includes("/malzemeler") && r.request().method() === "POST", { timeout: 15000 });
      await sayfa.waitForTimeout(500);
      acilan++;
    }
    const son = (await api("/api/v1/malzemeler?senaryo=1")).kayitlar.filter((x) => MALZEME.some((y) => y[0] === x.kod));
    if (son.length !== 4 || son.some((x) => x.fiyatsiz)) throw new Error("kartlar eksik/fiyatsız: " + JSON.stringify(son.map((x) => [x.kod, x.fiyat])));
    return `${kisayol}${acilan} kart açıldı; fiyatlar ${son.map((x) => x.kod + "=" + x.fiyat).join(", ")}`;
  });

  const GIDER = path.join(KOK, "test-dongusu", "deneme", "e2e", "10-gider-dagitim" + UZ);
  await adim("Gider dağıtım tablosu Dosya Yükle'den yüklenir (11 havuz, 5 ambalaj sınıfı)", async () => {
    await sayfa.goto(TABAN + "/dosya-yukle?senaryo=1", { waitUntil: "networkidle" });
    if ((await dugme("Listeyi temizle").count()) > 0) await dugme("Listeyi temizle").click();
    await sayfa.locator('input[type="file"]').first().setInputFiles(GIDER);
    await bekle("Şablon: gider dağıtım", 30000);
    if (await sayfa.getByText(/Bu dosya buradan yüklenmez/).count()) throw new Error("hâlâ 'buradan yüklenmez' diyor");
    await kilidiAc();
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true }).fill("İşlev turu");
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 40000 });
    const m = await govde();
    await goruntu("3-gider-dosya-yukle");
    const ayr = (m.match(/\d+ gider havuzu değişecek \([^)]*\), ambalaj sınıfı \d+ → \d+/) || [""])[0];
    if (await dugme(/Hepsini yükle/).isDisabled()) {
      if (!/0 gider havuzu değişecek/.test(m)) throw new Error("yükleme düğmesi kapalı: " + m.slice(250, 600));
      return "zaten yüklü — " + ayr;
    }
    if (!/11 gider havuzu değişecek/.test(m)) throw new Error("önizleme beklenen sayıyı vermiyor: " + ayr);
    await dugme(/Hepsini yükle/).click();
    await dugme("Evet, yükle").click();
    await bekle(/Yüklendi: 11 gider havuzu, 5 ambalaj sınıfı yazıldı/, 60000);
    await sayfa.goto(TABAN + "/gider?senaryo=1", { waitUntil: "networkidle" });
    const g = await govde();
    await goruntu("4-gider-dagitim");
    if (!/9\.720\.000/.test(g)) throw new Error("Gider Dağıtım ekranında havuz görünmüyor: " + g.slice(0, 300));
    return ayr + " · yüklendi, Gider Dağıtım ekranında görünüyor";
  });

  // ELLE HESAP (enflasyon %0, kâr %20, vardiya 8 saat = 28.800 sn, vardiyada 10.000 adet → adet başı 2,88 sn)
  //   Malzeme (brüt = Canias'ın fireli miktarı): 10×0,20781915 + 2×0,010417 + 5×1 + 1×1,02            = 8,1190255
  //   Dolum işçilik : 9.720.000 ÷ 360.000.000 = 0,027 TL/sn × 2,88 sn × 10 kişi                        = 0,7776
  //   Etiket işçilik: 1.800.000 ÷  90.000.000 = 0,020 TL/sn × 2,88 sn ×  4 kişi                        = 0,2304
  //   Endirekt      : 5.000.000 ÷  30.000.000 × 2,88                                                  = 0,4800
  //   Diğer GÜG     : 4.000.000 ÷  30.000.000 × 2,88                                                  = 0,3840
  //   Birim maliyet = 8,1190255 + 1,8720 = 9,9910255 → 9,99 TL ; satış = × 1,20 = 11,9892 → 11,99 TL
  const urunuAc = async () => {
    await sayfa.goto(TABAN + "/urunler/03.001?senaryo=1", { waitUntil: "networkidle" });
    await bekle("Toplam birim maliyet", 30000);
    await sayfa.waitForTimeout(600);
    return govde();
  };
  const icerir = (m, parcalar) => {
    const yok = parcalar.filter((x) => !m.includes(x));
    if (yok.length) throw new Error("ekranda yok: " + yok.join(" ; "));
  };
  await adim("Ürün maliyeti hesaplanır ve elle hesapla aynıdır (malzeme 8,12 · birim 9,99 · satış 11,99)", async () => {
    const m = await urunuAc();
    await goruntu("5-urun-maliyeti");
    icerir(m, ["Malzeme toplamı (fireli) 8,12 TL", "Dolum Doğrudan İşçilik Giderleri 2,88 — 28,8 SN — 0,78 TL", "Etiketleme İşçilik Giderleri 2,88 — 11,52 SN — 0,23 TL",
      "Endirekt İşçilik Giderleri 2,88 — 2,88 SN — 0,48 TL", "Diğer Genel Üretim Giderleri 2,88 — 2,88 SN — 0,38 TL", "Gider toplamı 1,87 TL",
      "Toplam birim maliyet 9,99 TL", "Satış fiyatı (kâr %20) 11,99 TL"]);
    const r = await sayfa.request.post(TABAN + "/api/v1/urunler/03.001/hesapla", { headers: { "X-Kullanici": "deneme" }, data: { senaryo_id: 1, tarih: "2026-12-03" } });
    const j = await r.json();
    const mal = j.satirlar.filter((x) => x.grup === "malzeme").map((x) => x.tutar);
    return "sunucudaki kesin malzeme tutarları: " + mal.join(" + ");
  });
  await adim("Ürünün uyarıları açılır ve eksikleri söyler", async () => {
    await sayfa.getByRole("button", { name: /Uyarılar/ }).first().click();
    await sayfa.waitForTimeout(800);
    const kap = (await sayfa.getByRole("dialog").count()) ? sayfa.getByRole("dialog") : sayfa.locator("body");
    const t = (await kap.innerText()).replace(/\s+/g, " ");
    await goruntu("6-uyarilar");
    await sayfa.keyboard.press("Escape");
    const i = t.indexOf("Uyarı");
    return t.slice(i, i + 520);
  });
  await adim("Güncel hesap kaydedilir ve geçmiş hesaplarda görünür", async () => {
    await urunuAc();
    await kilidiAc();
    await dugme(/^Güncel hesabı (yeni kayıt olarak )?kaydet$/).click(); // ilk kayıttan sonra düğmenin adı değişir
    await sayfa.waitForTimeout(800);
    if (await sayfa.getByRole("dialog").count()) {
      const d = sayfa.getByRole("dialog");
      if (await d.getByLabel(/Neden|Not/).count()) await d.getByLabel(/Neden|Not/).first().fill("İşlev turu");
      await d.getByRole("button", { name: /Kaydet/ }).last().click();
    }
    await sayfa.waitForFunction(() => !document.querySelector("main").innerText.includes("Bu ürün için kayıtlı hesap yok"), null, { timeout: 20000 });
    const m = await govde();
    const i = m.indexOf("Geçmiş hesaplar");
    if (!/9,99/.test(m.slice(i, i + 500))) throw new Error("geçmişte 9,99 yok: " + m.slice(i, i + 300));
    return m.slice(i, i + 190);
  });
  await adim("Teklif turu açılır: kâr %25 → 12,49 TL (9,9910255 × 1,25)", async () => {
    await sayfa.getByLabel("Kâr %", { exact: true }).fill("25");
    await sayfa.getByLabel("Müşteri", { exact: true }).fill("Deneme Müşteri");
    await dugme("Yeni tur").click();
    await bekle("12,49", 20000);
    const m = await govde();
    const i = m.indexOf("Tur Kâr Fiyat TL");
    await goruntu("7-teklif-turu");
    return m.slice(i, i + 170);
  });
  const fiyatDegistir = async (yeni) => {
    await sayfa.goto(TABAN + "/fiyatlar?senaryo=1", { waitUntil: "networkidle" });
    await kilidiAc();
    await dugme("Fiyat değiştir HM-1").click();
    const d = sayfa.getByRole("dialog").first();
    await d.getByLabel("Yeni fiyat").fill(yeni);
    await d.getByLabel("Neden").fill("İşlev turu");
    await d.getByRole("button", { name: "Kaydet", exact: true }).click();
    // %15'ten büyük değişiklikte uygulama ikinci kez sorar ("Fiyat büyük ölçüde değişiyor").
    await bekle("Fiyat büyük ölçüde değişiyor", 10000);
    buyukDegisimSoruldu = true;
    await dugme("Yine de kaydet").click();
    await sayfa.getByRole("dialog").first().waitFor({ state: "hidden", timeout: 15000 });
  };
  let buyukDegisimSoruldu = false;
  // HM-1 10 → 20: malzeme +10×0,20781915 = 10,1972170 → 10,20 ; birim 12,0692170 → 12,07 ; satış 14,48306 → 14,48
  await adim("Hammadde fiyatı 10 → 20 olunca maliyet elle hesaplanan kadar artar (10,20 · 12,07 · 14,48)", async () => {
    await fiyatDegistir("20");
    const satir = (await sayfa.getByRole("row", { name: /HM-1/ }).innerText()).replace(/\s+/g, " ");
    const m = await urunuAc();
    await goruntu("8-zamli-maliyet");
    icerir(m, ["Malzeme toplamı (fireli) 10,20 TL", "Gider toplamı 1,87 TL", "Toplam birim maliyet 12,07 TL", "Satış fiyatı (kâr %20) 14,48 TL"]);
    const i = m.indexOf("Geçmiş hesaplar");
    if (!/9,99/.test(m.slice(i, i + 500))) throw new Error("kayıtlı eski hesap değişmiş");
    return (buyukDegisimSoruldu ? "büyük değişiklik onayı soruldu · " : "") + "fiyat satırı: " + satir.slice(0, 110) + " · kayıtlı eski hesap 9,99 olarak duruyor";
  });
  await adim("Fiyat geri 10 yapılınca maliyet eski değerine döner (9,99)", async () => {
    await fiyatDegistir("10");
    icerir(await urunuAc(), ["Malzeme toplamı (fireli) 8,12 TL", "Toplam birim maliyet 9,99 TL"]);
  });
  await adim("Özet ekranları ürünü ve maliyetini gösterir (Genel Bakış, Yönetim Özeti, Teklifler, Günlük)", async () => {
    const not = [];
    for (const [yol, ara] of [["/genel-bakis", /Biber 370|9,99|1 ürün/], ["/yonetim-ozeti", /Biber 370|9,99|11,99/], ["/teklifler", /Deneme Müşteri/], ["/gunluk", /İşlev turu/]]) {
      await sayfa.goto(TABAN + yol + "?senaryo=1", { waitUntil: "networkidle" });
      await sayfa.waitForTimeout(700);
      const m = await govde();
      await goruntu("9" + yol.replace("/", "-"));
      if (!ara.test(m)) throw new Error(`${yol}: beklenen yok — ${m.slice(0, 260)}`);
      not.push(yol);
    }
    return not.join(", ");
  });

  await tarayici.close();
  console.log(`\n${sonuc.filter(Boolean).length} / ${sonuc.length} adım geçti`);
  [...new Set(konsol)].slice(0, 8).forEach((x) => console.log("  konsol/istek: " + x));
})();
