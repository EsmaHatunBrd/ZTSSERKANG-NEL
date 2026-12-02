# Esnek Excel girişi: tasarım (02.12.2026)

Durum: tasarım kullanıcı tarafından onaylandı (02.12.2026). Uygulama planı ayrı belgede.
Okuyucu: bu repoda geliştirme yapan kişi ve Claude Code oturumu. Önce `CLAUDE.md` okunur.

## Sorun

Uygulamada 16 şablon ve yaklaşık 15 ayrı yükleme ekranı var. Kullanıcı (Serkan Bey) üç yerde tıkanıyor:

1. Elindeki dosyayı şablona uydurmak zorunda kalıyor.
2. Hangi dosyanın hangi ekrana gideceğini bulup dosyaları tek tek yüklüyor.
3. Dosya reddedildiğinde ne yapacağını bilmiyor.

Somut örnek (01.12.2026): SMM › Reçeteler ekranına Canias'ın `BOMT05` ürün ağacı raporu (sayfa `FINALLIST`) yüklendi. Ekran yalnız `TBLRESULT` dökümünü tanıdığı için "şu sütunlar bulunamadı: Malzeme Kodu, Tüketim Malzeme Kodu, Tüketim Miktarı, Fire Oranı" hatası verdi. Aynı bilgi, farklı Canias raporu.

Serkan Bey dosyaları açıklamasız, olduğu gibi gönderiyor; örnek dosya ricalarına cevap gelmiyor. Bu yüzden kullanıcı şablona değil, uygulama kullanıcının dosyasına uyacak.

## Hedef

- Kullanıcı elindeki dosyaları birlikte bırakır; uygulama her birini içeriğinden tanır ve doğru yere yönlendirir.
- Aynı veri türü için birden fazla dosya biçimi tanınır.
- Tanınmayan dosya hata ile bitmez; eşleme ekranına düşer ve eşleme hatırlanır.
- Yeni bir biçim eklemek küçük, bağımsız bir iştir.

Kapsam dışı: Canias web servisi (sonradan aynı hatta eklenir), mevcut yükleme ekranlarının kaldırılması, şablonların silinmesi.

## Dört katman

Bir dosya ilk katmanda çözülmezse bir sonrakine düşer.

### 1. Tanıma

Her veri türünün bir ya da daha çok **bilinen biçimi** vardır. Biçim, dosya adına bakılmadan içerikten tanınır: sayfa adları ve başlık satırındaki zorunlu başlıklar (imza).

| Veri türü | Bilinen biçimler | Hedef |
|---|---|---|
| Ürün ağacı | `TBLRESULT` (düz liste), `FINALLIST` (seviyeli ağaç, BOMT05) | SMM › Reçeteler |
| Alımlar | Canias Alımlar Detay (`TBLDTLRESULT`), Alımlar Özet (`TBLSMRRESULT`) | SMM › dönem › Alımlar |
| Stok | Canias Stok Raporu Detay (`IASINVITEMLIST`), Özet (Pivot) | SMM › dönem › Sayım; Fiyat Çalışması › Stokta kalan |
| Satış | Canias Satış Raporu (`IASSALHEADLIST`) | SMM › dönem › Satışlar; Satış Geçmişi |
| Fiyat Çalışması kitabı | Tüm kitap | Veri Aktar › Tüm çalışma kitabı |
| SMM dönem kitabı | Tüm kitap | SMM › Dönemler › Excel'den yükle |
| Şablonlar 01–16 | Gizli `_sablon` kimlik sayfası | Şablonun kendi ekranı |

Bir dosya iki hedefe uyuyorsa (örneğin stok raporu) kullanıcıya hedef sorulur. Hiçbir biçime uymuyorsa 3. katmana düşer.

### 2. Esnek okuma

Tanınan dosyada şunlar önemsizdir: sütun sırası, fazladan sütunlar, başlığın kaçıncı satırda olduğu (ilk 30 satır), sayfa adı, büyük/küçük harf, Türkçe harf, boşluk ve noktalama. Metin olarak yazılmış sayılar çevrilir. Çevrilemeyen hücre 0 sayılmaz; satır sorunlu listesine düşer ve yazılmaz, dosyanın kalanı yüklenir. Bu davranış `excel_ortak.py` ve `yukleme_guvenligi.py` içinde bugün de var; yeni biçimler aynı yardımcıları kullanır.

### 3. Eşleme ekranı

Tanınmayan düz tablolar içindir. Uygulama dosyanın sayfalarını ve ilk satırlarını gösterir, veri türü ve sütun eşlemesi için tahminini önceden doldurur (eş anlamlı başlıklar üzerinden). Kullanıcı düzeltir ve onaylar.

Eşleme kaydedilir: veri türü, sayfa adı, başlık satırı, başlık → alan haritası. Kayıtta yalnız başlık adları bulunur, dosya içeriği bulunmaz. Aynı başlık kümesi yeniden geldiğinde dosya 1. katmanda kendiliğinden tanınır. Kaydedilmiş eşlemeler listelenebilir ve silinebilir.

### 4. Yeni biçim eklemek

Yapısı farklı olan dosyalar (seviyeli ağaç, sabit hücre düzeni) eşlemeyle çözülmez; okuyucu gerekir. Her biçim tek dosyalık bir tanımdır. Yeni rapor geldiğinde yalnız o tanım ve testi eklenir.

## Bileşenler

**`backend/servisler/dosya_tanima/`** (yeni paket)
- `bicim.py`: `Bicim` tanımı. Alanları: `kimlik`, `tur`, `ad`, `tani(wb) -> bool` (imza denetimi), `oku(wb) -> (satirlar, ozet)` (türün standart satır biçimine çevirir).
- `bicimler/`: her bilinen biçim için bir modül. Mevcut okuyucular (`smm_recete_servisi.dosya_oku`, `canias_rapor_okuyucu`, `satis_okuyucu`) buraya sarmalanır; mantıkları değişmez.
- `kayit.py`: biçimlerin listesi ve `tani(wb) -> list[Bicim]`.
- `eslesme.py`: kaydedilmiş eşlemelerden çalışan genel düz tablo biçimi.

**Veri türü → hedef.** Her tür için bir uygulayıcı: standart satırları alır, mevcut servisin önizleme ve yükleme işlevini çağırır. Mevcut servislerde "dosyayı oku" ile "satırları uygula" ayrılır; ekranların bugünkü davranışı değişmez.

**API** (`backend/api/toplu_yukleme.py`)
- `POST /api/v1/toplu-yukleme/tani`: birden çok dosya alır. Her dosya için tanınan biçim, hedef seçenekleri, gereken ek bilgi (dönem gibi), önizleme özeti ve sorunlu satırlar döner. Tanınmayan dosya için sayfalar, ilk satırlar ve eşleme tahmini döner.
- `POST /api/v1/toplu-yukleme/uygula`: dosyalar ve kullanıcının seçimleri yeniden gönderilir. Sunucu dosyayı iki istek arasında saklamaz.
- `GET | POST | DELETE /api/v1/toplu-yukleme/eslemeler`: kaydedilmiş eşlemeler.
- Yetki: her dosya için hedef ekranın bugünkü rol kuralı geçerlidir.

**Veri modeli.** Yeni tablo `DosyaEslemesi`: `tur`, `sayfa`, `baslik_satiri`, `baslik_imzasi` (normalize başlık kümesi), `harita` (JSON), `olusturan`, `olusturma_zamani`.

**Arayüz.** Yeni sayfa **Dosya Yükle** (ana menü). Dosyalar birlikte bırakılır; her dosya bir satır olur: dosya adı, ne olarak tanındığı, nereye gideceği, durum (hazır / sorunlu satır sayısı / eşleme gerekiyor / ek bilgi gerekiyor). Satır açılınca önizleme özeti ve sorunlu satırlar görünür. "Hepsini yükle" tek onayla çalışır; her yükleme kendi "son yüklemeyi geri al" kaydını oluşturur. Mevcut yükleme ekranları yerinde kalır.

## `FINALLIST` (BOMT05) okuyucusu

Sütunlar: Ü.Ağacı Sev, Ürün Ağacı Tipi, Malzeme, Açıklama, Alternatif Numarası, Miktar, Miktar Br., Seçenek Açıklaması, Statu.

Yapı: her üst kalem için bir **başlık satırı** (ilk sütunda malzeme kodu, tip `0 - ...`), ardından o kalemin **alt satırları** (ilk sütunda seviye numarası, yaprak kalemlerde `*` eki). Alt seviyedeki yarı mamul ve salamuralar dosyanın devamında kendi başlık satırlarıyla açılır.

Okuma kuralı: her başlık satırı bir ana ürün, altındaki satırlar onun tüketim satırlarıdır. Ana ürün başına miktar = alt satır miktarı ÷ başlık satırı miktarı (Decimal). Böylece çıktı `TBLRESULT` okuyucusunun ürettiği satır biçimiyle aynıdır ve SMM › Reçeteler'in mevcut önizleme, yükleme ve geri alma akışı aynen kullanılır.

Doğrulandı (02.12.2026, aynı beş ürün `TBLRESULT` dökümüyle karşılaştırıldı):
- Alt satır miktarları en üst mamulün bir birimi başınadır; üst kalem miktarına bölünce dökümdeki miktar çıkar (firesiz satırlar birebir: 0,003 · 0,01 · 0,0123 · 0,105 · 0,04).
- Raporda fire sütunu yok; miktarlar fire dahildir. Fireli satırlarda `FINALLIST` miktarı = döküm miktarı × (1 + fire) (örnek: 0,1875 × 1,0417 = 0,19531875). Fire 0 yazılır; toplam tüketim dökümle aynıdır, yalnız fire oranı ayrı görünmez.
- Rapor yuvarlanmış değer verdiği için bölme sonucu dökümden çok az sapar (0,0100000345 ve 0,01 gibi).

Doğrulanmalı:
- `*` işaretinin "alt ağacı yok" anlamına geldiği varsayılmıştır (okuma kuralını etkilemez).
- Dosya tek ürün içeriyorsa yükleme "tüm reçeteleri değiştir" olarak değil, yalnız dosyadaki ürünleri güncelleyerek çalışmalıdır. Mevcut satır kaybı denetimi (yarıdan az satır → onay) bunun için yeterli değildir; bu biçimde varsayılan davranış "yalnız dosyadaki ürünler"dir.

## Hata davranışı

- Tanınmayan dosya: eşleme ekranı. Eşleme de yapılamıyorsa (düz tablo değil) "Bu dosya biçimi henüz tanınmıyor" mesajı ve görülen sayfa adları ile başlıklar; bu bilgi yeni biçim tanımı yazmak için yeterlidir.
- `.xls`, şifreli ya da bozuk dosya: dosya satırında açıklamalı hata; diğer dosyalar etkilenmez.
- Boş dosya hiçbir zaman veri silmez.
- Bir dosyanın yüklemesi başarısız olursa diğerleri yüklenir; sonuç dosya dosya raporlanır.

## Test

- Her biçim için sentetik örnek dosya testte kodla üretilir (şirket dosyaları repoya girmez): tanıma, okuma, sorunlu satır.
- Tanıma çakışma testi: her örnek dosya yalnız kendi biçimiyle eşleşir.
- Eşleme: kaydet, yeniden tanı, sil.
- Mevcut pytest ve vitest takımları ile Excel parite testleri değişmeden geçer.
- Her fazın sonunda Serkan Bey'in gönderdiği gerçek dosyalarla elle uçtan uca deneme.

## Fazlar

1. Tanıma hattı, Dosya Yükle ekranı, `FINALLIST` okuyucusu.
2. Eşleme ekranı ve eşlemenin hatırlanması.
3. Fiyat Çalışması'na ürün ağacından toplu reçete (`docs/12-01-2026-devir-notu-diger-bilgisayar.md` içindeki plan; `FINALLIST` ağacı seviyeleri doğrudan verdiği için tercih edilen kaynak).
