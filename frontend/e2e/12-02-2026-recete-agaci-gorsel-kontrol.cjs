/**
 * Görsel kontrol betiği (test değildir; Playwright koşusuna girmez): "Canias ürün ağacından toplu reçete" akışını, API'yi
 * tarayıcıda taklit ederek (gerçek backend ve veri olmadan, uydurma 600 ürünle) gezer ve ekran görüntüsü alır.
 *
 * Kullanım (frontend/ klasöründen):
 *   1) npx vite --host 127.0.0.1 --port 5191 --strictPort
 *   2) node e2e/12-02-2026-recete-agaci-gorsel-kontrol.cjs
 * Çıktı: test-results/12-02-2026-recete-agaci/*.png
 */
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const out = path.resolve(__dirname, "..", "test-results", "12-02-2026-recete-agaci");
fs.mkdirSync(out, { recursive: true });

const durumlar = ["yeni_urun", "recetesiz", "recetesiz", "farkli", "ayni", "recetesiz"];
const urunler = Array.from({ length: 600 }, (_, i) => {
  const durum = durumlar[i % durumlar.length];
  const sira = String(i + 1).padStart(4, "0");
  return {
    kod: `03.${sira}`,
    ad: `Deneme Ürünü ${i + 1} 720 ml`,
    durum,
    satir_sayisi: 10 + (i % 15),
    secili: durum === "yeni_urun" || durum === "recetesiz",
    kartsiz_malzeme: i % 7 === 0 ? 2 : 0,
    yari_mamuller: [`02.${sira}`],
    yari_mamul_kodu: `02.${sira}`,
    alternatif: "",
    mevcut_satir_sayisi: durum === "farkli" || durum === "ayni" ? 9 + (i % 15) : null,
  };
});
const say = (d) => urunler.filter((u) => u.durum === d).length;
const onizleme = {
  bicim: "tblresult",
  urunler,
  hatali: [
    { kod: "03.9001", ad: "Deneme Döngülü Ürün", mesaj: "Ürün ağacında döngü var" },
    { kod: "03.9002", ad: "Deneme Eksi Miktar", mesaj: "Eksi miktarlı satır var" },
  ],
  sayilar: {
    urun: 602,
    yeni_urun: say("yeni_urun"),
    recetesiz: say("recetesiz"),
    ayni: say("ayni"),
    farkli: say("farkli"),
    sorunlu: 2,
    yari_mamulsuz: 0,
    cok_yari_mamullu: 0,
    kartsiz_malzeme: 14,
    dosyadaki_urun_agaci: 1800,
  },
  kartsiz_malzemeler: ["20.5001", "20.5002", "20.5003", "10.0412"],
  ornek: null,
  ayrinti: null,
  ozet: {
    okunan: 14200,
    yeni: 300,
    degisen: 100,
    ayni: 100,
    silinecek: 0,
    atlanan: 2,
    sorunlu: [],
    uyarilar: [
      "Canias reçetesi bütçe reçetesiyle aynı olmayabilir — doğrulanmalı.",
      "Fire oranları Canias'tan alındı; bütçe fire kurallarıyla karşılaştırılmalı.",
      "14 malzemenin kartı yok.",
    ],
  },
};
const satir = (seviye, malzeme_kodu, ad, miktar, birim, fire_override, dugum_tipi) => ({
  seviye,
  malzeme_kodu,
  ad,
  miktar,
  birim,
  fire_override,
  dugum_tipi,
});
const ayrinti = {
  kod: "03.0004",
  ad: "Deneme Ürünü 4 720 ml",
  satirlar: [
    satir(0, "02.0004", "Deneme Dolum Yarı Mamul", "1", "AD", "0", "ara_mamul"),
    satir(1, "01.0100", "Deneme Hammadde", "0.45", "KG", "0.05", "yaprak"),
    satir(1, "01.0200", "Deneme Salamura", "0.27", "LT", "0.02", "ara_mamul"),
    satir(2, "01.0210", "Deneme Tuz", "0.0125", "KG", "0", "yaprak"),
    satir(0, "20.0010", "Deneme Cam Kavanoz", "1", "AD", "0.01", "yaprak"),
  ],
};

(async () => {
  const b = await chromium.launch();
  const sayfa = await b.newPage({ viewport: { width: 1366, height: 900 } });
  const hatalar = [];
  sayfa.on("console", (m) => m.type() === "error" && hatalar.push(m.text()));
  sayfa.on("pageerror", (e) => hatalar.push(String(e)));
  await sayfa.addInitScript(() => {
    localStorage.setItem("fiyat-calismasi.kullanici", "Deneme");
    sessionStorage.setItem("fiyat-calismasi.duzenleme-acik-bitis", String(Date.now() + 3600000));
  });
  await sayfa.route("**/api/v1/**", (r) => {
    const p = new URL(r.request().url()).pathname;
    const j = (g) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(g) });
    if (p.endsWith("/kimlik/ben")) return j({ giris_zorunlu: false, kullanici: null });
    if (p.endsWith("/senaryolar"))
      return j({
        kayitlar: [{ id: 1, sezon_ad: "2026-2027", tur: "fiyat_calismasi", ad: "Deneme", kilitli: false, urun_sayisi: 3 }],
        toplam: 1,
      });
    if (p.endsWith("/recete-agaci/onizle")) {
      const govde = r.request().postData() || "";
      return j(govde.includes('name="ayrinti"') ? { ...onizleme, ayrinti } : onizleme);
    }
    if (p.endsWith("/recete-agaci/uygula"))
      return j({
        uygulanan: Array.from({ length: 499 }, (_, i) => ({ kod: `03.${i}`, versiyon: 1, yeni_urun: i < 100 })),
        yeni_urun: 100,
        atlanan: ["03.0005"],
      });
    if (p.endsWith("/son-yukleme")) return j({ son: null });
    return j(r.request().method() === "GET" ? { kayitlar: [], toplam: 0 } : {});
  });

  const cek = (ad, secenek = {}) => sayfa.screenshot({ path: path.join(out, ad), ...secenek });
  await sayfa.goto("http://127.0.0.1:5191/recete-aktar?senaryo=1");

  await sayfa.getByRole("tab", { name: "Ürün reçetesi" }).click();
  await cek("1-secim.png");
  await sayfa.getByRole("radio", { name: "Canias ürün ağacından toplu yükle" }).check();
  await sayfa
    .getByLabel("Canias ürün ağacı dosyası")
    .setInputFiles({ name: ["urun-agaci", "xlsx"].join("."), mimeType: "application/octet-stream", buffer: Buffer.from("x") });
  let t = Date.now();
  await sayfa.getByRole("button", { name: "Önizle" }).click();
  await sayfa.getByRole("region", { name: "Ürün ağacı önizlemesi" }).waitFor();
  console.log("önizleme çizimi (ms):", Date.now() - t);
  await cek("2-onizleme.png", { fullPage: true });
  t = Date.now();
  await sayfa.getByRole("button", { name: "Farklı olanları da seç" }).click();
  await sayfa.getByText("Seçili 500 ürün").waitFor();
  console.log("toplu seçim (ms):", Date.now() - t);
  await sayfa.getByRole("button", { name: "Reçete ağacını göster: 03.0004" }).click();
  await sayfa.getByText("Deneme Tuz").waitFor();
  await sayfa.getByRole("table", { name: "Ürün ağacındaki ürünler" }).screenshot({ path: path.join(out, "3-agac.png") });
  await sayfa.getByLabel("Değişiklik nedeni").fill("Canias ürün ağacı ilk yükleme");
  const yukle = sayfa.getByRole("button", { name: "500 ürünün reçetesini yükle" });
  await yukle.scrollIntoViewIfNeeded();
  await cek("4-alt.png");
  await yukle.click();
  await sayfa.getByRole("dialog").waitFor();
  await cek("5-onay.png");
  await sayfa.getByRole("button", { name: "500 reçeteyi yükle" }).click();
  await sayfa.getByRole("region", { name: "Yükleme sonucu" }).waitFor();
  await cek("6-sonuc.png");

  // Koyu tema + dar ekran
  await sayfa.evaluate(() => document.documentElement.classList.add("dark"));
  await sayfa.setViewportSize({ width: 420, height: 900 });
  await sayfa.getByRole("button", { name: "Önizle" }).click();
  await sayfa.getByRole("region", { name: "Ürün ağacı önizlemesi" }).waitFor();
  await cek("7-koyu-dar.png", { fullPage: true });
  const tasma = await sayfa.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  console.log("dar ekranda yatay taşma (px):", tasma);
  console.log("konsol hataları:", JSON.stringify(hatalar.slice(0, 5)));
  await b.close();
})().catch((e) => {
  console.error("HATA", e);
  process.exit(1);
});
