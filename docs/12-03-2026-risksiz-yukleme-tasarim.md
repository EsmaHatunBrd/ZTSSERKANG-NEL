# Risksiz yükleme: tahminle ya da eksikle hiçbir şey kendiliğinden yazılmaz

Tarih: 03.12.2026 · Durum: **onaylandı** (03.12.2026; kural 2 kararı: açık onay). Kural 1, 2 ve 3 uygulandı (04.12.2026, Plan 1); kural 4 (mutabakat) Plan 2'de.

**Plan 1b (04.12.2026) — bağımsız denetimde açık kalan üç kapı kapatıldı:**

- **Konumdan okuma da tahmindir (kural 1).** SMM aylık kaynaklarında "SMM Excel düzeni" (başlığı tanınmayan sütunun bilinen yerinden
  okunması) ve üretim adetlerinde "klasik düzen" (C-F ve H sütunları) artık `tahminli` sayılır: önizlemede uyarı, yazan istekte 422
  `tahmin_onayi`. Onay yine kayıtlı eşlemeyle bir kez verilir. Başlığı boş ama dolu sütun onaylanamaz; Excel'de başlık yazılmalıdır.
- **Satın alma / fiyat listesi, başlıksız I sütunu (kural 1).** Klasik düzende (A kod, F fiyat) başlığı boş I sütununda veri varsa
  "revize fiyat" konumdan okunur; bu da tahmindir (önizlemede uyarı, yazan istekte 422). Başlıksız sütun eşlemeyle onaylanamaz;
  Excel'de I sütununa başlık yazılır (örneğin "Revize Fiyat"). I boşsa ya da başlığı varsa onay istenmez. Tüm çalışma kitabı
  yüklemesi kapsam dışıdır.
- **Üretim adetleri (kural 2).** Okunamayan satır varsa `sorunlu_onay` olmadan 409; onay günlüğe "Üretim adetleri" kaydı olarak düşer.
- **SMM dönem kitabı (kural 2).** Aşağıdaki "kapsam dışı" notunun istisnası: sayı sütununda metin yazılmış hücreler 0 okunduğu için
  `sorunlu_onay` olmadan 409 (`alanlar.hucre = true`, sayı = hücre sayısı). Onay ekranı "N hücre 0 okunacak" der.

## Neden

Esnek Excel girişi dosyaları reddetmemek için iki şey yapıyor: başlığı tanımadığı sütunu **tahmin ediyor** ve okuyamadığı satırı
**atlayıp gerisini yüklüyor**. İkisi de ekranda sarı notla bildiriliyor, ama not okunmazsa:

- yanlış sütun yazılır (03.12.2026 incelemesinde "Yıl" sütunu stok adedi sanıldı; düzeltildi, ama aynı türden hata yine olabilir),
- alım, stok ya da reçete **eksik** girer ve maliyet sessizce düşük çıkar.

Hedef: kullanıcı açıkça "evet" demeden, tahmine dayanan ya da eksik kalan hiçbir veri veritabanına yazılmasın; yazılanla dosyadaki
arasındaki fark her yüklemede rakamla görünsün.

## Bugünkü durum

| Durum | Bugün | Risk |
|---|---|---|
| Dosya hiç tanınmadı | Yüklenmez; kullanıcı sütunları eşler | Yok |
| Sütun tahminle tanındı (ad benzerliği / içerik) | "Hazır" sayılır, notla yüklenir | Yanlış sütun yazılabilir |
| Dosyada okunamayan satır var | Satır atlanır, kalanı yüklenir | Veri eksik girer |
| Reçetede okunamayan bileşen var | Ürün işaretsiz gelir ama seçilebilir | Maliyet eksik |
| Dönem dışı satır, hizmet kodu | Atlanır, sayısı yazılır | Bilerek süzme; toplam görünmediği için doğrulanamıyor |

## Kurallar

### Kural 1 — Tahminle tanınan dosya "Onay gerekiyor" olur

- Tanıma ya da önizleme bir sütunu tahminle bulduysa dosyanın durumu **"Onay gerekiyor"** olur; "Hepsini yükle"ye girmez.
- Satırda "Sütunları onayla" düğmesi çıkar. Mevcut eşleme penceresi tahmin edilen sütunlar seçili açılır; kullanıcı kontrol edip
  "Kaydet ve tanı" der.
- Onay, mevcut **kayıtlı eşleme** olarak saklanır: aynı başlıklarla gelen dosya bir daha sorulmaz. Risk bir kez, bilen kişinin
  onayına bağlanır.
- Kayıtlı eşlemeyle okunan dosya bugünkü gibi "Hazır" olur (not düşer).
- Aynı kural dosyanın kendi ekranında da geçerlidir (Veri Girişi, Veri Aktar, Reçeteler): tahmin içeren önizlemede "Yükle" düğmesi
  kapalıdır, "Sütunları onayla" açıktır.

### Kural 2 — Okunamayan satırı olan dosya kendiliğinden yüklenmez

- Önizlemede sorunlu satır varsa durum **"N satır okunamadı"** (kırmızı) olur; "Hepsini yükle"ye girmez.
- İki yol sunulur:
  1. Dosyayı düzeltip yeniden bırakmak (önerilen).
  2. **"Bu N satır olmadan yükle"**: yalnız o dosya için açık onay. Onay penceresi atlanacak satırları (satır no, kod, neden) ve
     varsa tutar toplamını gösterir. Onay, kullanıcı ve satır sayısıyla değişiklik günlüğüne yazılır.
- Tam yasak seçilmedi: 03.12.2026'da denenen gerçek stok raporunda bile "Toplam Stok"u boş bir satır vardı; tam yasak o dosyayı hiç
  yüklenemez yapar ve "dosya reddediliyor" sorununu geri getirirdi.
- Sunucu tarafı: yükleme uçları `sorunlu_onay` alanı olmadan sorunlu satırlı dosyayı **409** ile reddeder (bugünkü satır kaybı
  onayıyla aynı düzen). Böylece kural yalnız arayüze güvenmez.

### Kural 3 — Eksik reçeteli ürün yüklenemez

- Toplu reçetede ağacında atlanan satır olan ürünün seçim kutusu **kapalıdır**; satırda nedeni yazar.
- Sunucu, böyle bir ürün seçilip gönderilirse isteği 422 ile reddeder.
- Burada "onaylayıp yükle" yolu yoktur: eksik reçete her hesapta yanlış maliyet üretir ve sonradan fark edilmesi zordur. Çare,
  Canias dökümünü düzeltip yeniden yüklemektir.

### Kural 4 — Her yüklemede mutabakat satırı

Önizlemede ve yükleme sonucunda dosyadaki toplam ile yazılan toplam yan yana gösterilir:

> Dosyada 881 satır · 4.512.300,00 TL → yazılacak 32 kalem · 2.373.767,00 TL
> Atlanan: 720 satır dönem dışı (1.985.400,00 TL) · 117 satır hizmet kodu (153.133,00 TL) · 0 satır okunamadı

- Kullanıcı (ve Serkan Bey) dosyanın toplamını Canias'taki toplamla, yazılanı ekrandaki toplamla karşılaştırabilir.
- **Denetim:** dosyadaki toplam = yazılan + atlananların toplamı olmalıdır. Tutmuyorsa (açıklanamayan fark) dosya "Hazır"
  sayılmaz ve fark kırmızı gösterilir.
- Tutarlar Decimal ile toplanır; gösterim `1.234.567,89 TL`.
- Tutar sütunu olmayan dosyalarda (reçete, üretim adetleri, sayım) mutabakat satır / kalem sayısı ve miktar toplamıyla yapılır.

## Kapsam

Kural 1, 2 ve 4 önizleme / yükleme yapan bütün okuyuculara uygulanır:

- SMM: alım, satış, iade, üretim, sayım, şahit numune, gider mizanı, stok mizanı, reçete dökümü
- Fiyat Çalışması: satın alma listesi, malzeme fiyat listesi, üretim adetleri, gider dağıtım, stokta kalan, satış geçmişi, liste fiyatları

Kural 3 yalnız toplu reçeteye (Canias ürün ağacından) uygulanır.

Kapsam dışı: tüm çalışma kitabı ve aylık SMM kitabı yüklemeleri (kendi akışları ve parite denetimleri var), hesap motoru.

## Teknik taslak

- **Önizleme özeti** (`YuklemeOzeti`) üç alan kazanır: `tahminli: bool`, `mutabakat` (dosyadaki / yazılacak / atlanan kalemler:
  her biri neden, satır sayısı, tutar ya da miktar toplamı) ve `mutabakat_tutuyor: bool`.
- **Atlama nedenleri** bugün serbest metin uyarılardır; her okuyucuda sabit bir neden koduna bağlanır (`donem_disi`,
  `hizmet_kodu`, `okunamadi`, `kalemi_yok` …) ve satır tutarı o nedene toplanır. En büyük iş kalemi budur: her okuyucu tek tek
  elden geçer.
- **Tahmin bilgisi** bugün uyarı metninden anlaşılıyor ("içeriğinden tanındı" yazısı aranıyor). Yapısal alana çevrilir; metin
  aramasına dayanan mevcut kod da buna geçirilir.
- **Yükleme uçları** `sorunlu_onay` alır; yoksa ve sorunlu satır varsa 409 döner. Tahminli dosyada kayıtlı eşleme yoksa 422 döner.
- **Arayüz:** Dosya Yükle'de iki yeni durum ("Onay gerekiyor", "N satır okunamadı"), mutabakat satırı bileşeni, eşleme
  penceresinin tanınmış dosyada da açılabilmesi; aynı bileşenler Veri Girişi, Veri Aktar ve Reçeteler ekranlarında kullanılır.

## Sıra ve tahmini iş

| Adım | İçerik | Büyüklük |
|---|---|---|
| 1 | Kural 3: eksik reçeteli ürün kilitli (sunucu + arayüz) | Küçük |
| 2 | Kural 2: sorunlu satırda açık onay (sunucu 409 + arayüz) | Orta |
| 3 | Kural 1: tahminli dosyada onay ve eşlemenin kaydı | Orta |
| 4 | Kural 4: mutabakat — önce SMM alım / satış / sayım, sonra diğer okuyucular | Büyük |

Her adım kendi testleriyle biter ve ayrı commit'lenir; 1-3 bittiğinde uygulama zaten "tahminle / eksikle yazmaz" hâle gelir,
4 bunu rakamla doğrulanabilir yapar.

## Test

- Her kural için sunucu testi: kural çiğnenerek gönderilen istek reddedilir, onayla gönderilen yazılır ve günlüğe düşer.
- Mutabakat: her okuyucu için "dosya toplamı = yazılan + atlanan" eşitliği, elle hesaplanmış küçük dosyalarla.
- Arayüz testleri: yeni durumlar, onay pencereleri, "Hepsini yükle" sayacı.
- Tarayıcı turu: Serkan Bey'in gerçek dosyalarıyla deneme sunucusunda (8051); mutabakat rakamları dosyadan elle doğrulanır.
- Excel paritesi: hesap mantığına dokunulmuyor; mevcut parite testleri değişmeden geçmelidir.

## Açık sorular

1. **Kural 2'de tam yasak mı, açık onay mı?** Belge açık onayı öneriyor. Tam yasak istenirse "Bu N satır olmadan yükle" yolu
   kaldırılır.
2. **Dönem dışı ve hizmet kodu satırları** bugün kural gereği atlanıyor. Mutabakat bunları rakamla gösterecek; ayrıca onay
   istenmeyecek. Muhasebe açısından doğru mu — doğrulanmalı (Serkan Bey).
3. **Mutabakattaki "dosya toplamı"** hangi sütundan alınmalı? Alımlarda bugün `Toplam Net(TL)` + masraflar kullanılıyor;
   Serkan Bey'in Canias'ta baktığı toplamla aynı sütun olduğu doğrulanmalı.
