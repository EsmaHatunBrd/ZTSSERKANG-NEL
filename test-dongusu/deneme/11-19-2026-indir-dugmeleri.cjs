// Her sayfadaki indirme / Excel / PDF / yazdırma düğme ve bağlantılarını listeler (8048 test sunucusu, direktor).
const { chromium } = require("../../frontend/node_modules/@playwright/test");
const A = "http://127.0.0.1:8048";
const FIYAT = ["/genel-bakis", "/yonetim-ozeti", "/urunler/03.99.001", "/teklifler", "/ya-olursa", "/zam-etkisi", "/kur-riski", "/karlilik", "/hedef-fiyat",
  "/liste-calismasi", "/fiyat-egilimi", "/onemli-malzemeler", "/butce-gerceklesen", "/karsilastirma", "/arsiv", "/veri-girisi", "/recete-aktar", "/fiyatlar",
  "/parametreler", "/gider", "/uretim-adetleri", "/satis-gecmisi", "/veri-kontrolu", "/gunluk"];
const SMM = ["/smm", "/smm/veri", "/smm/stok", "/smm/uretim", "/smm/sarf-farki", "/smm/ozet", "/smm/receteler", "/smm/sureler"];
const RX = /indir|excel|pdf|yazdır|aktar|\.xlsx|şablon/i;
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await p.goto(A + "/");
  await p.getByLabel("Kullanıcı adı").fill("direktor");
  await p.getByLabel("Şifre").fill("Deneme2026!");
  await p.getByRole("button", { name: "Giriş yap" }).click();
  await p.waitForTimeout(1500);
  for (const [baslik, yollar, ek] of [["FİYAT ÇALIŞMASI", FIYAT, "?senaryo=2"], ["SMM", SMM, ""]]) {
    console.log(`\n### ${baslik}`);
    for (const y of yollar) {
      await p.goto(A + y + ek);
      await p.waitForLoadState("networkidle").catch(() => {});
      await p.waitForTimeout(1500);
      // sekmeli sayfalarda (Veri Aktar) tüm sekmeleri gez
      const sekmeler = await p.locator("main [role=tab]").allInnerTexts();
      const bulunan = new Set();
      const topla = async () => {
        const els = await p.locator("main button, main a").all();
        for (const e of els) {
          const t = ((await e.innerText().catch(() => "")) || (await e.getAttribute("aria-label")) || "").replace(/\s+/g, " ").trim();
          const href = (await e.getAttribute("href")) || "";
          if (t && (RX.test(t) || /\.xlsx|\.pdf|disa-aktar|sablon/.test(href)) && !/yükle|Yükle/.test(t)) bulunan.add(t.slice(0, 60));
        }
      };
      await topla();
      for (const s of sekmeler) {
        await p.locator("main [role=tab]", { hasText: s }).first().click().catch(() => {});
        await p.waitForTimeout(500);
        await topla();
      }
      console.log(`${y}: ${[...bulunan].join(" | ") || "—"}`);
    }
  }
  await b.close();
})();
