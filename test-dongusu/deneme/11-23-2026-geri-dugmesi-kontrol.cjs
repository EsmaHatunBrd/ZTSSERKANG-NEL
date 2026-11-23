// Geri düğmesi ve analiz girdilerinin korunması: Ya olursa'da %8 kur → ürüne git → Geri → değerler ve sonuç yerinde mi (8048 test sunucusu).
const { chromium } = require("../../frontend/node_modules/@playwright/test");
const A = "http://127.0.0.1:8048";
const yaz = (ad, ok, not = "") => console.log(`${ok ? "GEÇTİ" : "KALDI"} · ${ad}${not ? " · " + not : ""}`);
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await p.goto(A + "/");
  await p.getByLabel("Kullanıcı adı").fill("muhasebe1");
  await p.getByLabel("Şifre").fill("Deneme2026!");
  await p.getByRole("button", { name: "Giriş yap" }).click();
  await p.waitForTimeout(1500);
  yaz("girişten sonraki ilk sayfada Geri yok", (await p.getByRole("button", { name: "Geri" }).count()) === 0);

  // Menüden Analiz › Ya olursa
  await p.getByRole("link", { name: "Analiz" }).first().click();
  await p.waitForTimeout(1500);
  await p.getByLabel("Döviz kuru değişimi (%)").fill("8");
  await p.getByRole("button", { name: "Hesapla" }).click();
  await p.waitForTimeout(4000);
  const adres1 = p.url();
  yaz("Hesapla değerleri adrese yazdı", /kur=8/.test(adres1), adres1.replace(A, ""));
  const sonuc1 = (await p.locator("main table tbody tr").first().innerText()).replace(/\s+/g, " ");
  await p.screenshot({ path: __dirname + "/geri-1-ya-olursa.png" });

  // Listeden ürüne
  await p.locator("main table tbody tr").first().click();
  await p.waitForTimeout(3000);
  yaz("ürün ekranına gidildi", /\/urunler\//.test(p.url()), p.url().replace(A, ""));
  const baglanti = p.getByRole("link", { name: /Geri: Ya olursa/ });
  yaz("ürün ekranında 'Geri: Ya olursa' bağlantısı var", (await baglanti.count()) > 0);
  yaz("üst çubukta Geri düğmesi var", (await p.getByRole("button", { name: "Geri" }).count()) > 0);
  await p.screenshot({ path: __dirname + "/geri-2-urun.png" });

  // Üst çubuktaki Geri ile dön
  await p.getByRole("button", { name: "Geri" }).click();
  await p.waitForTimeout(4000);
  const kutu = await p.getByLabel("Döviz kuru değişimi (%)").inputValue();
  const sonuc2 = (await p.locator("main table tbody tr").first().innerText().catch(() => "")).replace(/\s+/g, " ");
  yaz("Geri ile dönünce kur kutusu dolu", kutu === "8", `kutu: "${kutu}"`);
  yaz("Geri ile dönünce sonuç aynı", sonuc2 === sonuc1, sonuc2.slice(0, 80));
  await p.screenshot({ path: __dirname + "/geri-3-donus.png" });

  // Ürüne tekrar git, bu kez 'Geri: Ya olursa' bağlantısıyla dön
  await p.locator("main table tbody tr").first().click();
  await p.waitForTimeout(3000);
  await p.getByRole("link", { name: /Geri: Ya olursa/ }).click();
  await p.waitForTimeout(4000);
  yaz("'Geri: Ya olursa' bağlantısıyla dönünce kutu dolu", (await p.getByLabel("Döviz kuru değişimi (%)").inputValue()) === "8");

  // SMM alanında da Geri var mı
  await p.goto(A + "/smm");
  await p.waitForTimeout(1500);
  await p.getByRole("link", { name: "Stok ve Envanter" }).first().click();
  await p.waitForTimeout(1500);
  yaz("SMM alanında Geri düğmesi var", (await p.getByRole("button", { name: "Geri" }).count()) > 0);
  await b.close();
})();
