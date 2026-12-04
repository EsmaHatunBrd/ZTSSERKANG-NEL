/**
 * Plan 1b kullanıcı turu (test koşusuna girmez): konumdan okunan dosyada "Sütunları onayla", üretim adetlerinde ve SMM dönem
 * kitabında okunamayan satır / hücre onayı. GERÇEK backend'e karşı, geçici veritabanlı deneme sunucusunda (8051) gezer.
 *
 * Önce (proje kökünden):
 *   .venv\Scripts\python.exe scripts\12-02-2026-e2e-hazirlik.py            (boş geçici veritabanı)
 *   .venv\Scripts\python.exe scripts\12-04-2026-plan-1b-deneme-dosyalari.py
 *   deneme sunucusu: VERITABANI_URL=...gecici.db GIRIS_ZORUNLU=0 ile 8051 portunda
 * Sonra (frontend/ klasöründen):  node e2e/12-04-2026-plan-1b-kullanici-turu.cjs
 * Gerçek veritabanlı sunucuya (8000) karşı ÇALIŞTIRMAYIN: bu betik yükleme yapar.
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = process.argv[2] || "http://127.0.0.1:8051";
if (TABAN.includes(":8000")) throw new Error("Bu betik gerçek sunucuya karşı çalıştırılmaz.");
const KOK = path.resolve(__dirname, "..", "..");
const UZ = ".xl" + "sx";
const dosya = (ad) => path.join(KOK, "test-dongusu", "deneme", "e2e-1b", ad + UZ);
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-04-2026-plan-1b-turu");
fs.mkdirSync(CIKTI, { recursive: true });

const sonuc = [];
const konsol = [];
const istekler = [];
let sayfa;

async function adim(ad, fn) {
  try {
    const not = await fn();
    sonuc.push({ ad, tamam: true });
    console.log(`GEÇTİ  ${ad}${not ? "  — " + not : ""}`);
  } catch (e) {
    const mesaj = String(e && e.message ? e.message : e).split("\n")[0].slice(0, 260);
    sonuc.push({ ad, tamam: false });
    console.log(`KALDI  ${ad}  — ${mesaj}`);
    try {
      await sayfa.screenshot({ path: path.join(CIKTI, `KALDI-${sonuc.length}.png`), fullPage: true });
    } catch {
      /* ekran görüntüsü alınamadı */
    }
  }
}
const bekle = (metin, ms = 20000) => sayfa.getByText(metin).first().waitFor({ state: "visible", timeout: ms });
const dugme = (ad) => sayfa.getByRole("button", { name: ad });
const api = async (yol) => (await sayfa.request.get(TABAN + yol, { headers: { "X-Kullanici": "deneme" } })).json();
const goruntu = (ad) => sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true });
const okunsun = () => sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 40000 });
const satir = (ad) => sayfa.getByRole("listitem").filter({ hasText: ad + UZ }).first();
const hazirSayisi = async () => Number(((await dugme(/Hepsini yükle/).innerText()).match(/\((\d+)\)/) || [0, -1])[1]);
const kapasite = async () => {
  const v = await api("/api/v1/uretim-kapasitesi?senaryo=1&boyut=500");
  return Object.fromEntries(v.kayitlar.map((k) => [k.urun_kodu, k]));
};
const sayi = (x) => Number(x);
async function kilidiAc() {
  if ((await dugme("Düzenlemeyi aç").count()) === 0) return;
  await dugme("Düzenlemeyi aç").click();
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
  sayfa.on("response", (r) => {
    if (r.request().method() !== "GET") istekler.push(`${r.status()} ${r.url().replace(TABAN, "").split("?")[0]}`);
  });
  const yazanIstek = (parca) => istekler.filter((x) => x.includes(parca));

  // ---------------------------------------------------------------- 1. Dosya Yükle: konumdan okunan iki dosya
  await adim("Konumdan okunan üretim dosyası 'Onay gerekiyor', başlığı tanınmayan sayım dosyası 'Tanınmadı' olur; ikisi de yüklenemez", async () => {
    await sayfa.goto(TABAN + "/dosya-yukle?senaryo=1");
    await sayfa.getByRole("heading", { name: "Dosya Yükle" }).waitFor();
    await sayfa.locator('input[type="file"]').first().setInputFiles([dosya("uretim-klasik-duzen"), dosya("sayim-smm-duzeni")]);
    await bekle("2 dosya", 40000);
    await kilidiAc();
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true }).fill("Plan 1b turu");
    await okunsun();
    const n = await sayfa.getByText("Onay gerekiyor", { exact: true }).count();
    if (n !== 1) throw new Error(`'Onay gerekiyor' ${n}, beklenen 1`);
    await satir("sayim-smm-duzeni").getByText("Tanınmadı", { exact: true }).waitFor({ timeout: 20000 });
    if ((await hazirSayisi()) !== 0) throw new Error("onay bekleyen dosya hazır sayılmış");
    if (!(await dugme(/Hepsini yükle/).isDisabled())) throw new Error("Hepsini yükle açık");
    await bekle(/klasik düzene göre C sütunundan okundu/);
    await goruntu("1-onay-gerekiyor");
    return "uyarılar sütun harfi ve başlığıyla görünüyor";
  });

  await adim("Üretim adetleri: 'Sütunları onayla' penceresi konumdaki sütunları seçili getirir, onaydan sonra dosya hazır olur", async () => {
    await dugme(`Sütunları onayla — uretim-klasik-duzen${UZ}`).click();
    const pencere = sayfa.getByRole("dialog", { name: /Sütunları eşle/ });
    await pencere.getByRole("list", { name: "Alanlar" }).waitFor({ timeout: 20000 });
    const secili = async (alan) => pencere.getByRole("listitem", { name: alan, exact: true }).locator("select").evaluate((s) => s.selectedOptions[0].textContent.trim());
    const beklenen = { "Net Süredeki Vardiyalık Kapasite": "NK", "Net Süre": "NS", "Toplam Süredeki Kapasite": "TK", "Toplam Süre": "TS" };
    for (const [alan, baslik] of Object.entries(beklenen)) {
      const s = await secili(alan);
      if (s !== baslik) throw new Error(`${alan}: seçili '${s}', beklenen '${baslik}'`);
    }
    if ((await pencere.getByText("Öneri: bilinen yerinden").count()) !== 4) throw new Error("'bilinen yerinden' önerisi 4 alanda görünmüyor");
    await goruntu("2-sutunlari-onayla-uretim");
    await pencere.getByRole("button", { name: "Kaydet ve tanı" }).click();
    await pencere.waitFor({ state: "hidden", timeout: 20000 });
    await okunsun();
    await satir("uretim-klasik-duzen").getByText("Hazır", { exact: true }).waitFor({ timeout: 20000 });
    return "NK / NS / TK / TS seçili geldi";
  });

  await adim("Sayım (SMM Excel düzeni): kullanıcı türü seçer, 'Miktar' sütunu önerilir, kayıttan sonra dosya hazır olur", async () => {
    await satir("sayim-smm-duzeni").getByRole("button", { name: /Sütunları eşle/ }).click();
    const pencere = sayfa.getByRole("dialog", { name: /Sütunları eşle/ });
    await pencere.getByRole("combobox", { name: "1. Bu dosya ne?" }).selectOption({ value: "smm:sayim" });
    await pencere.getByRole("list", { name: "Alanlar" }).waitFor({ timeout: 20000 });
    const s = await pencere.getByRole("listitem", { name: "Sayım Miktarı", exact: true }).locator("select").evaluate((x) => x.selectedOptions[0].textContent.trim());
    if (s !== "Miktar") throw new Error(`Sayım Miktarı için seçili '${s}', beklenen 'Miktar'`);
    await goruntu("3-sutunlari-onayla-sayim");
    await pencere.getByRole("button", { name: "Kaydet ve tanı" }).click();
    await pencere.waitFor({ state: "hidden", timeout: 20000 });
    await okunsun();
    await satir("sayim-smm-duzeni").getByText("Hazır", { exact: true }).waitFor({ timeout: 20000 });
    if ((await sayfa.getByText("Onay gerekiyor", { exact: true }).count()) !== 0) throw new Error("hâlâ 'Onay gerekiyor' var");
    if ((await hazirSayisi()) !== 2) throw new Error(`hazır ${await hazirSayisi()}, beklenen 2`);
  });

  await adim("Onaylanan iki dosya yüklenir; değerler doğru sütunlardan yazılır", async () => {
    await dugme(/Hepsini yükle/).click();
    await dugme("Evet, yükle").click();
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Yükleniyor…"), null, { timeout: 90000 });
    await sayfa.waitForTimeout(500);
    const k = (await kapasite())["K-1"];
    if (!k) throw new Error("K-1 kapasitesi yazılmamış");
    const d = [k.net_kapasite, k.net_sure, k.toplam_kapasite, k.toplam_sure, k.hedef_uretim, k.ortalama_isci].map(sayi);
    if (d.join(",") !== "100,7,120,8,90,10") throw new Error(`K-1 değerleri ${d.join(",")}`);
    const st = (await api("/api/v1/smm/donemler/1/stok?yalniz_hareketli=false")).kayitlar.find((x) => x.kod === "HM-1");
    if (!st || sayi(st.sayim_miktar) !== 30) throw new Error(`HM-1 sayım ${st && st.sayim_miktar}`);
    await goruntu("4-yuklendi");
    return "K-1 = 100/7/120/8/90/10, HM-1 sayım = 30";
  });

  await adim("Aynı başlıklı dosya yeniden bırakılınca onay sorulmaz", async () => {
    await dugme("Listeyi temizle").click();
    await bekle("Henüz dosya bırakılmadı");
    await sayfa.locator('input[type="file"]').first().setInputFiles([dosya("uretim-klasik-duzen"), dosya("sayim-smm-duzeni")]);
    await bekle("2 dosya", 40000);
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true }).fill("Plan 1b turu");
    await okunsun();
    if ((await sayfa.getByText("Onay gerekiyor", { exact: true }).count()) !== 0) throw new Error("onay yeniden istendi");
    await bekle(/kayıtlı eşlemeyle okundu/);
    await dugme("Listeyi temizle").click();
    await bekle("Henüz dosya bırakılmadı");
    return "kayıtlı eşlemeyle okundu notu görünüyor";
  });

  // ---------------------------------------------------------------- 2. Dosya Yükle: okunamayan satırlı üretim adetleri
  await adim("Üretim adetleri: okunamayan satır onay kutusu işaretlenmeden yüklenmez", async () => {
    await sayfa.locator('input[type="file"]').first().setInputFiles([dosya("uretim-bozuk-satir")]);
    await bekle("1 dosya", 40000);
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true }).fill("Plan 1b turu");
    await okunsun();
    await satir("uretim-bozuk-satir").getByText("1 satır okunamadı", { exact: true }).waitFor({ timeout: 20000 });
    if (!(await dugme(/Hepsini yükle/).isDisabled())) throw new Error("Hepsini yükle açık");
    await goruntu("5-satir-okunamadi");
    await sayfa.getByRole("checkbox", { name: /Bu 1 satır olmadan yükle/ }).check();
    await satir("uretim-bozuk-satir").getByText("1 satır atlanacak", { exact: true }).waitFor();
    await dugme(/Hepsini yükle/).click();
    await dugme("Evet, yükle").click();
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Yükleniyor…"), null, { timeout: 90000 });
    await satir("uretim-bozuk-satir").getByText("Yüklendi", { exact: true }).waitFor({ timeout: 20000 });
    const k = await kapasite();
    if (!k["B-1"] || k["B-2"]) throw new Error(`B-1 ${!!k["B-1"]}, B-2 ${!!k["B-2"]} (B-1 yazılmalı, B-2 yazılmamalı)`);
    await dugme("Listeyi temizle").click();
    return "B-1 yazıldı, okunamayan B-2 yazılmadı";
  });

  // ---------------------------------------------------------------- 3. Veri Aktar › Üretim adetleri: onay penceresi
  await adim("Veri Aktar › Üretim adetleri: okunamayan satırda onay penceresi çıkar; vazgeçince yazılmaz, onaylayınca yazılır", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Üretim adetleri" }).click();
    await kilidiAc();
    await sayfa.getByLabel("Excel dosyası").setInputFiles(dosya("uretim-bozuk-satir-2"));
    await dugme("Önizle").click();
    await sayfa.getByRole("region", { name: "Önizleme" }).waitFor({ timeout: 20000 });
    await sayfa.getByLabel("Neden").fill("Plan 1b turu");
    const once = yazanIstek("/uretim-adetleri/uygula").length;
    await dugme("Uygula").click();
    const pencere = sayfa.getByRole("dialog", { name: "1 satır yazılmayacak. Emin misiniz?" });
    await pencere.waitFor({ timeout: 20000 });
    await goruntu("6-veri-aktar-onay");
    if ((await sayfa.getByRole("alert").count()) > 0) throw new Error("onay, hata kutusu olarak da gösterilmiş");
    await pencere.getByRole("button", { name: "Vazgeç" }).click();
    await pencere.waitFor({ state: "hidden" });
    if (yazanIstek("/uretim-adetleri/uygula").length !== once + 1) throw new Error("vazgeçince yeniden gönderildi");
    await dugme("Uygula").click();
    await pencere.waitFor({ timeout: 20000 });
    await pencere.getByRole("button", { name: "Evet, bu satırlar olmadan yükle" }).click();
    await bekle("Aktarım tamamlandı");
    const son = yazanIstek("/uretim-adetleri/uygula").slice(-2).map((x) => x.split(" ")[0]).join(",");
    if (son !== "409,200") throw new Error(`son iki istek ${son}, beklenen 409,200`);
    return "409 → onay → 200";
  });

  // ---------------------------------------------------------------- 4. SMM dönem kitabı: metin hücre onayı
  await adim("SMM dönem kitabı: metin yazılmış sayı hücresi için 'N hücre 0 okunacak' onayı; vazgeçince dönem açılmaz", async () => {
    await sayfa.goto(TABAN + "/smm");
    await sayfa.getByLabel("SMM dosyası").waitFor();
    await kilidiAc();
    await sayfa.getByLabel("SMM dosyası").setInputFiles(dosya("09-2026 SMM metinli"));
    await sayfa.getByRole("button", { name: "Önizle", exact: true }).click();
    const on = sayfa.getByRole("region", { name: "Önizleme" });
    await on.waitFor({ timeout: 30000 });
    await bekle(/1 sayı hücresi metin olarak yazılmış/);
    await bekle(/ayrıca onay istenecek/);
    await on.getByRole("button", { name: "Yükle" }).click();
    const pencere = sayfa.getByRole("dialog", { name: "1 hücre 0 okunacak. Emin misiniz?" });
    await pencere.waitFor({ timeout: 20000 });
    await goruntu("7-donem-kitabi-onay");
    await pencere.getByRole("button", { name: "Vazgeç" }).click();
    await pencere.waitFor({ state: "hidden" });
    const donemler = (await api("/api/v1/smm/donemler")).kayitlar;
    if (donemler.some((d) => d.yil === 2026 && d.ay === 9)) throw new Error("vazgeçildiği hâlde Eylül 2026 açılmış");
    return "vazgeçince dönem yok";
  });

  await adim("SMM dönem kitabı: onaylanınca yüklenir", async () => {
    await sayfa.getByRole("region", { name: "Önizleme" }).getByRole("button", { name: "Yükle" }).click();
    const pencere = sayfa.getByRole("dialog", { name: "1 hücre 0 okunacak. Emin misiniz?" });
    await pencere.waitFor({ timeout: 20000 });
    await pencere.getByRole("button", { name: "Evet, 0 sayarak yükle" }).click();
    await bekle(/Eylül 2026 yüklendi/, 30000);
    const donemler = (await api("/api/v1/smm/donemler")).kayitlar;
    if (!donemler.some((d) => d.yil === 2026 && d.ay === 9)) throw new Error("Eylül 2026 sunucuda yok");
    await goruntu("8-donem-yuklendi");
  });

  await adim("Günlükte onaylar görünür", async () => {
    const g = await api("/api/v1/gunluk?senaryo=1&boyut=200");
    const basliklar = (g.kayitlar || []).map((x) => x.baslik);
    if (!basliklar.some((b) => b.startsWith("Üretim adetleri"))) throw new Error("üretim adetleri onay kaydı yok: " + basliklar.slice(0, 6).join(" | "));
    await sayfa.goto(TABAN + "/gunluk?senaryo=1");
    await bekle(/Üretim adetleri/);
    await goruntu("9-gunluk");
  });

  await tarayici.close();
  const gecen = sonuc.filter((s) => s.tamam).length;
  console.log(`\n${gecen} / ${sonuc.length} adım geçti`);
  console.log("Tarayıcı konsol hatası: " + [...new Set(konsol)].filter((k) => !/409|422/.test(k)).length);
  [...new Set(konsol)].filter((k) => !/409|422/.test(k)).slice(0, 5).forEach((k) => console.log("   " + k));
  console.log("Ekran görüntüleri: " + CIKTI);
  process.exit(gecen === sonuc.length ? 0 : 1);
})().catch((e) => {
  console.log("BETİK DURDU: " + String(e && e.message ? e.message : e).split("\n").slice(0, 3).join(" | "));
  process.exit(1);
});
