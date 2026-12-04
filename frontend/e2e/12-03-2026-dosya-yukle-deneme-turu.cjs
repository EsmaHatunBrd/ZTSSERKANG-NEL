/**
 * Elle deneme turunun betikle yapılmış hâli (test koşusuna girmez): Dosya Yükle, sütun eşleme, toplu reçete ve SMM Reçeteler
 * ekranlarını GERÇEK backend'e karşı (geçici veritabanlı deneme sunucusu) baştan sona gezer; her adımı GEÇTİ / KALDI diye yazar,
 * ekran görüntüsü alır, tarayıcı konsol hatalarını toplar.
 *
 * Önce (proje kökünden):
 *   .venv\Scripts\python.exe scripts\12-02-2026-e2e-hazirlik.py
 *   .venv\Scripts\python.exe scripts\12-03-2026-deneme-excelleri-uret.py
 *   .venv\Scripts\python.exe scripts\12-03-2026-karisik-deneme-excelleri-uret.py
 *   deneme sunucusu: VERITABANI_URL=...gecici.db GIRIS_ZORUNLU=0 ile 8051 portunda
 * Sonra (frontend/ klasöründen):  node e2e/12-03-2026-dosya-yukle-deneme-turu.cjs
 * Gerçek veritabanlı sunucuya (8000) karşı ÇALIŞTIRMAYIN: bu betik yükleme yapar.
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const TABAN = process.argv[2] || "http://127.0.0.1:8051";
if (TABAN.includes(":8000")) throw new Error("Bu betik gerçek sunucuya karşı çalıştırılmaz.");
const KOK = path.resolve(__dirname, "..", "..");
const UZ = ".xl" + "sx";
const karisik = (ad) => path.join(KOK, "ornek", "12-03-2026-karisik-deneme-excelleri", ad + UZ);
const duz = (ad) => path.join(KOK, "ornek", "12-03-2026-deneme-excelleri", ad + UZ);
const CIKTI = path.resolve(__dirname, "..", "test-results", "12-03-2026-deneme-turu");
fs.mkdirSync(CIKTI, { recursive: true });

const sonuc = [];
const konsol = [];
let sayfa;

async function adim(ad, fn) {
  try {
    const not = await fn();
    sonuc.push({ ad, tamam: true, not: not || "" });
    console.log(`GEÇTİ  ${ad}${not ? "  — " + not : ""}`);
  } catch (e) {
    const mesaj = String(e && e.message ? e.message : e).split("\n")[0].slice(0, 220);
    sonuc.push({ ad, tamam: false, not: mesaj });
    console.log(`KALDI  ${ad}  — ${mesaj}`);
    try {
      await sayfa.screenshot({ path: path.join(CIKTI, `KALDI-${sonuc.length}.png`), fullPage: true });
    } catch {
      /* ekran görüntüsü alınamadı */
    }
  }
}
const bekle = (metin, ms = 20000) => sayfa.getByText(metin).first().waitFor({ state: "visible", timeout: ms });
const gorunur = async (metin) => (await sayfa.getByText(metin).count()) > 0;
const birak = (dosyalar) => sayfa.locator('input[type="file"]').first().setInputFiles(dosyalar);
const dugme = (ad) => sayfa.getByRole("button", { name: ad });
const menu = (ad) => sayfa.getByRole("navigation", { name: "Ana menü" }).getByRole("link", { name: ad, exact: true });
const api = async (yol) => (await sayfa.request.get(TABAN + yol, { headers: { "X-Kullanici": "deneme" } })).json();
const goruntu = (ad) => sayfa.screenshot({ path: path.join(CIKTI, ad + ".png"), fullPage: true });
const hazirSayisi = async () => {
  const t = await sayfa.getByRole("button", { name: /Hepsini yükle/ }).innerText();
  return Number((t.match(/\((\d+)\)/) || [0, -1])[1]);
};
async function kilidiAc() {
  if ((await dugme("Düzenlemeyi aç").count()) === 0) return;
  await dugme("Düzenlemeyi aç").click();
  await dugme("Evet, aç").click();
  await bekle("Düzenleme açık");
}
async function temizle() {
  if ((await dugme("Listeyi temizle").count()) > 0) await dugme("Listeyi temizle").click();
  await bekle("Henüz dosya bırakılmadı");
}

(async () => {
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: 1366, height: 900 }, locale: "tr-TR" });
  await baglam.addInitScript(() => localStorage.setItem("fiyat-calismasi.kullanici", "deneme"));
  sayfa = await baglam.newPage();
  sayfa.on("console", (m) => {
    if (m.type() === "error") konsol.push(m.text().slice(0, 200));
  });
  sayfa.on("pageerror", (e) => konsol.push("SAYFA HATASI: " + String(e).slice(0, 200)));

  // ---------------------------------------------------------------- 1. Dosya Yükle: 13 karışık dosya
  await adim("Dosya Yükle sayfası açılır", async () => {
    await sayfa.goto(TABAN + "/dosya-yukle?senaryo=1");
    await sayfa.getByRole("heading", { name: "Dosya Yükle" }).waitFor();
    await bekle("Henüz dosya bırakılmadı");
  });
  const KARISIK = ["Kitap1", "stok raporu son hali (2)", "alimlar_kasim", "yeni", "RAPOR_FINAL_v3", "serkan bey gönderdi", "export (17)", "deneme",
    "Adsız", "fiyatlar eski", "a", "mizan degil", "satış raporu ekim"];
  await adim("13 yanıltıcı adlı dosya birlikte bırakılır ve hepsi sınıflanır", async () => {
    await birak(KARISIK.map(karisik));
    await bekle("13 dosya", 40000);
    const taninmayan = await sayfa.getByText("Tanınmadı", { exact: true }).count();
    if (taninmayan !== 1) throw new Error(`tanınmayan ${taninmayan}, beklenen 1`);
    await goruntu("1-on-uc-dosya");
    return `tanınmayan ${taninmayan}`;
  });
  await adim("Aynı yere düşen dosyalar yüklemeyi engeller", async () => {
    await bekle("Aynı yere iki dosya var; birini çıkarın. Çıkarılana kadar yükleme yapılmaz.");
    if (!(await dugme(/Hepsini yükle/).isDisabled())) throw new Error("Hepsini yükle açık kalmış");
    return `${await sayfa.getByText("Aynı yere iki dosya", { exact: true }).count()} dosyada rozet`;
  });
  await adim("Çakışan dört dosya çıkarılınca uyarı kalkar", async () => {
    for (const ad of ["stok raporu son hali (2)", "Adsız", "alimlar_kasim", "export (17)"]) await dugme(`Listeden çıkar — ${ad}${UZ}`).click();
    await bekle("9 dosya");
    if (await gorunur("Çıkarılana kadar yükleme yapılmaz")) throw new Error("çakışma uyarısı hâlâ görünüyor");
  });
  await adim("Kilit açılır, neden yazılır, dosyalar hazır olur", async () => {
    await kilidiAc();
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true }).fill("Deneme turu");
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 40000 });
    // Risksiz yükleme (04.12.2026): sütunları tahminle tanınan dosya onaylanmadan, okunamayan satırı olan dosya açık onay verilmeden hazır olmaz.
    const onayBekleyen = await sayfa.getByText("Onay gerekiyor", { exact: true }).count();
    if (onayBekleyen < 1) throw new Error("tahminle tanınan dosya 'Onay gerekiyor' olmadı");
    if ((await hazirSayisi()) >= 7) throw new Error("onay bekleyen dosya hazır sayılmış");
    await goruntu("2a-onay-gerekiyor");
    for (let i = 0; i < onayBekleyen; i++) {
      await dugme(/^Sütunları onayla — /).first().click();
      const pencere = sayfa.getByRole("dialog", { name: /Sütunları eşle/ });
      await pencere.getByRole("list", { name: "Alanlar" }).waitFor({ timeout: 20000 });
      if (i === 0) await goruntu("2b-sutunlari-onayla");
      await pencere.getByRole("button", { name: "Kaydet ve tanı" }).click();
      await pencere.waitFor({ state: "hidden", timeout: 20000 });
    }
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 40000 });
    if (await sayfa.getByText("Onay gerekiyor", { exact: true }).count()) throw new Error("onaydan sonra hâlâ 'Onay gerekiyor' var");
    for (const kutu of await sayfa.getByRole("checkbox", { name: /satır olmadan yükle/ }).all()) await kutu.check();
    const n = await hazirSayisi();
    if (n !== 7) throw new Error(`hazır ${n}, beklenen 7 (satış raporunda bu döneme yazılacak satır yok)`);
    await bekle("Yüklenecek satır yok");
    await goruntu("2-hazir");
    return `${n} dosya hazır`;
  });
  await adim("Hepsini yükle: dosyalar sırayla yüklenir", async () => {
    await dugme(/Hepsini yükle/).click();
    await dugme("Evet, yükle").click();
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Yükleniyor…"), null, { timeout: 90000 });
    await sayfa.waitForTimeout(500);
    const yuklenen = await sayfa.getByText("Yüklendi", { exact: true }).count();
    const metin = await sayfa.locator("main").innerText();
    const hatalar = metin.split("\n").filter((x) => /yazılacak bir şey|Hata|hata:|yüklenemedi|reddedildi/i.test(x)).slice(0, 4);
    await goruntu("3-yuklendi");
    if (yuklenen < 7) throw new Error(`yüklenen rozet ${yuklenen}; ${hatalar.join(" | ")}`);
    return `yüklenen rozet/satır ${yuklenen}; bildirilen: ${hatalar.join(" | ").slice(0, 200) || "yok"}`;
  });
  await adim("Yüklenen veri sunucuda görünür", async () => {
    const rec = (await api("/api/v1/smm/receteler")).kayitlar.map((x) => x.ana_kod).sort();
    const kay = (await api("/api/v1/smm/donemler/1/veri")).kaynaklar.filter((x) => x.yuklendi).map((x) => x.kaynak).sort();
    const mal = await api("/api/v1/malzemeler?senaryo=1");
    const malSayisi = Array.isArray(mal) ? mal.length : (mal.kayitlar || []).length;
    for (const k of ["alim", "sayim", "uretim", "gider_mizan"]) if (!kay.includes(k)) throw new Error(`${k} yüklenmemiş: ${kay}`);
    if (rec.length !== 3) throw new Error(`reçete ${rec}`);
    if (malSayisi < 6) throw new Error(`malzeme ${malSayisi}`);
    return `reçete ${rec.length}, kaynaklar ${kay.join(",")}, malzeme ${malSayisi}`;
  });

  // ---------------------------------------------------------------- 2. gezinme ve temizleme
  await adim("Başka sayfaya gidip geri dönünce liste yerinde durur", async () => {
    await menu("Malzeme Fiyatları").click();
    await sayfa.getByRole("heading", { name: /Malzeme Fiyatları/ }).first().waitFor();
    await sayfa.goBack();
    await bekle("9 dosya");
    return `${await sayfa.getByText("Yüklendi", { exact: true }).count()} yüklendi işareti duruyor`;
  });
  await adim("Menüden gidip menüden dönünce de liste durur", async () => {
    await menu("Veri Aktar").click();
    await sayfa.getByRole("heading", { name: "Veri Aktar" }).waitFor();
    await menu("Dosya Yükle").click();
    await bekle("9 dosya");
  });
  await adim("Listeyi temizle listeyi boşaltır, veri durur", async () => {
    await temizle();
    const rec = (await api("/api/v1/smm/receteler")).kayitlar.length;
    if (rec !== 3) throw new Error("temizleme veriyi etkiledi");
  });
  await adim("Aynı dosyalar yeniden bırakılınca 'değişiklik yok' anlaşılır", async () => {
    await birak([karisik("Kitap1"), karisik("deneme")]);
    await bekle("2 dosya", 30000);
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 30000 });
    const metin = (await sayfa.locator("main").innerText()).replace(/\s+/g, " ");
    await goruntu("4-yeniden");
    const ipucu = (metin.match(/(Yazılacak değişiklik yok|0 yeni[^.]*|aynı[^.]{0,40})/gi) || []).slice(0, 3).join(" | ");
    await temizle();
    return ipucu || "durum metni bulunamadı (ekran görüntüsüne bak)";
  });

  // ---------------------------------------------------------------- 3. sütun eşleme
  await adim("Bilinmeyen başlıklı dosyada 'Sütunları eşle' çıkar", async () => {
    await birak([duz("12-fiyat-listesi-bilinmeyen-basliklar")]);
    await dugme(/Sütunları eşle/).waitFor({ timeout: 30000 });
  });
  await adim("Eşleme penceresi: tür seçilir, öneri gelir, zorunlu alanlar seçilmeden kaydet kapalı", async () => {
    await dugme(/Sütunları eşle/).click();
    await sayfa.getByRole("combobox", { name: "1. Bu dosya ne?" }).selectOption({ label: "Satın alma fiyat listesi → Veri Aktar › Satın alma fiyat listesi" });
    await bekle("2. Hangi sütun ne?");
    if (!(await dugme("Kaydet ve tanı").isDisabled())) throw new Error("zorunlu alanlar eksikken kaydet açık");
    const para = await sayfa.getByRole("combobox", { name: /^Para Birimi/ }).inputValue();
    await goruntu("5-esleme-penceresi");
    return `Para Birimi önerisi: ${await sayfa.getByRole("combobox", { name: /^Para Birimi/ }).locator("option:checked").innerText()} (${para})`;
  });
  await adim("Sütunlar seçilir, kaydedilir, dosya tanınır", async () => {
    await sayfa.getByRole("combobox", { name: /^Malzeme \*/ }).selectOption({ label: "Stk" });
    await sayfa.getByRole("combobox", { name: /^Bütçe Birim Fiyatları/ }).selectOption({ label: "Net" });
    await sayfa.getByRole("combobox", { name: /^Açıklama/ }).selectOption({ label: "Tanım" });
    await dugme("Kaydet ve tanı").click();
    await bekle("kayıtlı eşleme");
    await sayfa.getByText(/Kayıtlı sütun eşlemeleri \([1-9]\d*\)/).waitFor({ timeout: 20000 });
  });
  await adim("Aynı dosya yeniden bırakılınca sormadan tanınır", async () => {
    await temizle();
    await birak([duz("12-fiyat-listesi-bilinmeyen-basliklar")]);
    await bekle("kayıtlı eşlemeyle okundu", 30000);
    if ((await dugme(/Sütunları eşle/).count()) > 0) throw new Error("hâlâ eşleme istiyor");
  });
  await adim("Kayıtlı eşlemeyle tanınan dosya yüklenir", async () => {
    await kilidiAc();
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni", exact: true }).fill("Eşleme denemesi");
    await sayfa.waitForFunction(() => /Hepsini yükle \(1\)/.test(document.body.innerText), null, { timeout: 30000 });
    await dugme(/Hepsini yükle/).click();
    await dugme("Evet, yükle").click();
    await sayfa.waitForFunction(() => /1 yüklendi/.test(document.body.innerText), null, { timeout: 60000 });
    const fiyat = await api("/api/v1/malzemeler/99.10.001?senaryo=1").catch(() => null);
    return fiyat ? "malzeme 99.10.001 sunucuda var" : "";
  });
  await adim("Kayıtlı eşleme silinir; dosya yeniden tanınmaz olur", async () => {
    await temizle();
    await sayfa.getByText(/Kayıtlı sütun eşlemeleri \(\d+\)/).click();
    const silDugmesi = sayfa.getByRole("button", { name: "Eşlemeyi sil — Satın alma fiyat listesi" });
    await silDugmesi.first().click();
    const pencere = sayfa.getByRole("dialog");
    await pencere.getByRole("button", { name: /sil|evet/i }).last().click();
    await silDugmesi.waitFor({ state: "detached", timeout: 20000 });
    await birak([duz("12-fiyat-listesi-bilinmeyen-basliklar")]);
    await dugme(/Sütunları eşle/).waitFor({ timeout: 30000 });
    await temizle();
  });

  // ---------------------------------------------------------------- 4. bozuk dosyalar
  await adim("Boş ve Excel olmayan dosyalar açıklamayla reddedilir, sayfa bozulmaz", async () => {
    const bos = path.join(CIKTI, "bos" + UZ);
    const metin = path.join(CIKTI, "not" + UZ);
    fs.writeFileSync(bos, "");
    fs.writeFileSync(metin, "bu bir excel dosyasi degil");
    await birak([bos, metin, karisik("Kitap1")]);
    await bekle("3 dosya", 30000);
    const t = await sayfa.getByText("Tanınmadı", { exact: true }).count();
    if (t !== 2) throw new Error(`tanınmayan ${t}, beklenen 2`);
    const govde = await sayfa.locator("main").innerText();
    await goruntu("6-bozuk-dosyalar");
    await temizle();
    return /0 bayt/.test(govde) && /geçerli bir/.test(govde) ? "iki neden de yazıyor" : "neden metinleri eksik olabilir";
  });

  // ---------------------------------------------------------------- 5. toplu reçete
  await adim("Toplu reçete: önizleme sayıları ve uyarılar", async () => {
    await sayfa.goto(TABAN + "/recete-aktar?senaryo=1");
    await sayfa.getByRole("tab", { name: "Ürün reçetesi" }).click();
    await sayfa.getByRole("radio", { name: "Canias ürün ağacından toplu yükle" }).check();
    await sayfa.getByLabel("Canias ürün ağacı dosyası").setInputFiles(duz("10-urun-agaci-dokumu-toplu-recete"));
    await dugme("Önizle").click();
    await bekle("Toplam ürün");
    await bekle("doğrulanmalı");
    await goruntu("7-toplu-recete-onizleme");
  });
  await adim("Toplu reçete: reçete ağacı açılır", async () => {
    await dugme(/Reçete ağacını göster: 03\.001/).click();
    const bolge = sayfa.getByRole("region", { name: "Reçete ağacı: 03.001" });
    await bolge.getByText("Ara mamul").first().waitFor({ timeout: 20000 });
    const agac = await bolge.innerText();
    if (!/Ara mamul/.test(agac) || !/HM-1/.test(agac)) throw new Error("ağaç eksik");
  });
  await adim("Toplu reçete: yüklenir", async () => {
    await kilidiAc();
    await sayfa.getByRole("textbox", { name: "Değişiklik nedeni" }).fill("Toplu reçete denemesi");
    await dugme(/ürünün reçetesini yükle/).click();
    await dugme(/reçeteyi yükle/).click();
    await bekle("reçete yazıldı");
  });
  await adim("Toplu reçete: aynı dosya yeniden önizlenince 'mevcutla aynı' çıkar", async () => {
    await dugme("Önizle").click();
    await bekle("Toplam ürün");
    const o = await api("/api/v1/urunler/03.001/recete?senaryo=1").catch(() => null);
    const bolge = (await sayfa.getByRole("region", { name: "Ürün ağacı önizlemesi" }).innerText()).replace(/\s+/g, " ");
    const m = bolge.match(/Mevcutla aynı (\d+)/);
    if (!m || m[1] !== "1") throw new Error(`'Mevcutla aynı' ${m ? m[1] : "bulunamadı"}`);
    return o ? "reçete sunucuda" : "";
  });
  await adim("Toplu reçete: son yükleme geri alınır", async () => {
    await dugme("Geri al").click();
    const pencere = sayfa.getByRole("dialog");
    await pencere.getByRole("button", { name: /Geri al|Evet/ }).last().click();
    await sayfa.waitForTimeout(1500);
    await dugme("Önizle").click();
    await bekle("Toplam ürün");
    const bolge = (await sayfa.getByRole("region", { name: "Ürün ağacı önizlemesi" }).innerText()).replace(/\s+/g, " ");
    const m = bolge.match(/Mevcutla aynı (\d+)/);
    if (!m || m[1] !== "0") throw new Error(`geri alındıktan sonra 'Mevcutla aynı' ${m ? m[1] : "?"}`);
  });

  // ---------------------------------------------------------------- 6. SMM Reçeteler (mevcut ekran)
  await adim("SMM Reçeteler: BOMT05 raporu önizlenir (dünkü hata)", async () => {
    await sayfa.goto(TABAN + "/smm/receteler");
    await sayfa.getByLabel("Reçete dosyası").setInputFiles(duz("01-canias-urun-agaci-raporu-BOMT05"));
    await dugme("Önizle").click();
    await bekle(/Yalnız dosyadaki \d+ ürün güncellenecek/);
    await goruntu("8-smm-receteler-bomt05");
  });

  // ---------------------------------------------------------------- 7. dar ekran
  await adim("Dar ekranda (telefon genişliği) sayfa içeriği yana taşmaz", async () => {
    await sayfa.setViewportSize({ width: 390, height: 800 });
    await sayfa.goto(TABAN + "/dosya-yukle?senaryo=1");
    await sayfa.getByRole("heading", { name: "Dosya Yükle" }).waitFor();
    await birak([karisik("Kitap1"), karisik("Adsız"), karisik("satış raporu ekim")]);
    await bekle("3 dosya", 30000);
    await sayfa.waitForFunction(() => !document.body.innerText.includes("Okunuyor…"), null, { timeout: 30000 });
    const olcu = await sayfa.evaluate(() => {
      const ana = document.querySelector("main");
      return { sayfa: document.documentElement.scrollWidth - document.documentElement.clientWidth, icerik: ana ? ana.scrollWidth - ana.clientWidth : -1 };
    });
    await goruntu("9-dar-ekran");
    if (olcu.icerik > 2) throw new Error(`sayfa içeriği yana taşıyor: ${olcu.icerik} px`);
    return `içerik taşmıyor; üst çubuk kaynaklı sayfa taşması ${olcu.sayfa} px (uygulamanın genel üst çubuğu)`;
  });

  await tarayici.close();
  const kalan = sonuc.filter((x) => !x.tamam);
  console.log(`\n${sonuc.length - kalan.length} / ${sonuc.length} adım geçti`);
  const tekil = [...new Set(konsol)];
  console.log(`Tarayıcı konsol hatası: ${tekil.length}`);
  tekil.slice(0, 8).forEach((x) => console.log("  - " + x));
  console.log("Ekran görüntüleri: " + CIKTI);
  process.exit(kalan.length ? 1 : 0);
})();
