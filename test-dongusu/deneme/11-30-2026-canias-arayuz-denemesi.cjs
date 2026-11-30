// Serkan Bey'in Canias raporlarıyla arayüz denemesi: her yükleme ekranında dosyayı seç → Önizle → önizleme görünüyor mu, uygulama
// düğmesi açık mı (8048 test sunucusu, muhasebe1). Dosyalar: docs/ozel/11-30-2026-serkan-bey-canias-ornekleri (git dışı).
// Ekran görüntüleri gerçek veri içerebileceği için docs/ozel altına yazılır. Yükleme UYGULANMAZ (yalnız önizleme).
const { chromium } = require("../../frontend/node_modules/@playwright/test");
const fs = require("fs");
const path = require("path");
const A = "http://127.0.0.1:8048";
const D = path.join(__dirname, "../../docs/ozel/11-30-2026-serkan-bey-canias-ornekleri");
const dosya = (parca) => path.join(D, fs.readdirSync(D).find((f) => f.includes(parca) && f.endsWith("-metinden.xlsx")));
const yaz = (ad, ok, not = "") => console.log(`${ok ? "GEÇTİ" : "KALDI"} · ${ad}${not ? " · " + not : ""}`);

async function kilidiAc(p) {
  const ac = p.getByRole("button", { name: "Düzenlemeyi aç" });
  if (await ac.count()) {
    await ac.first().click();
    await p.getByRole("button", { name: "Evet, aç" }).click();
    await p.waitForTimeout(800);
  }
}

async function smm(p, kaynak, parca, ekran) {
  await p.getByLabel(`${kaynak} dosyası`).setInputFiles(dosya(parca));
  await p.getByRole("button", { name: `Önizle — ${kaynak}` }).click();
  const b = p.getByRole("region", { name: "Önizleme" });
  try {
    await b.waitFor({ timeout: 60000 });
    const metin = (await b.innerText()).replace(/\s+/g, " ");
    const uygula = await b.getByRole("button", { name: /Uygula/ }).isEnabled();
    // Satış: test veritabanında raporun 150/151 kodları yok -> "0 kalem" ve Uygula kapalı beklenir (canlı veride kalemler eşleşir)
    const beklenen = kaynak.startsWith("Satışlar") ? /Dosyada 0 kalem/.test(metin) && !uygula : uygula;
    yaz(`SMM ${kaynak} · ${parca} önizleme`, /Canias/.test(metin) && beklenen, `Uygula açık: ${uygula} · ${metin.slice(0, 140)}`);
  } catch (e) {
    const hata = (await p.locator("[role=alert]").allInnerTexts()).join(" | ");
    yaz(`SMM ${kaynak} · ${parca} önizleme`, kaynak === "Satışlar" && /zorunlu değil|kalemi/.test(hata), hata.slice(0, 200) || String(e).slice(0, 120));
  }
  await p.screenshot({ path: path.join(D, `11-30-2026-ekran-${ekran}.png`), fullPage: true });
  const vazgec = p.getByRole("button", { name: "Vazgeç" });
  if (await vazgec.count()) await vazgec.first().click();
  await p.waitForTimeout(500);
}

(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  await p.goto(A + "/");
  await p.getByLabel("Kullanıcı adı").fill("muhasebe1");
  await p.getByLabel("Şifre").fill("Deneme2026!");
  await p.getByRole("button", { name: "Giriş yap" }).click();
  await p.waitForTimeout(1500);

  // ---- SMM › Veri Girişi
  await p.goto(A + "/smm/veri");
  await p.waitForTimeout(2500);
  await kilidiAc(p);
  await smm(p, "Alımlar", "özet", "smm-alim-ozet");
  await smm(p, "Alımlar", "detay", "smm-alim-detay");
  await smm(p, "Satışlar (hammadde / yarı mamul)", "satış", "smm-satis");
  await smm(p, "Sayım (dönem sonu stok)", "stok-raporu-detay", "smm-sayim");

  // ---- Fiyat Çalışması › Satış Geçmişi
  await p.goto(A + "/satis-gecmisi?senaryo=2");
  await p.waitForTimeout(2000);
  await kilidiAc(p);
  await p.locator("main input[type=file]").first().setInputFiles(dosya("satış"));
  await p.getByRole("button", { name: "Önizle", exact: true }).first().click();
  try {
    const o = p.getByRole("region", { name: "Önizleme" });
    await o.waitFor({ timeout: 60000 });
    const metin = (await o.innerText()).replace(/\s+/g, " ");
    yaz("Satış Geçmişi önizleme", /Canias Satış Raporu düzeni tanındı/.test(metin), metin.slice(0, 160));
  } catch (e) {
    yaz("Satış Geçmişi önizleme", false, String(e).slice(0, 120));
  }
  await p.screenshot({ path: path.join(D, "11-30-2026-ekran-satis-gecmisi.png"), fullPage: true });

  // ---- Fiyat Çalışması › Malzeme Fiyatları › Fiyat listesi yükle (Alımlar Detay)
  await p.goto(A + "/fiyatlar?senaryo=2");
  await p.waitForTimeout(2000);
  await kilidiAc(p);
  await p.getByRole("button", { name: /Fiyat listesi yükle/ }).click();
  const dlg = p.getByRole("dialog");
  await dlg.locator("input[type=file]").setInputFiles(dosya("detay"));
  await dlg.getByRole("button", { name: "Önizle", exact: true }).click();
  await p.waitForTimeout(5000);
  const dm = (await dlg.innerText()).replace(/\s+/g, " ");
  yaz("Fiyat listesi önizleme (Alımlar Detay)", /Canias/.test(dm) && /son alış/i.test(dm), dm.slice(0, 180));
  await p.screenshot({ path: path.join(D, "11-30-2026-ekran-fiyat-listesi.png"), fullPage: true });
  await p.keyboard.press("Escape");

  // ---- Fiyat Çalışması › Veri Aktar › Stokta kalan (Stok Raporu Detay)
  await p.goto(A + "/recete-aktar?senaryo=2");
  await p.waitForTimeout(2000);
  await kilidiAc(p);
  await p.getByRole("tab", { name: "Stokta kalan" }).click();
  await p.waitForTimeout(800);
  await p.locator("main input[type=file]").first().setInputFiles(dosya("stok-raporu-detay"));
  await p.getByRole("button", { name: /Önizle/ }).first().click();
  await p.waitForTimeout(6000);
  const sm = (await p.locator("main").innerText()).replace(/\s+/g, " ");
  yaz("Stokta kalan önizleme (Stok Raporu Detay)", /Rapor PB/.test(sm) && !/Hata:/.test(sm), (sm.match(/Canias[^.]*\./) || [""])[0].slice(0, 160));
  await p.screenshot({ path: path.join(D, "11-30-2026-ekran-stokta-kalan.png"), fullPage: true });
  await b.close();
})();
