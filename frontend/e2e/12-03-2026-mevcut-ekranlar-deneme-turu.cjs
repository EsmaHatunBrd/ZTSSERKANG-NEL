/**
 * Deneme turu 2 (test koşusuna girmez): Dosya Yükle DIŞINDAKİ mevcut yükleme ekranları da bozuk düzenli / kısaltılmış başlıklı
 * dosyaları okuyor mu? Gerçek backend'e karşı (geçici veritabanlı deneme sunucusu, 8051). Yalnız ÖNİZLER; yükleme yapmaz.
 *
 * Kullanım (frontend/ klasöründen):  node e2e/12-03-2026-mevcut-ekranlar-deneme-turu.cjs
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = process.argv[2] || "http://127.0.0.1:8051";
if (TABAN.includes(":8000")) throw new Error("Bu betik gerçek sunucuya karşı çalıştırılmaz.");
const KOK = path.resolve(__dirname, "..", "..");
const UZ = ".xl" + "sx";
const karisik = (ad) => path.join(KOK, "ornek", "12-03-2026-karisik-deneme-excelleri", ad + UZ);
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-03-2026-deneme-turu-2");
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
    console.log(`KALDI  ${ad}  — ${String(e && e.message ? e.message : e).split("\n")[0].slice(0, 240)}`);
    try {
      await sayfa.screenshot({ path: path.join(CIKTI, `KALDI-${sonuc.length}.png`), fullPage: true });
    } catch {
      /* alınamadı */
    }
  }
}
const govde = async () => (await sayfa.locator("main").innerText()).replace(/\s+/g, " ");
const goruntu = (ad) => sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true });
/** Sekmedeki dosya girişine dosyayı koyar, Önizle'ye basar, sonuç metnini döndürür. */
async function onizle(dosya, bekle) {
  await sayfa.locator('main input[type="file"]').first().setInputFiles(dosya);
  await sayfa.getByRole("button", { name: "Önizle" }).first().click();
  await sayfa.getByText(bekle).first().waitFor({ state: "visible", timeout: 30000 });
  return govde();
}

(async () => {
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: 1366, height: 900 }, locale: "tr-TR" });
  await baglam.addInitScript(() => localStorage.setItem("fiyat-calismasi.kullanici", "deneme"));
  sayfa = await baglam.newPage();
  sayfa.on("console", (m) => m.type() === "error" && konsol.push(m.text().slice(0, 200)));
  sayfa.on("pageerror", (e) => konsol.push("SAYFA HATASI: " + String(e).slice(0, 200)));

  // ---------------------------------------------------------------- Veri Aktar sekmeleri
  await adim("Veri Aktar › Satın alma: kısaltılmış başlıklı, başlığı 5. satırda dosya önizlenir", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Satın alma fiyat listesi" }).click();
    const m = await onizle(karisik("Adsız"), /adının benzerliğinden tanındı/);
    await goruntu("1-satin-alma-kisaltilmis");
    const n = (m.match(/adının benzerliğinden tanındı/g) || []).length;
    if (n < 4) throw new Error(`yalnız ${n} sütun için not var`);
    return `${n} sütunun tahminle tanındığı ekranda yazıyor`;
  });
  await adim("Veri Aktar › Satın alma: sütunları ters, şablon kimliği olmayan dosya önizlenir", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Satın alma fiyat listesi" }).click();
    const m = await onizle(karisik("deneme"), /Okunan/);
    if (/bulunamadı|beklenen biçimde değil/.test(m)) throw new Error("dosya reddedildi");
    return (m.match(/Okunan ?: ?\d+/) || [""])[0];
  });
  await adim("Veri Aktar › Üretim adetleri: adı 'fiyatlar eski' olan, fazladan sütunlu dosya önizlenir", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Üretim adetleri" }).click();
    const m = await onizle(karisik("fiyatlar eski"), /Okunan/);
    if (/bulunamadı|beklenen biçimde değil/.test(m)) throw new Error("dosya reddedildi");
    return (m.match(/Okunan ?: ?\d+/) || [""])[0];
  });
  await adim("Veri Aktar › Üretim adetleri: YANLIŞ dosya (alımlar raporu) anlaşılır biçimde reddedilir", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Üretim adetleri" }).click();
    await sayfa.locator('main input[type="file"]').first().setInputFiles(karisik("Kitap1"));
    await sayfa.getByRole("button", { name: "Önizle" }).first().click();
    await sayfa.getByRole("alert").first().waitFor({ timeout: 30000 });
    const mesaj = (await sayfa.getByRole("alert").first().innerText()).replace(/\s+/g, " ");
    await goruntu("2-uretim-yanlis-dosya");
    if (mesaj.length < 30) throw new Error("mesaj çok kısa: " + mesaj);
    return mesaj.slice(0, 170);
  });

  // ---------------------------------------------------------------- SMM Reçeteler
  await adim("SMM › Reçeteler: sütunları ters, iki sütunu eksik BOMT05 raporu önizlenir", async () => {
    await sayfa.goto(TABAN + "/smm/receteler");
    await sayfa.getByLabel("Reçete dosyası").setInputFiles(karisik("serkan bey gönderdi"));
    await sayfa.getByRole("button", { name: "Önizle" }).click();
    await sayfa.getByText(/Yalnız dosyadaki \d+ ürün güncellenecek/).waitFor({ timeout: 30000 });
  });
  await adim("SMM › Reçeteler: sayfa adı 'Data' olan düz döküm önizlenir", async () => {
    await sayfa.goto(TABAN + "/smm/receteler");
    await sayfa.getByLabel("Reçete dosyası").setInputFiles(karisik("export (17)"));
    await sayfa.getByRole("button", { name: "Önizle" }).click();
    await sayfa.getByRole("region", { name: "Önizleme" }).waitFor({ timeout: 30000 });
    const m = (await sayfa.getByRole("region", { name: "Önizleme" }).innerText()).replace(/\s+/g, " ");
    if (/Yalnız dosyadaki/.test(m)) throw new Error("düz döküm kısmi yükleme sanıldı");
    return m.slice(0, 110);
  });

  // ---------------------------------------------------------------- SMM Veri Girişi
  await adim("SMM › Veri Girişi açılır ve kaynak satırları görünür", async () => {
    await sayfa.goto(TABAN + "/smm/veri?donem=1");
    await sayfa.getByText("Alımlar").first().waitFor({ timeout: 30000 });
    await goruntu("3-smm-veri-girisi");
    const m = await govde();
    return ["Alımlar", "Sayım", "Üretim miktarları", "Gider mizanı"].filter((x) => m.includes(x)).join(", ");
  });
  // Yüklü dönem "düzenleme kilitli" açılır; kilit açılmadan dosya seçilemez.
  const kilidiAc = async () => {
    const ac = sayfa.getByRole("button", { name: "Düzenlemeyi aç" });
    if (await ac.count()) {
      await ac.first().click();
      await sayfa.getByRole("button", { name: "Evet, aç" }).click();
      await sayfa.getByLabel("Alımlar dosyası").waitFor({ state: "visible", timeout: 15000 });
      await sayfa.waitForFunction(() => !document.querySelector('input[aria-label="Alımlar dosyası"]').disabled, null, { timeout: 15000 });
    }
  };
  await adim("SMM › Veri Girişi › Alımlar: adı 'stok raporu' olan, başlığı 7. satırda alım dosyası önizlenir", async () => {
    await kilidiAc();
    await sayfa.getByLabel("Alımlar dosyası").setInputFiles(karisik("stok raporu son hali (2)"));
    await sayfa.getByRole("button", { name: "Önizle — Alımlar" }).click();
    // "Dosyada N kalem" yalnız önizleme kutusunda yazar (son yükleme şeridinde değil).
    await sayfa.getByText(/Dosyada \d+ kalem; dönemde şu an/).first().waitFor({ timeout: 30000 });
    await goruntu("4-smm-alim-onizleme");
    const m = await govde();
    if (!/Canias Alımlar Detay\. Dosyada/.test(m)) throw new Error("önizlemede biçim adı yok");
    return (m.match(/Canias Alımlar Detay\. Dosyada \d+ kalem; dönemde şu an \d+/) || [""])[0];
  });
  await adim("SMM › Veri Girişi › Sayım: YANLIŞ dosya (alımlar raporu) 'başka kaynağın dosyası' diye reddedilir", async () => {
    await sayfa.goto(TABAN + "/smm/veri?donem=1");
    await sayfa.getByText("Alımlar").first().waitFor({ timeout: 30000 });
    await kilidiAc();
    await sayfa.getByLabel("Sayım (dönem sonu stok) dosyası").setInputFiles(karisik("Kitap1"));
    await sayfa.getByRole("button", { name: "Önizle — Sayım (dönem sonu stok)" }).click();
    await sayfa.getByRole("alert").first().waitFor({ timeout: 30000 });
    const mesaj = (await sayfa.getByRole("alert").first().innerText()).replace(/\s+/g, " ");
    await goruntu("5-smm-sayim-yanlis-dosya");
    if (!/Alımlar/.test(mesaj)) throw new Error("mesaj dosyanın ne olduğunu söylemiyor: " + mesaj.slice(0, 120));
    return mesaj.slice(0, 170);
  });

  await tarayici.close();
  console.log(`\n${sonuc.filter(Boolean).length} / ${sonuc.length} adım geçti`);
  const tekil = [...new Set(konsol)];
  console.log(`Tarayıcı konsol hatası: ${tekil.length}`);
  tekil.slice(0, 6).forEach((x) => console.log("  - " + x));
  console.log("Ekran görüntüleri: " + CIKTI);
  process.exit(sonuc.every(Boolean) ? 0 : 1);
})();
