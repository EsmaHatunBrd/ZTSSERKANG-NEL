/**
 * Serkan Bey'in gerçek dosyalarıyla Dosya Yükle denemesi (test koşusuna girmez). Geçici veritabanlı deneme sunucusuna (8051) karşı
 * çalışır; gerçek sunucuya karşı ÇALIŞTIRILMAZ, çünkü yükleme yapar. Dosyalar depoda yoktur:
 * ornek/12-03-2026-serkan-bey-gercek-dosyalar/ klasöründen okunur.
 *
 * Kullanım (frontend/ klasöründen):  node e2e/12-03-2026-gercek-dosya-denemesi.cjs
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = process.argv[2] || "http://127.0.0.1:8051";
if (TABAN.includes(":8000")) throw new Error("Bu betik gerçek sunucuya karşı çalıştırılmaz.");
const KLASOR = path.resolve(__dirname, "..", "..", "ornek", "12-03-2026-serkan-bey-gercek-dosyalar");
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-03-2026-gercek-dosya-denemesi");
fs.mkdirSync(CIKTI, { recursive: true });

const dosyalar = fs.readdirSync(KLASOR).filter((x) => /^\d-/.test(x)).sort();
const konsol = [];
const istek = [];

(async () => {
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: 1366, height: 900 }, locale: "tr-TR" });
  await baglam.addInitScript(() => localStorage.setItem("fiyat-calismasi.kullanici", "deneme"));
  const sayfa = await baglam.newPage();
  sayfa.on("console", (m) => m.type() === "error" && konsol.push(m.text().slice(0, 200)));
  sayfa.on("pageerror", (e) => konsol.push("SAYFA HATASI: " + String(e).slice(0, 200)));
  sayfa.on("response", (r) => r.status() >= 400 && istek.push(`${r.status()} ${r.request().method()} ${r.url().replace(TABAN, "").slice(0, 100)}`));

  const dugme = (ad) => sayfa.getByRole("button", { name: ad });
  const ana = async () => (await sayfa.locator("main").innerText()).replace(/[ \t]+/g, " ").replace(/\n{2,}/g, "\n");
  const goruntu = (ad) => sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true });
  const okunsun = () => sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 180000 });
  const api = async (yol) => (await sayfa.request.get(TABAN + yol, { headers: { "X-Kullanici": "deneme" } })).json();
  const baslik = (t) => console.log(`\n===== ${t} =====`);

  baslik(`1. ${dosyalar.length} dosya bırakılıyor`);
  await sayfa.goto(TABAN + "/smm/dosya-yukle");
  await sayfa.getByRole("heading", { name: "Dosya Yükle" }).waitFor();
  const t0 = Date.now();
  await sayfa.locator('input[type="file"]').first().setInputFiles(dosyalar.map((d) => path.join(KLASOR, d)));
  await sayfa.getByText(`${dosyalar.length} dosya`).first().waitFor({ timeout: 180000 });
  await okunsun();
  console.log(`tanıma süresi: ${((Date.now() - t0) / 1000).toFixed(1)} sn`);
  await goruntu("1-birakildi");
  console.log(await ana());

  baslik("2. Kilit açılıyor, çakışan 5 ve 6 çıkarılıyor");
  if ((await dugme("Düzenlemeyi aç").count()) > 0) {
    await dugme("Düzenlemeyi aç").click();
    await dugme("Evet, aç").click();
    await sayfa.getByText("Düzenleme açık").first().waitFor();
  }
  for (const d of dosyalar.filter((x) => /^[56]-/.test(x))) await dugme(`Listeden çıkar — ${d}`).click();
  const neden = sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true });
  if ((await neden.count()) > 0) await neden.fill("Gerçek dosya denemesi");
  await sayfa.waitForTimeout(1500);
  await okunsun();
  // Risksiz yükleme (04.12.2026): tahminle tanınan dosya ve okunamayan satırı olan dosya açık onay bekler; bekleyenler yazdırılır, sonra onaylanır.
  const tahminli = await dugme(/^Sütunları onayla — /).count();
  const kutular = await sayfa.getByRole("checkbox", { name: /satır olmadan yükle/ }).all();
  console.log(`onay bekleyen: ${tahminli} tahminli dosya, ${kutular.length} okunamayan satırlı dosya`);
  await goruntu("2a-onay-bekleyen");
  for (let i = 0; i < tahminli; i++) {
    await dugme(/^Sütunları onayla — /).first().click();
    const pencere = sayfa.getByRole("dialog", { name: /Sütunları eşle/ });
    await pencere.getByRole("list", { name: "Alanlar" }).waitFor({ timeout: 60000 });
    await pencere.getByRole("button", { name: "Kaydet ve tanı" }).click();
    await pencere.waitFor({ state: "hidden", timeout: 60000 });
  }
  for (const k of kutular) await k.check();
  await okunsun();
  await goruntu("2-hazir");
  console.log(await ana());

  baslik("3. Hepsini yükle");
  const hepsi = dugme(/Hepsini yükle/);
  console.log("düğme: " + (await hepsi.innerText()) + (await hepsi.isDisabled() ? "  (KAPALI)" : ""));
  if (!(await hepsi.isDisabled())) {
    const t1 = Date.now();
    await hepsi.click();
    await dugme("Evet, yükle").click();
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Yükleniyor…"), null, { timeout: 300000 });
    await sayfa.waitForTimeout(1000);
    console.log(`yükleme süresi: ${((Date.now() - t1) / 1000).toFixed(1)} sn`);
    await goruntu("3-yuklendi");
    console.log(await ana());
  }

  baslik("4. Sunucuda ne var");
  const rec = await api("/api/v1/smm/receteler").catch((e) => ({ hata: String(e) }));
  console.log("SMM reçete sayısı: " + (rec.kayitlar ? rec.kayitlar.length : JSON.stringify(rec).slice(0, 200)));
  const donemler = await api("/api/v1/smm/donemler").catch(() => null);
  const liste = Array.isArray(donemler) ? donemler : (donemler && donemler.kayitlar) || [];
  for (const d of liste) {
    const v = await api(`/api/v1/smm/donemler/${d.id}/veri`).catch(() => null);
    if (v && v.kaynaklar) console.log(`dönem #${d.id} ${d.ad || d.etiket || ""}: ` + v.kaynaklar.map((k) => `${k.kaynak}=${k.yuklendi ? "var" : "yok"}${k.satir_sayisi != null ? "(" + k.satir_sayisi + ")" : ""}`).join(", "));
  }

  baslik("5. Sonuç ekranları");
  for (const yol of ["/smm/receteler", "/smm/veri", "/smm/stok", "/smm/uretim", "/smm/sarf-farki", "/smm/ozet", "/smm"]) {
    konsol.length = 0;
    istek.length = 0;
    let metin = "";
    try {
      await sayfa.goto(TABAN + yol, { waitUntil: "networkidle", timeout: 90000 });
      await sayfa.waitForTimeout(800);
      metin = (await sayfa.locator("main").innerText()).replace(/\s+/g, " ").trim();
    } catch (e) {
      metin = "AÇILMADI: " + String(e.message || e).split("\n")[0];
    }
    await goruntu("5" + yol.replace(/\//g, "-"));
    console.log(`\n--- ${yol}\n${metin.slice(0, 900)}`);
    [...new Set(istek)].slice(0, 5).forEach((x) => console.log("   istek hatası: " + x));
    [...new Set(konsol)].slice(0, 5).forEach((x) => console.log("   konsol hatası: " + x));
  }

  await tarayici.close();
  console.log("\nEkran görüntüleri: " + CIKTI);
})().catch((e) => {
  console.log("BETİK DURDU: " + String(e && e.message ? e.message : e).split("\n").slice(0, 3).join(" | "));
  process.exit(1);
});
