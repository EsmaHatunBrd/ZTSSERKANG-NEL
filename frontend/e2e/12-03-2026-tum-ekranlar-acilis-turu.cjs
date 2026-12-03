/**
 * İşlev turu 1 (test koşusuna girmez): menüdeki BÜTÜN ekranlar açılıyor mu? Her ekran için: sayfa çöküyor mu, tarayıcı konsolunda
 * hata var mı, sunucudan 4xx/5xx dönen istek var mı, ekranda ne yazıyor. Geçici veritabanlı deneme sunucusuna (8051) karşı çalışır.
 *
 * Kullanım (frontend/ klasöründen):  node e2e/12-03-2026-tum-ekranlar-acilis-turu.cjs
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = process.argv[2] || "http://127.0.0.1:8051";
if (TABAN.includes(":8000")) throw new Error("Bu betik gerçek sunucuya karşı çalıştırılmaz.");
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-03-2026-acilis-turu");
fs.mkdirSync(CIKTI, { recursive: true });

const EKRANLAR = [
  "/", "/genel-bakis", "/urunler", "/veri-girisi", "/recete-aktar", "/dosya-yukle", "/fiyatlar", "/parametreler", "/gider", "/teklifler",
  "/liste-calismasi", "/ya-olursa", "/zam-etkisi", "/kur-riski", "/karlilik", "/hedef-fiyat", "/fiyat-egilimi", "/onemli-malzemeler",
  "/yonetim-ozeti", "/smm", "/smm/stok", "/smm/uretim", "/smm/sarf-farki", "/smm/ozet", "/smm/receteler", "/smm/sureler", "/smm/veri",
  "/smm/dosya-yukle", "/smm/butce-kiyas", "/smm/aylar-arasi", "/uretim-adetleri", "/satis-gecmisi", "/karsilastirma", "/butce-gerceklesen",
  "/uyarilar", "/veri-kontrolu", "/yardim", "/gunluk", "/arsiv", "/kullanicilar",
];

(async () => {
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: 1366, height: 900 }, locale: "tr-TR" });
  await baglam.addInitScript(() => localStorage.setItem("fiyat-calismasi.kullanici", "deneme"));
  const sayfa = await baglam.newPage();
  let konsol = [];
  let istek = [];
  sayfa.on("console", (m) => m.type() === "error" && konsol.push(m.text().slice(0, 160)));
  sayfa.on("pageerror", (e) => konsol.push("SAYFA HATASI: " + String(e).slice(0, 160)));
  sayfa.on("response", (r) => r.status() >= 400 && istek.push(`${r.status()} ${r.url().replace(TABAN, "").slice(0, 90)}`));

  let sorunlu = 0;
  for (const yol of EKRANLAR) {
    konsol = [];
    istek = [];
    let metin = "";
    let hata = "";
    try {
      await sayfa.goto(TABAN + yol, { waitUntil: "networkidle", timeout: 45000 });
      await sayfa.waitForTimeout(400);
      metin = (await sayfa.locator("main").innerText({ timeout: 10000 })).replace(/\s+/g, " ").trim();
    } catch (e) {
      hata = String(e.message || e).split("\n")[0].slice(0, 160);
    }
    const ad = yol === "/" ? "ana" : yol.slice(1).replace(/\//g, "-");
    await sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true }).catch(() => {});
    const coktu = /Bir şeyler ters gitti|Beklenmeyen bir hata|Something went wrong|Sayfa bulunamadı/i.test(metin);
    const kotu = hata || coktu || konsol.length || istek.length || metin.length < 40;
    if (kotu) sorunlu++;
    console.log(`${kotu ? "SORUN" : "TAMAM"}  ${yol.padEnd(22)} ${metin.slice(0, 150)}`);
    if (hata) console.log("        açılmadı: " + hata);
    [...new Set(istek)].slice(0, 4).forEach((x) => console.log("        istek: " + x));
    [...new Set(konsol)].slice(0, 3).forEach((x) => console.log("        konsol: " + x));
  }
  await tarayici.close();
  console.log(`\n${EKRANLAR.length - sorunlu} / ${EKRANLAR.length} ekran sorunsuz açıldı`);
  console.log("Ekran görüntüleri: " + CIKTI);
})();
