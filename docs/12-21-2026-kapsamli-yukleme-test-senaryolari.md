# Kapsamlı Yükleme Testi — Senaryolar (21.12.2026)

66 uydurma Excel dosyasıyla, gerçek veriye dokunmadan, yükleme ekranlarının baştan sona denenmesi.
Aşağıdaki "beklenen" sütunları tahmin değildir: her dosya 21.12.2026'da test ortamında ekrana bırakıldı ve ekranda yazan buraya geçirildi.

## Başlamadan

| Ne | Nerede |
|---|---|
| Test ortamını aç | `12-21-2026-test-ortamini-ac.bat` (çift tık) |
| Test ortamını baştan kur | `12-21-2026-test-ortamini-sifirla.bat` |
| Test dosyaları | `test-dongusu\kullanici-testi\dosyalar\` (8 klasör) |
| Dosyaları yeniden üret | `scripts\12-21-2026-test-seti-uret.py` |

- Test ortamının adresi `http://127.0.0.1:8051`. Gerçek uygulama `8000`'dedir. **Test dosyalarını yalnız 8051'e bırakın**; adres çubuğunda 8051 yazdığını kontrol edin.
- Test ortamı boş başlar: yalnız Kasım 2026 dönemi ve "Kullanıcı testi" adlı bir çalışma vardır. Giriş istemez; üst bardan bir ad girmeniz yeterli.
- Turlar sırayla yapılır. **Tur 1 temel veriyi yükler; sonraki turların rakamları buna göre yazıldı.** Tur 2'den itibaren yalnız önizleyin, "Yükle"ye basmayın. Karışırsa sıfırla dosyasını çalıştırıp Tur 1'i yeniden yapın.
- Tur 2'den itibaren dosyaları **tek tek** bırakın (her dosyadan önce "Listeyi temizle"). Aynı yere giden iki dosya birlikte bırakılırsa ikisi de yüklenmez; bu ayrıca Senaryo 2.8'dir.
- Ekran: Maliyet Muhasebesi › Dosya Yükle. Farklı ekran gerekiyorsa senaryoda yazar.
- Her senaryoda bakılacak üç şey: (1) dosya ne olarak tanındı, (2) sayım satırı ("Dosyada … → yazılacak …") ve atlananlar, (3) onay ya da hata istedi mi.
- Kırmızı **"Fark var"** hiçbir senaryoda çıkmamalı. Çıkarsa ekran görüntüsü alın.

## Tur 1 — Temel yükleme (klasör `1-temiz-sablonlar`)

Amaç: boş bir kurulumu Excel şablonlarıyla sıfırdan doldurmak.

### 1.1 On altı dosyayı birlikte bırakın

| Dosya | Tanınan | Beklenen |
|---|---|---|
| 101 satın alma fiyat listesi | Şablon: satın alma fiyat listesi | Hazır · Dosyada 6 satır → yazılacak 6 kalem · 6 yeni malzeme, 6 yeni fiyat · not: 1 kalemde revize fiyat · Okunmayan sütunlar: Not |
| 102 ürün reçetesi | Şablon: ürün reçetesi | "Kendi ekranından yüklenir" (Adım 1.4) |
| 103 üretim adetleri | Şablon: üretim adetleri | Hazır · 3 satır · 45.000 → 3 kalem · 45.000 |
| 104 gider dağıtım | Şablon: gider dağıtım | Hazır · 11 gider havuzu değişecek, ambalaj sınıfı 0 → 5 |
| 105 malzeme fiyat listesi | Şablon: malzeme fiyat listesi | "Yazılacak değişiklik yok" · 4 satır sistemde fiyatı yok (önce 101 yüklenmeli) |
| 106 stokta kalan, 107 satış geçmişi, 108 liste fiyatları | Stokta kalan / Satış geçmişi / Liste fiyatları | Sorunlu satır: "ürün bulunamadı" (ürün kartı 102 ile açılır; Adım 1.5) |
| 109 Canias ürün ağacı dökümü | Şablon: Canias ürün ağacı | Hazır · 10 satır · 5,571 → 3 kalem (10 satır) · Okunmayan sütunlar: Fireli Miktar |
| 110 SMM alım-satış | Şablon: SMM alım-satış | Hazır · 5 satır · 512.001,00 TL → 3 kalem (5 satır) |
| 111 SMM iadeler | Şablon: SMM iadeler | Hazır · 2 satır · 7.140,00 TL → 2 kalem |
| 112 SMM üretim | Şablon: SMM üretim | Hazır · 3 satır · 40.000 → 3 kalem |
| 113 SMM sayım | Şablon: SMM sayım | Hazır · 5 satır · 14.668 → 5 kalem |
| 114 SMM şahit numune | Şablon: SMM şahit numune | Hazır · 2 satır · 36 → 2 kalem |
| 115 SMM gider mizanı | Şablon: SMM gider mizanı | Hazır · 7 satır · 3.055.000,00 TL → 5 kalem · 2.575.000,00 TL · atlanan: 2 satır kapsam dışı (480.000,00 TL) |
| 116 SMM stok mizanı | Şablon: SMM stok mizanı | Hazır · 5 satır · 9.466.894,84 TL → 5 kalem |

### 1.2 Yükleyin

"Düzenlemeyi aç" › "Evet, aç"; "Değişiklik nedeni"ne bir şey yazın; **"Hepsini yükle (11)"** › "Evet, yükle".
Beklenen: 101, 103, 104 ve 109–116 "Yüklendi" olur; sayım satırları "yazıldı" diye kalır. 102 ve 105–108 yüklenmez.

### 1.3 Aynı dosya ikinci kez

"Listeyi temizle", 101'i yeniden bırakın.
Beklenen: **"Yazılacak değişiklik yok"** · Dosyada 6 satır → yazılacak 0 kalem · atlanan: 6 satır değişiklik yok (mevcutla aynı).

### 1.4 Ürün reçetesi (kendi ekranı)

Fiyat Çalışması › Veri Aktar › "Ürün reçetesi" sekmesi. "Düzenlemeyi aç"; "Excel dosyası"na 102'yi seçin; "Önizle".
Beklenen: Ürün sayfaları (1): 001 · Test Berrak Turşu 370 ml · 99.03.001 · **Yeni ürün** · 7 satır.
Kutuyu işaretleyin, "Neden" yazın, "Uygula". Beklenen: Aktarım tamamlandı · Yeni reçete versiyonu 1 · Yeni açılan ürün 1.

### 1.5 Kalan dört dosya

Dosya Yükle'ye dönün, "Listeyi temizle", 105–108'i bırakın.

| Dosya | Beklenen |
|---|---|
| 105 | Hazır · 4 satır → 3 kalem · atlanan: 1 satır değişiklik yok · 3 değişen fiyat |
| 106 | Hazır · 1 satır → 1 kalem · 1 yeni |
| 107 | Hazır · 2 satır · 8.400 → 2 satır · 8.400 |
| 108 | Hazır · 3 satır → 3 satır · 3 yeni |

"Hepsini yükle" › "Evet, yükle". Beklenen: dördü de "Yüklendi".

Tur 1 bitti. Bundan sonra **yalnız önizleyin**.

## Tur 2 — Canias raporları (klasör `2-temiz-canias-raporlari`)

| No | Dosya | Tanınan | Beklenen |
|---|---|---|---|
| 2.1 | 201 alımlar detay | Canias Alımlar Detay | Hazır · 5 satır · 516.811,00 TL → 5 kalem · "Masraflar dahil edilsin mi?" Evet (+2.450,00 TL) · not: 2 kalem dönemde yok, yeni kart açılacak (99.11.001, 99.20.003). "Hayır" seçince toplam 514.361,00 TL olmalı. |
| 2.2 | 202 alımlar özet | Canias Alımlar Özet | Hazır · 3 satır · 444.151,00 TL → 3 kalem · masraf +2.150,00 TL · not: masraf birim başına TL kabul edildi (doğrulanmalı) |
| 2.3 | 203 satış raporu | Canias Satış Raporu | **"Yüklenecek satır yok"** · 2 satır · 505 → 0 · atlanan: 2 satır türü / mizan kodu boş |
| 2.4 | 203, tür girildikten sonra | | Maliyet Muhasebesi › Stok ve Envanter'de 99.10.001'i düzenleyip türünü "0001-Hammadde" yapın, 203'ü yeniden bırakın. Beklenen: 2 satır · 505 → 1 kalem · 500 · atlanan: 1 satır türü / mizan kodu boş (5) |
| 2.5 | 204 stok detay | Canias Stok Raporu Detay | Hazır · 4 satır · 11.618 → 3 kalem (4 satır) · not: tüm depolar toplandı (D1, D2) · not: 2 kalemin sayım değeri dosyada yok; yüklenirse sıfırlanır |
| 2.6 | 205 stok özet | Canias Stok Raporu Özet | Hazır · 3 satır · 11.618 → 3 kalem |
| 2.7 | 206 ürün ağacı raporu, 207 toplu reçete | BOMT05 / FINALLIST; TBLRESULT | 206: Hazır · 5 satır → 3 kalem (5 satır). 207: Hazır · 6 satır · 4,2 → 3 kalem · **not: 3 ürünün reçetesi dosyada yok; yüklenirse kalkar** |
| 2.8 | 201 ve 202 birlikte | | İkisinde de "Aynı yere iki dosya var; birini çıkarın. İkisi de yüklenmeyecek." |

## Tur 3 — Sütun farkları (klasör `3-sutun-farklari`)

| No | Dosya | Ne değişti | Beklenen |
|---|---|---|---|
| 3.1 | 301 | Alım raporunda sütunların sırası karışık | 201 ile aynı: Hazır · 516.811,00 TL → 5 kalem |
| 3.2 | 302 | İki fazla sütun (Onaylayan, İç Not) | 201 ile aynı; yükleme engellenmez |
| 3.3 | 303 | Masraf sütunları yok (isteğe bağlı) | Hazır · 5 satır · 514.361,00 TL → 5 kalem · masraf +0,00 TL |
| 3.4 | 304 | "Miktar" sütunu yok (zorunlu) | **Tanınmadı** · görülen başlıklar listelenir · "Sütunları eşle" düğmesi |
| 3.5 | 305 | "Malzeme" (kod) sütunu yok | Tanınmadı · "Sütunları eşle" |
| 3.6 | 306 | Fiyat listesinde başlıklar bambaşka (Stok Kodu, Tanım, Döviz, Birim Fiyat) | Tanınmadı · "Sütunları eşle" |
| 3.7 | 307 | Fiyat listesinde "Para Birimi" yok | **Tanınmadı** · "Sütunları eşle" (Bulgu 2) |
| 3.8 | 308 | Fiyat sütunları yok | Tanınmadı |
| 3.9 | 309 | İki sayı sütunu (Liste, Net), adlar tanıdık değil | Tanınmadı · "Sütunları eşle". Eşleyin: tür "Satın alma fiyat listesi"; Stk → Malzeme, Tanım → Açıklama, Dvz → Para Birimi, Net → fiyat. Kaydedince dosya tanınmalı ve önizlemeye girmeli. |
| 3.10 | 310 | Sayımda başlıklar farklı (Kod, Ad, Sayılan) | "Kendi ekranından yüklenir" · başlıklar birden çok türe uyuyor (Sayım / Üretim adetleri) |
| 3.11 | 311 | Fiyat listesinde benzer adlar (Malzeme Kodu, Malzeme Adı, Birim Fiyat) | Hazır · Satın alma fiyat listesi olarak tanınır · 6 satır → 3 kalem · atlanan: 3 satır değişiklik yok |

3.9'daki eşleme adımlarını bu turda yeniden denemedim (02.12.2026'da denenmişti). Eşlemeyi kaydederseniz, sonradan Dosya Yükle'deki "Kayıtlı eşlemeler"den silebilirsiniz.

## Tur 4 — Satır sorunları (klasör `4-satir-sorunlari`)

| No | Dosya | İçindeki sorun | Beklenen |
|---|---|---|---|
| 4.1 | 401 | 1 satır Ekim tarihli, 1 satır hizmet kodu (H.NAK) | Hazır · 7 satır · 523.711,00 TL → 5 kalem · 516.811,00 TL · atlanan: 1 satır dönem dışı (1.900,00 TL) · 1 satır hizmet kodu (5.000,00 TL). Onay istemez. |
| 4.2 | 402 | Aynı malzemenin üç ayrı alışı | Hazır · 4 satır · 235.860,00 TL → 2 kalem (4 satır) |
| 4.3 | 403 | Bir satırda miktar "abc", birinde tutar "x" | "2 satır okunamadı" · 5 satır · 309.811,00 TL → 3 kalem · 305.551,00 TL · atlanan: 2 satır okunamadı (4.260,00 TL) · **"Bu 2 satır olmadan yükle" onay kutusu** |
| 4.4 | 404 | Bir satırın malzeme kodu boş | 5 satır · 516.811,00 TL → 4 kalem · 512.160,00 TL · atlanan: 1 satır kodu boş (4.651,00 TL) · onay kutusu |
| 4.5 | 405 | Stok özetinde okunamayan miktar, sıfır stoklu kartsız kod, "Genel Toplam" satırı | "1 satır okunamadı" · 3 satır · 2.100 → 1 kalem · 2.100 · atlanan: stoku 0 ve dönemde kalemi yok · okunamadı · toplam satırı (2.100) · not: dosyada 1 kayıt, mevcut veride 5; ayrıca onay istenecek |
| 4.6 | 406 | Satışta dönem dışı, eksi miktar, kartsız kod | (Senaryo 2.4'teki tür girildiyse) 4 satır · 536 → 1 kalem · 500 · atlanan: dönem dışı (40) · dönemde kalemi yok (1) · miktarı eksi (−5) |
| 4.7 | 407 | Gider mizanında alt hesap, yinelenen hesap, kodsuz satır, okunamayan tutar | "1 satır okunamadı" · 7 satır · 10.037,00 TL → 3 kalem · 5.010,00 TL · atlanan: kapsam dışı (5,00) · yinelenen (7,00) · kodu boş (5.015,00) · okunamadı · onay kutusu |
| 4.8 | 408 | Reçete dökümünde kodu boş ve okunamayan satır | 4 satır · 3,7 → 2 kalem · 0,7 · atlanan: kodu boş (3) · okunamadı · onay kutusu · not: 3 ürünün reçetesi dosyada yok; yüklenirse kalkar |
| 4.9 | 409 | Ürün ağacı raporunda bozuk seviye | 6 satır → 3 kalem (5 satır) · atlanan: 1 satır okunamadı · onay kutusu |
| 4.10 | 410 | Üretim adetlerinde yinelenen kod, kodsuz satır, okunamayan değer | 5 satır · 340 → 2 kalem · 140 · atlanan: yinelenen (60) · kodu boş (140) · okunamadı · onay kutusu |
| 4.11 | 411 | Fiyat listesinde "abc" fiyat, eksi fiyat, yinelenen kod, ara toplam | **"2 sorunlu satır"** · 10 satır → 4 kalem · atlanan: 2 değişiklik yok · 1 yinelenen · 1 kodu boş · 2 okunamadı · "Tek hatalı satırda dosyanın tamamı reddedilir" (yüklenemez) |
| 4.12 | 412, 413, 414 | Kartı olmayan ürün içeren stokta kalan / satış geçmişi / liste fiyatı | Üçü de sorunlu satır: "ürün bulunamadı"; dosyanın tamamı reddedilir. 413'te ayrıca "2 satır zaten kayıtlı (8.400)". |

## Tur 5 — Biçim sorunları (klasör `5-bicim-sorunlari`)

| No | Dosya | Biçim | Beklenen |
|---|---|---|---|
| 5.1 | 501 | Fiyatlar metin: "18,50" | Hazır · doğru okunur · 6 satır → 3 kalem (311 ile aynı) |
| 5.2 | 502 | Binlik ayraçlı metin: "1.234,56" | Hazır · 7 satır → 4 kalem · 1 yeni malzeme; fiyatı 1.234,56 okunur |
| 5.3 | 503 | Tarihler metin: "12.11.2026" | 201 ile aynı; dönem içi sayılır |
| 5.4 | 504 | Başlık 4. satırda (üstte şirket adı ve açıklama) | Hazır · 6 satır → 3 kalem |
| 5.5 | 505 | Her veri satırından sonra boş satır | Hazır · 6 satır → 3 kalem |
| 5.6 | 506 | Liste ikinci sayfada, ilk sayfa kapak | Hazır · 6 satır → 3 kalem |
| 5.7 | 507 | Yalnız başlık, veri yok | "Okunamadı" · Dosyada okunabilen malzeme satırı yok; mevcut veri değiştirilmedi |
| 5.8 | 508 | Bomboş kitap | Tanınmadı |
| 5.9 | 509 | Sonda "TOPLAM" satırı | **Hatalı davranış (Bulgu 1):** Hazır · 7 satır → 4 kalem · "1 yeni malzeme". O yeni malzeme "TOPLAM" satırıdır. Yüklemeyin. |
| 5.10 | 510 | CSV | Tanınmadı · "Yalnız .xlsx dosyaları tanınır" |

## Tur 6 — Tanınmayan dosyalar (klasör `6-taninmayan`)

| No | Dosya | Beklenen |
|---|---|---|
| 6.1 | 601 personel listesi | Tanınmadı · başlıklar listelenir · "Sütunları eşle" çıkar ama eşlenecek bir karşılığı yoktur; eşlemeyin |
| 6.2 | 602 banka ekstresi | Tanınmadı · aynı |
| 6.3 | 603 SMM kitabı iskeleti | "Kendi ekranından yüklenir" · Aylık SMM kitabı; Maliyet Muhasebesi › Dönemler › SMM Excel'inden yükle |
| 6.4 | 604 serbest metin | Tanınmadı; "Sütunları eşle" çıkmaz |

Dördünde de hiçbir şey yazılmaz.

## Tur 7 — Düzeltilmiş dosya (klasör `7-tekrar-ve-duzeltme`)

| No | Dosya | Beklenen |
|---|---|---|
| 7.1 | 701 (101'in düzeltilmişi: hıyar 21,00; yeni malzeme 99.20.005) | Hazır · 7 satır → 4 kalem · 1 yeni malzeme, 1 yeni fiyat, 3 değişen fiyat, 3 aynı |
| 7.2 | 702 (201'in düzeltilmişi: hıyar 12.500 kg) | Hazır · 5 satır · 526.411,00 TL → 5 kalem |

İsterseniz 7.1'i yükleyip Veri Aktar › Satın alma fiyat listesi ekranındaki "Geri al" ile geri almayı da deneyin (bu adımı ben denemedim).

## Tur 8 — Reçete (klasör `8-recete`)

| No | Dosya | Beklenen |
|---|---|---|
| 8.1 | 801 (ara mamulün kendi ağacı dosyada yok) | Hazır · 8 satır · 4,461 → 2 kalem · not: 1 ürünün reçetesi dosyada yok; yüklenirse kalkar |
| 8.2 | 802 (bir bileşenin miktarı okunamıyor) | "1 satır okunamadı" · 10 satır · 4,521 → 3 kalem (9 satır) · onay kutusu |

## Testte bulduklarım

| No | Bulgu | Önem | Senaryo |
|---|---|---|---|
| 1 | Satın alma fiyat listesinin sonundaki "TOPLAM" satırı **yeni malzeme** olarak okunuyor (kod "TOPLAM", fiyat = toplam). Sayım tutuyor, onay istenmiyor. | Hata; düzeltilmeli | 5.9 |
| 2 | Bir sütun eksik olunca uygulama hangi sütunun eksik olduğunu söylemiyor, "Tanınmadı" diyor. Fiyat listesinde isteğe bağlı "Para Birimi" eksikliği bile tanınmayı engelliyor. | Kullanım zorluğu | 3.4, 3.5, 3.7, 3.8 |
| 3 | Şablonların örnek verileri birbiriyle uyumsuz: stokta kalan, satış geçmişi ve liste fiyatı şablonları, reçete şablonunda olmayan ürünlere (99.03.002, 99.03.003) atıf yapıyor; örnekler olduğu gibi yüklenince reddediliyor. | Küçük | 4.12 |
| 4 | "Okunmayan sütunlar" listesinde şablonların yer tutucu "—" sütunu da ad olarak görünüyor. | Görsel | 1.1 (110, 112, 114–116) |
| 5 | Canias Alımlar Özet'te "Toplam Masraf (TL)" birim başına sayılıp miktarla çarpılıyor. Sütun aslında satır toplamıysa masraf çok büyük çıkar. | Muhasebeye sorulmalı | 2.2 |
| 6 | Canias ürün ağacı dökümü (TBLRESULT) yüklenince dosyada olmayan ürünlerin reçetesi **kalkıyor**; ekran bunu not olarak söylüyor ama ayrı onay istemiyor. | Bilinmesi gereken davranış | 2.7, 4.8, 8.1 |
| 7 | CSV ve .xls kabul edilmiyor; mesaj açık. | Bilgi | 5.10 |

Bu turda hiçbir dosyada "Fark var" çıkmadı ve sayfa hatası oluşmadı.

## Sonuç çizelgesi

Her tur için: beklenenle aynı mı, farklıysa ne gördünüz.

| Tur | Aynı mı | Not |
|---|---|---|
| 1 Temel yükleme | | |
| 2 Canias raporları | | |
| 3 Sütun farkları | | |
| 4 Satır sorunları | | |
| 5 Biçim sorunları | | |
| 6 Tanınmayan | | |
| 7 Düzeltilmiş dosya | | |
| 8 Reçete | | |
