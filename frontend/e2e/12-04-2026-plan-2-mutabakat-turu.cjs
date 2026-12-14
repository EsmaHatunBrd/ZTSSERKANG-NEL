/**
 * Plan 2 kullanıcı turu (test koşusuna girmez): mutabakat satırı. GERÇEK backend'e karşı, geçici veritabanlı deneme sunucusunda (8051).
 *
 * Önce (proje kökünden):
 *   .venv\Scripts\python.exe scripts\12-02-2026-e2e-hazirlik.py            (boş geçici veritabanı; Ekim 2026 dönemi)
 *   .venv\Scripts\python.exe scripts\12-04-2026-plan-2-deneme-dosyalari.py
 *   deneme sunucusu: VERITABANI_URL=...gecici.db GIRIS_ZORUNLU=0 ile 8051 portunda
 * Sonra (frontend/ klasöründen):  node e2e/12-04-2026-plan-2-mutabakat-turu.cjs
 * Gerçek veritabanlı sunucuya (8000) karşı ÇALIŞTIRMAYIN: bu betik yükleme yapar.
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = process.argv[2] || "http://127.0.0.1:8051";
if (TABAN.includes(":8000")) throw new Error("Bu betik gerçek sunucuya karşı çalıştırılmaz.");
const KOK = path.resolve(__dirname, "..", "..");
const UZ = ".xl" + "sx";
const dosya = (ad) => path.join(KOK, "test-dongusu", "deneme", "e2e-2", ad + UZ);
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-04-2026-plan-2-turu");
fs.mkdirSync(CIKTI, { recursive: true });

const sonuc = [];
const konsol = [];
let sayfa;

async function adim(ad, fn) {
  try {
    const not = await fn();
    sonuc.push({ ad, tamam: true });
    console.log(`GEÇTİ  ${ad}${not ? "  — " + not : ""}`);
  } catch (e) {
    sonuc.push({ ad, tamam: false });
    console.log(`KALDI  ${ad}  — ${String(e && e.message ? e.message : e).split("\n")[0].slice(0, 260)}`);
    try {
      await sayfa.screenshot({ path: path.join(CIKTI, `KALDI-${sonuc.length}.png`), fullPage: true });
    } catch {
      /* ekran görüntüsü alınamadı */
    }
  }
}
const dugme = (ad) => sayfa.getByRole("button", { name: ad });
const goruntu = (ad) => sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true });
const satir = (ad) => sayfa.getByRole("listitem").filter({ hasText: ad + UZ }).first();
const duz = (s) => s.replace(/\s+/g, " ");

(async () => {
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: 1366, height: 900 }, locale: "tr-TR" });
  await baglam.addInitScript(() => localStorage.setItem("fiyat-calismasi.kullanici", "deneme"));
  sayfa = await baglam.newPage();
  sayfa.on("console", (m) => m.type() === "error" && konsol.push(m.text().slice(0, 200)));
  sayfa.on("pageerror", (e) => konsol.push("SAYFA HATASI: " + String(e).slice(0, 200)));

  await adim("Canias Alımlar Detay: önizlemede mutabakat satırı dosyadaki, yazılacak ve atlanan rakamları gösterir", async () => {
    await sayfa.goto(TABAN + "/dosya-yukle?senaryo=1");
    await sayfa.getByRole("heading", { name: "Dosya Yükle" }).waitFor();
    await sayfa.locator('input[type="file"]').first().setInputFiles([dosya("alimlar-detay-mutabakat")]);
    const m = satir("alimlar-detay-mutabakat").getByRole("group", { name: "Mutabakat" });
    await m.waitFor({ timeout: 40000 });
    const metin = duz(await m.innerText());
    for (const beklenen of ["Dosyada 5 satır · 963,25 TL", "yazılacak 2 kalem (3 satır) · 803,25 TL", "1 satır dönem dışı (60,00 TL)", "1 satır hizmet kodu (100,00 TL)"])
      if (!metin.includes(beklenen)) throw new Error(`'${beklenen}' yok: ${metin}`);
    if ((await m.getByRole("alert").count()) > 0) throw new Error("fark uyarısı çıkmış");
    await goruntu("1-onizleme-mutabakat");
    return metin;
  });

  await adim("Masraf 'Hayır' seçilince mutabakat rakamları masrafsız toplamlara döner", async () => {
    await satir("alimlar-detay-mutabakat").getByRole("radio", { name: "Hayır" }).click();
    const m = satir("alimlar-detay-mutabakat").getByRole("group", { name: "Mutabakat" });
    await sayfa.waitForFunction(() => document.body.innerText.includes("950,50 TL"), null, { timeout: 20000 });
    const metin = duz(await m.innerText());
    if (!metin.includes("Dosyada 5 satır · 950,50 TL") || !metin.includes("790,50 TL")) throw new Error(metin);
    await satir("alimlar-detay-mutabakat").getByRole("radio", { name: "Evet" }).click();
    await sayfa.waitForFunction(() => document.body.innerText.includes("963,25 TL"), null, { timeout: 20000 });
    return "950,50 → 790,50";
  });

  await adim("Yüklendikten sonra mutabakat 'yazıldı' diye görünür", async () => {
    if ((await dugme("Düzenlemeyi aç").count()) > 0) {
      await dugme("Düzenlemeyi aç").click();
      await dugme("Evet, aç").click();
    }
    await dugme(/Hepsini yükle \(1\)/).click();
    await dugme("Evet, yükle").click();
    await satir("alimlar-detay-mutabakat").getByText("Yüklendi", { exact: true }).waitFor({ timeout: 60000 });
    const metin = duz(await satir("alimlar-detay-mutabakat").getByRole("group", { name: "Mutabakat" }).innerText());
    if (!metin.includes("yazıldı 2 kalem (3 satır) · 803,25 TL")) throw new Error(metin);
    await goruntu("2-yuklendi-mutabakat");
    return metin;
  });

  await adim("Canias Stok Raporu ve Satış Raporu: miktar mutabakatı, toplam satırı ve atlama nedenleri görünür", async () => {
    await dugme("Listeyi temizle").click();
    await sayfa.locator('input[type="file"]').first().setInputFiles([dosya("stok-ozet-mutabakat"), dosya("satis-raporu-mutabakat")]);
    const st = satir("stok-ozet-mutabakat").getByRole("group", { name: "Mutabakat" });
    await st.waitFor({ timeout: 40000 });
    const stok = duz(await st.innerText());
    for (const b of ["Dosyada 3 satır · 30", "yazılacak 1 kalem (1 satır) · 30 (miktar toplamı)", "1 satır toplam satırı (30)", "1 satır okunamadı"])
      if (!stok.includes(b)) throw new Error(`stok: '${b}' yok: ${stok}`);
    const sa = satir("satis-raporu-mutabakat").getByRole("group", { name: "Mutabakat" });
    await sa.waitFor({ timeout: 40000 });
    const satis = duz(await sa.innerText());
    for (const b of ["Dosyada 4 satır · 9", "1 satır dönem dışı (4)", "1 satır dönemde kalemi yok (1)", "1 satır miktarı eksi (iade olabilir) (-1)"])
      if (!satis.includes(b)) throw new Error(`satış: '${b}' yok: ${satis}`);
    if ((await sayfa.getByText("Fark var", { exact: true }).count()) > 0) throw new Error("'Fark var' çıkmış");
    await goruntu("3-stok-satis-mutabakat");
    return `${stok} || ${satis}`;
  });

  await adim("Gider mizanı ve reçete dökümleri (TBLRESULT, FINALLIST): kapsam dışı, yinelenen ve okunamayan satırlar rakamla görünür", async () => {
    await dugme("Listeyi temizle").click();
    const adlar = ["gider-mizani-mutabakat", "urun-agaci-dokumu-mutabakat", "urun-agaci-raporu-mutabakat"];
    await sayfa.locator('input[type="file"]').first().setInputFiles(adlar.map(dosya));
    const oku = async (ad) => {
      const m = satir(ad).getByRole("group", { name: "Mutabakat" });
      await m.waitFor({ timeout: 40000 });
      return duz(await m.innerText());
    };
    const beklenen = {
      "gider-mizani-mutabakat": ["Dosyada 7 satır · 10.037,00 TL", "yazılacak 3 kalem (3 satır) · 5.010,00 TL", "1 satır kapsam dışı (5,00 TL)", "1 satır yinelenen (7,00 TL)", "1 satır okunamadı"],
      "urun-agaci-dokumu-mutabakat": [
        "Dosyada 4 satır · 3,7",
        "yazılacak 2 kalem (2 satır) · 0,7 (miktar toplamı)",
        "1 satır okunamadı",
        "Okunmayan sütunlar: Fireli Miktar (bu sütunlar kullanılmadı)",
      ],
      "urun-agaci-raporu-mutabakat": ["Dosyada 6 satır", "yazılacak 3 kalem (5 satır)", "1 satır okunamadı"],
    };
    const cikti = [];
    for (const ad of adlar) {
      const metin = await oku(ad);
      for (const b of beklenen[ad]) if (!metin.includes(b)) throw new Error(`${ad}: '${b}' yok: ${metin}`);
      cikti.push(metin);
    }
    if ((await sayfa.getByText("Fark var", { exact: true }).count()) > 0) throw new Error("'Fark var' çıkmış");
    await goruntu("4-mizan-recete-mutabakat");
    return cikti.join(" || ");
  });

  await adim("Fiyat Çalışması dosyaları (üretim adetleri, satın alma düzeni): mutabakat satırı görünür", async () => {
    await dugme("Listeyi temizle").click();
    await sayfa.locator('input[type="file"]').first().setInputFiles([dosya("uretim-adetleri-mutabakat"), dosya("satin-alma-mutabakat")]);
    await sayfa.getByLabel("Değişiklik nedeni", { exact: true }).fill("mutabakat denemesi"); // neden yazılmadan önizleme istenmez
    const u = satir("uretim-adetleri-mutabakat").getByRole("group", { name: "Mutabakat" });
    await u.waitFor({ timeout: 40000 });
    const uretim = duz(await u.innerText());
    for (const b of ["Dosyada 5 satır · 340", "yazılacak 2 kalem (2 satır) · 140 (miktar toplamı)", "1 satır yinelenen (60)", "(140)", "1 satır okunamadı"])
      if (!uretim.includes(b)) throw new Error(`üretim: '${b}' yok: ${uretim}`);
    const s = satir("satin-alma-mutabakat").getByRole("group", { name: "Mutabakat" });
    await s.waitFor({ timeout: 40000 });
    const satinAlma = duz(await s.innerText());
    for (const b of ["Dosyada 5 satır", "yazılacak 1 kalem (1 satır)", "1 satır yinelenen", "1 satır kodu boş", "2 satır okunamadı"]) if (!satinAlma.includes(b)) throw new Error(`satın alma: '${b}' yok: ${satinAlma}`);
    if ((await sayfa.getByText("Fark var", { exact: true }).count()) > 0) throw new Error("'Fark var' çıkmış");
    await goruntu("5-fiyat-calismasi-mutabakat");
    return `${uretim} || ${satinAlma}`;
  });

  await tarayici.close();
  const gecen = sonuc.filter((s) => s.tamam).length;
  console.log(`\n${gecen} / ${sonuc.length} adım geçti`);
  console.log("Tarayıcı konsol hatası: " + [...new Set(konsol)].length);
  [...new Set(konsol)].slice(0, 5).forEach((k) => console.log("   " + k));
  console.log("Ekran görüntüleri: " + CIKTI);
  process.exit(gecen === sonuc.length ? 0 : 1);
})().catch((e) => {
  console.log("BETİK DURDU: " + String(e && e.message ? e.message : e).split("\n").slice(0, 3).join(" | "));
  process.exit(1);
});
