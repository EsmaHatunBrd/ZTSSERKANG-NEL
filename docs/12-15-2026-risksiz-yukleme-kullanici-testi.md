# Risksiz yükleme: kullanıcı testi (gerçek dosya, yalnız önizleme)

Tarih: 15.12.2026 · Süre: yaklaşık 15 dakika · Kod: `8ce1be2` (Plan 2 kapanışı)

Amaç: yeni sayım satırının gerçek uygulamada, gerçek ürün kartlarıyla doğru göründüğünü görmek.
**Bu testte hiçbir şey yazılmaz:** yalnız önizlemeye bakılır, "Yükle" / "Uygula" düğmesine basılmaz.

## Hazırlık

1. Proje klasöründe `11-13-2026-uygulamayi-ac.bat` dosyasına çift tıklayın. Tarayıcıda `http://127.0.0.1:8000` açılır.
2. Giriş yapın.
3. Test dosyaları: `ornek\12-03-2026-serkan-bey-gercek-dosyalar\` klasöründeki sekiz dosya.

## Her önizlemede bakılacak üç şey

- **Sayım satırı var mı?** "Dosyada … satır → yazılacak … · Atlanan: …" satırı çıkmalı.
- **Kırmızı "Açıklanamayan fark" uyarısı var mı?** Olmamalı. Çıkarsa ekran görüntüsü alın, o dosyayı yüklemeyin.
- **Atlanan sayıları size mantıklı geliyor mu?** Örneğin "dönem dışı" sayısı seçtiğiniz aya göre beklediğiniz gibi mi?

## Adımlar

"Dosyada" sütunundaki rakamlar dosyanın kendisinden gelir; hangi dönemi ya da çalışmayı seçerseniz seçin aynı çıkmalıdır.
"Yazılacak" ve "Atlanan" rakamları seçtiğiniz döneme ve sistemdeki kartlara göre değişir; onları siz not edin.

### A. Maliyet Muhasebesi › Dosya Yükle

Dönem olarak dosyaların ait olduğu ayı seçin, sonra dosyaları sürükleyip bırakın (birden çok dosya aynı anda bırakılabilir).

| # | Dosya | Beklenen "Dosyada" | Gördüğünüz yazılacak / atlanan | Fark uyarısı? |
|---|---|---|---|---|
| 1 | `2-alımlar-detay` | 881 satır · 93.177.194,96 TL (masraf dahil) | | |
| 2 | `3-stok-raporu-detay` | 1.673 satır · 2.131.789,715 | | |
| 3 | `4-satış-raporu` | 705 satır · 2.531.072 | | |
| 4 | `1-Reçete` | 5.216 satır; altında "Okunmayan sütunlar: Fireli Miktar" | | |

Ek kontroller:

- 1. dosyada masraf seçimini "Hayır" yapın: "Dosyada" ve "yazılacak" tutarları birlikte düşmeli.
- 2. dosyada 1 okunamayan satır bekleniyor ("1 satır okunamadı"). Bu, yükleme anında onay isteyecektir; normal.
- `5-alımlar-özet` (782 satır) ve `6-stok-raporu-özet` (2.559 satır) aynı ekrandan ayrıca denenebilir. Alımlar Özet'te hizmet satırlarının
  tutarı çok büyük görünür (44,2 milyar TL); bu bilinen bir durumdur ve Serkan Bey'e sorulacaklar arasındadır.

### B. Maliyet Muhasebesi › Reçeteler

| # | Dosya | Beklenen | Gördüğünüz | Fark uyarısı? |
|---|---|---|---|---|
| 5 | `1-Reçete` → "Önizle" | Sayım satırı bu ekranda da çıkmalı: 5.216 satır, "Okunmayan sütunlar: Fireli Miktar" | | |

### C. Veri Aktar (Fiyat Çalışması)

Önce çalışmayı (senaryoyu) seçin. Bu ekranlarda önizleme için "Değişiklik nedeni" alanına bir şey yazmanız gerekebilir; yazmanız bir şey kaydetmez.

| # | Bölüm | Dosya | Beklenen "Dosyada" | Gördüğünüz yazılacak / atlanan | Fark uyarısı? |
|---|---|---|---|---|---|
| 6 | Fiyat listesi | `2-alımlar-detay` | 881 satır | | |
| 7 | Stokta kalan | `3-stok-raporu-detay` | 1.673 satır · 2.131.789,715 | | |
| 8 | Satış geçmişi | `4-satış-raporu` | 705 satır · 2.531.072 | | |

Bu üç adım en önemlileri: deneme ortamında ürün kartı olmadığı için "yazılacak / değişiklik yok / elle korunan / kartı yok"
dağılımı yalnız burada, gerçek kartlarla görülebilir.

- 6. adımda atlananlar içinde "seçilmedi (son alış değil)" büyük bir sayı olacaktır: her malzemenin yalnız son alışı alınır.
- 7. ve 8. adımda "sistemde kartı yok" çıkan satırlar hammadde, palet gibi ürün kartı olmayan kodlardır.

## Sonucu nasıl değerlendirirsiniz

| Gördüğünüz | Anlamı | Ne yapmalı |
|---|---|---|
| Sayım satırı var, kırmızı uyarı yok, "Dosyada" rakamı tablodakiyle aynı | Geçti | Bir şey yapmayın |
| "Dosyada" rakamı tablodakinden farklı | Dosya farklı okunuyor | Ekran görüntüsüyle bildirin |
| Kırmızı "Açıklanamayan fark" | Okuma hatası; dosya zaten yüklenemez | Ekran görüntüsüyle bildirin |
| Sayım satırı hiç yok | O ekranda sayım gösterilmiyor | Hangi ekran olduğunu bildirin |
| Atlanan sayısı beklediğinizden çok yüksek | Dönem ya da kart eksikliği olabilir | Nedeni ve sayıyı bildirin |

## Bu test neyi kapsamaz

- Gerçek yükleme (yazma) ve "son yüklemeyi geri al". Bunlar otomatik testlerle ve deneme sunucusunda denendi; gerçek veride
  ilk yüklemeyi önizleme rakamları doğru göründükten sonra yapın.
- İade, üretim, şahit numune, gider ve stok mizanı dosyaları: klasörde bu dosyaların gerçek örneği yok.
- Veri Aktar'daki iki toplu reçete yüklemesi: bu ekranlarda sayım satırı yoktur (kapsam dışı).
