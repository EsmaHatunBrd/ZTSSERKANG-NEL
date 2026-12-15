# Risksiz yükleme — Plan 2: mutabakat satırı (kural 4)

Tarih: 04.12.2026 · Durum: **onaylandı** (04.12.2026); adım 2a-2e uygulandı; 2f bağımsız denetimi yapıldı, bulguları 2g'de düzeltildi (15.12.2026) · Tasarım: `docs/12-03-2026-risksiz-yukleme-tasarim.md` (Kural 4)

## Amaç

Her önizlemede ve yükleme sonucunda dosyadaki toplam ile yazılan toplam yan yana görünsün; aradaki fark neden neden açıklansın.
Açıklanamayan fark varsa dosya yüklenmesin.

> Dosyada 881 satır · 4.512.300,00 TL → yazılacak 32 kalem · 2.373.767,00 TL
> Atlanan: 720 satır dönem dışı (1.985.400,00 TL) · 117 satır hizmet kodu (153.133,00 TL) · 0 satır okunamadı

## Bugünkü durum (04.12.2026 envanteri)

- Hiçbir okuyucu dosyanın toplamını tutmuyor. Yalnız SMM alım okuyucusu tutar topluyor, o da yalnız yazılacak kalemler için.
- Okuyucuların yarısı bazı satırları sayaca hiç girmeden eliyor: dönem dışı satış satırı, toplam satırı, yinelenen hesap / blok,
  kartı olmayan kod, son tarih dışındaki alım satırı.
- `atlanan` sayacı yer yer satır, yer yer kod sayıyor; aynı kutuda karışıyor.
- Önizleme özeti üç yerde kuruluyor ama alanları aynı: `yukleme_guvenligi.ozet()`, `smm_excel_okuyucu.Ozet`, şema `YuklemeOzeti`
  (SMM reçete önizlemesi alanları kopyalıyor, ayrıca güncellenmeli).

## Tasarım kararları

1. **Tek yardımcı: `backend/servisler/mutabakat.py`.** `Mutabakat(birim)` nesnesi üç şey toplar: `yaz(deger)`, `atla(neden, deger)`,
   ve okuyucudan bağımsız `ham_toplam(satirlar, sutun)`. Değerler Decimal'dir; float kullanılmaz.
2. **Dosya toplamı okuyucudan bağımsız hesaplanır.** Başlık satırının altındaki bütün satırlarda ilgili sütunun sayı hücreleri ayrı
   bir geçişle toplanır. Denetim şudur: `ham toplam = yazılacak + bütün atlananlar`. Okuyucu bir satırı sessizce elerse toplam
   tutmaz ve hata görünür olur. Kuralın asıl güvencesi budur.
3. **Her satır tam bir kutuya düşer:** yazılacak ya da bir atlama nedeni. Sabit neden kodları:
   `donem_disi`, `hizmet_kodu`, `okunamadi`, `kodu_bos`, `miktari_bos`, `karti_yok`, `sifir_fiyat`, `sifir_miktar`,
   `yinelenen`, `toplam_satiri`, `kapsam_disi` (uygun olmayan hesap / tür), `secilmedi` (son alış dışındaki satırlar).
   Boş satır ve araya giren başlık satırı sayılmaz. Toplam satırı ayrı kutudur; "dosyada" rakamına katılmaz ama denetime girer.
4. **Birim okuyucuya göre:** tutar sütunu olanlarda TL (alım, iade, mizanlar), olmayanlarda miktar (satış, sayım, üretim, şahit,
   reçete, üretim adetleri, stokta kalan) ya da yalnız satır sayısı (satın alma / fiyat listesi, liste fiyatları).
5. **Tutarı okunamayan satır** dosya toplamına giremez; "tutarı okunamayan N satır" diye ayrı gösterilir ve zaten kural 2'nin
   onayına tabidir.
6. **Özet şeması:** `YuklemeOzeti.mutabakat` = `{birim, dosyada: {satir, toplam}, yazilacak: {kalem, toplam},
   atlanan: [{neden, etiket, satir, toplam}], fark: {satir, toplam}, tutuyor}`. Mutabakatı henüz olmayan okuyucuda alan `null` kalır.
7. **Fark varsa yüklenmez.** Arayüzde durum "Fark var" (kırmızı) olur, "Hepsini yükle"ye girmez. Sunucu yazan isteği 422
   `mutabakat_farki` ile reddeder; kural yalnız arayüze dayanmaz. Bu durumda onaylayıp geçme yolu yoktur: fark okuyucudaki bir
   hatayı gösterir, düzeltilmesi gerekir.
8. **Okunmayan sütunlar** özetin altında bilgi notu olarak yazılır ("Okunmayan sütunlar: Ambar Çıkan X, …"); onay istemez.
9. **Hesap mantığına dokunulmaz.** Yazılan veri değişmez, yalnız sayılır. Mevcut Excel parite testleri değişmeden geçmelidir.

## Adımlar

Her adım kendi testleriyle biter ve ayrı commit'lenir.

| Adım | İçerik | Büyüklük |
|---|---|---|
| 2a | Altyapı (`mutabakat.py`, şema, `YuklemeOzetiKutusu`'nda mutabakat satırı, "Fark var" durumu, sunucu 422) + SMM alım (Canias ve şablon) | Orta |
| 2b | SMM satış ve sayım (kod bazında elenen satırların satıra / miktara bağlanması dahil) | Orta |
| 2c | SMM iade, üretim, şahit numune, gider mizanı, stok mizanı, reçete dökümü (TBLRESULT ve FINALLIST) | Orta |
| 2d | Fiyat Çalışması: satın alma, fiyat listesi (Canias Alımlar Detay dahil), üretim adetleri, stokta kalan, satış geçmişi, liste fiyatları | Büyük |
| 2e | Okunmayan sütunlar notu; yükleme sonucunda mutabakat; günlüğe mutabakat rakamları | Küçük |
| 2f | Doğrulama: tam backend ve frontend testleri, tarayıcıda kullanıcı turu (8051), kontrolcu denetimi | — |

**2a notları (04.12.2026):**

- Şablon / SMM Excel düzenindeki kalem dosyaları (alım, iade, üretim, sayım, şahit) aynı okuyucuyu paylaştığı için mutabakatı 2a'da
  birlikte aldı; 2b-2c'de bunlar için yalnız Canias biçimleri, mizanlar ve reçete dökümü kalır.
- Yükleme sonucunda da mutabakat döner ("yazıldı" diye gösterilir).
- Kullanıcı turunda bulunan tutarsızlık giderildi: Canias Alımlar raporunda masraf seçimi ("Evet / Hayır") değişince önizleme
  yenilenmiyordu; ekranda görünen toplam yazılandan farklı olabiliyordu. Artık Dosya Yükle ve Veri Girişi önizlemesi seçime göre
  yeniden istenir.

**2b notları (04.12.2026):**

- Canias Stok Raporu (Özet / Detay) ve Canias Satış Raporu miktar toplamıyla mutabakat verir. Kod bazında toplanan / elenen satırlar
  satır sayısına geri bağlandı (ör. iki depo satırı birbirini götürüp stoku 0 çıkan, dönemde kalemi olmayan kod: 2 satır).
- Yeni neden kodları: `sifir_kartsiz`, `mamul`, `turu_bos`, `eksi_miktar`. Önceden yalnız uyarı metninde geçen ya da hiç sayılmayan
  satırlar (dönem dışı satış, mamul, kalemi olmayan kod, 'Genel Toplam') artık rakamla görünür.
- Satış Raporu'nda okunan sütunlarının hepsi boş olan satırlar "veri içermeyen satır" sayılır; ekranda gösterilmez, denetime girer.

**2c notları (07.12.2026):**

- Gider mizanı ve stok mizanı Bakiye sütunuyla (TL) mutabakat verir. Önceden hiç sayılmayan satırlar rakamla görünür: kapsam dışı
  hesaplar (gider mizanında alt hesaplar ve 3 haneli olmayanlar, stok mizanında 15 ile başlamayanlar), yinelenen hesap, hesap kodu
  boş satır. "Dosyada" toplamı satırların düz toplamıdır; alt hesaplar ana hesabın içinde olduğu için mizanın genel toplamı değildir.
- Canias ürün ağacı dökümü (TBLRESULT) Tüketim Miktarı toplamıyla mutabakat verir. Ürün başlık satırları veri satırı sayılmaz.
  Ürün kodu ya da tüketim kodu boş olup miktarı dolu satır önceden sessizce başlık sayılıp geçiliyordu; artık "kodu boş" diye
  rakamla görünür (yazılan veri değişmedi; bkz. açık soru 3).
- Ürün ağacı raporu (BOMT05 / FINALLIST) yalnız satır sayısıyla mutabakat verir: miktarlar üst kalemin miktarına bölünerek yazıldığı
  için sütun toplamı yazılanla karşılaştırılamaz. Aynı ürünün ikinci açılımı ve altındaki satırlar "yinelenen" kutusuna düşer.
- Reçete yüklemesinde de açıklanamayan fark 422 `mutabakat_farki` ile reddedilir; yükleme sonucunda mutabakat "yazıldı" diye görünür.

**2d notları (10.12.2026):** Fiyat Çalışması okuyucuları. Yazılan veri değişmedi; arayüzde değişiklik gerekmedi (özet kutusu ve
Dosya Yükle mutabakatı zaten gösteriyordu).

| Dosya | Birim | Kutular |
|---|---|---|
| Fiyat listesi (şablon / S.ALMA BF) | satır | yazılacak; değişiklik yok; elle girilmiş fiyat korundu; sistemde fiyatı yok; fiyatı boş; yinelenen; kodu boş; okunamadı |
| Fiyat listesi (Canias Alımlar Detay) | satır | yazılacak (son alış gününün satırları); seçilmedi (önceki alışlar); kartı yok; fiyatı / miktarı sıfır; kodu boş; okunamadı |
| Satın alma (Veri Aktar) | satır | yazılacak; değişiklik yok; yinelenen; kodu boş; okunamadı |
| Üretim adetleri | miktar (Hedef Üretim) | yazılacak; değişiklik yok; yinelenen; kodu boş; okunamadı |
| Stokta kalan (şablon) | satır | yazılacak; değişiklik yok; hatalı |
| Stokta kalan (Canias Stok Raporu Detay) | miktar (Toplam Stok) | yazılacak; değişiklik yok; kartı yok; ürün atlandı; miktarı sıfır; kodu boş |
| Satış geçmişi | miktar (Adet) | eklenecek; zaten kayıtlı; hatalı; Canias'ta kartı yok / miktarı eksi |
| Liste fiyatları | satır | yazılacak; değişiklik yok; hatalı |

- Fiyat Çalışması yüklemeleri yalnız değişeni yazar; mevcutla aynı olan satır "değişiklik yok" kutusunda görünür, "yazılacak" sayılmaz.
- Satın almada bir satırı okunamayan kodun diğer satırları da yazılmaz; onlar da "okunamadı" sayılır.
- Fiyat listesi, satın alma, üretim adetleri ve stokta kalan yazan istekte açıklanamayan farkı 422 `mutabakat_farki` ile reddeder.
- **Sınır:** satış geçmişi, liste fiyatları ve stokta kalan şablonunda mutabakat okuyucunun satır listesinden kurulur (ayrı bir ham
  geçiş yok); bu üç dosyada her dolu satır zaten ya geçerli ya hatalıdır ve tek hatada hiçbir satır yazılmaz. Satış geçmişi ve liste
  fiyatlarında yazan istekte ayrıca `mutabakat_farki` denetimi yoktur.
- Kodu boş ama başka hücresi dolu satırlar (ara başlık, toplam, not) artık "kodu boş" diye sayılır; önceden sessizce geçiliyordu.
- Yeni neden kodları: `kart_yok`, `fiyati_yok`, `fiyati_bos`, `elle_korunan`, `zaten_kayitli`, `degismedi`, `hatali`, `urun_atlandi`.

**2e notları (14.12.2026):**

- **Okunmayan sütunlar notu.** Önizleme özetine `okunmayan_sutunlar` alanı eklendi: başlığı dolu olup okuyucunun kullanmadığı
  sütunların adları (yalnız başlık metni; sütunun verisi okunmaz). Mutabakat satırının altında bilgi notu olarak görünür
  ("Okunmayan sütunlar: Fireli Miktar (bu sütunlar kullanılmadı)"; ilk 10 ad, kalanı sayıyla). Onay istemez, uyarı sayılmaz.
  Kapsam: SMM şablon / SMM Excel düzeni dosyaları (kalemler, mizanlar, TBLRESULT), fiyat listesi ve satın alma (şablon düzeni),
  üretim adetleri, stokta kalan şablonu, satış geçmişi ve liste fiyatları.
- **Not gösterilmeyenler:** Canias raporları olduğu gibi okunduğunda (Alımlar, Stok, Satış Raporu, FINALLIST) not çıkmaz: bu
  raporlarda onlarca sütun bilerek okunmuyor (KVKK, veri en azı) ve hangilerinin okunduğu önizleme notlarında zaten yazıyor.
- **Günlükte mutabakat.** SMM veri yüklemesi (`veri_yukle`) ve SMM reçete yüklemesi (`toplu_yukle`) günlük kaydına mutabakat rakamları
  yazılır (dosyada / yazılan / atlananlar, neden neden). Fiyat Çalışması yüklemelerinde toplu günlük kaydı yapısı farklı olduğu için
  (kayıt başına satır) mutabakat günlüğe yazılmıyor; önizlemede ve (2g'den beri) yükleme yanıtında görünür.
- Yükleme sonucunda mutabakat SMM tarafında 2a'dan beri dönüyor ("yazıldı").

**Kapsam dışı:** gider dağıtım (hücre tabanlı, satır mutabakatına uymuyor; bugünkü hücre denetimi kalır), tüm çalışma kitabı ve
SMM dönem kitabı yüklemeleri (kendi parite denetimleri var), toplu reçete (kural 3 zaten eksik reçeteyi kilitliyor): hem Veri Aktar ›
Ürün ağacından reçeteler (`agac_uygula`) hem Veri Aktar › Ürün reçetesi (`recete_uygula`).

**2f denetimi ve 2g düzeltmeleri (15.12.2026).** Bağımsız kontrolcü denetimi "şu düzeltmelerle kapanabilir" dedi; yapılanlar:

- **Fiyat Çalışması yükleme sonucunda mutabakat.** Fiyat listesi, satın alma, üretim adetleri ve stokta kalan `*/uygula` yanıtları
  `mutabakat` döndürür; Veri Aktar sonuç bölümünde "yazıldı" diye görünür, fiyat listesi penceresinde bildirim metnine eklenir.
- **SMM Reçeteler ve Veri Girişi ekranları.** Reçeteler ekranında önizlemede ve yükleme sonrasında mutabakat satırı ve okunmayan
  sütunlar notu görünür (önceden yalnız Dosya Yükle ekranında vardı). Veri Girişi'nde yükleme sonrası sorunlu satır olmasa da görünür.
- **"Veri içermeyen satır" kutusu artık sayıyla görünür** (`mutabakat.veri_disi_satir`; "N satır veri içermediği için sayılmadı").
  İçine düşen iki gerçek satır türü görünür kutuya alındı: TBLRESULT'ta kodu boş olup miktar hücresi dolu ama okunamayan satır
  ("kodu boş"), üretim adetlerinde başlığın altındaki ilk satır kodu doluysa ("miktarı boş"; satır eskisi gibi yazılmaz). TBLRESULT'ta
  kodu boş ve miktarı 0 olan satır ürün başlığı sayılmaya devam eder (Canias dökümünde başlık satırlarının miktarı 0'dır).
- **"Yazılacak" rakamı gerçekte yazılanla eşitlendi.** Satın almada tek farkı kart bilgisi olan satır yeni `kart_farki` kutusuna
  girer ("kartları güncelle" seçilerek yüklenirse yazılan sayılır). Canias Alımlar'da aynı gün farklı para birimli alışlardan yalnız
  seçilen satır yazılacak, diğerleri "seçilmedi" sayılır.
- **Testler.** Yazan her uç için "okuyucu satır yutarsa 422, veri değişmez" testi (SMM: 8 okuyucu; Fiyat Çalışması: 4 uç daha).

**Bilinen sınırlar (denetimde yazıldı, değiştirilmedi):**

- Ham sayım okuyucudan tam bağımsız değil (tasarım kararı 1-2'den sapma): ayrı bir `ham_toplam` yardımcısı yok; ham değer okuyucunun
  kendi sütun eşlemesiyle ve ön süzgecinden (tamamen boş satır, başlık tekrarı) geçen satırlar üzerinden sayılır. Satır kararlarındaki
  sessiz eleme yakalanır; yanlış sütun eşlemesi mutabakatla yakalanamaz (ona karşı koruma kural 1'dir: tahminli eşlemede onay).
- SMM Canias satışta okuyucunun (`_canias_satirlara`) düşürdüğü satırlar farktan türetilip veri dışı kutuya yazılır; satır sayısı bu
  kısımda fark veremez (miktar toplamı bağımsızdır). Satış geçmişi, liste fiyatları ve stokta kalan şablonu da türetilmiş sayar (2d notu).
- Dosya Yükle dışındaki ekranlarda "Fark var" durumunda düğme kapanmaz; kırmızı uyarı görünür ve sunucu 422 ile reddeder.
- Kodu boş toplam satırı "kodu boş" kutusunda görünür ama "dosyada" toplamına katılır (yalnız Canias stok raporunda "Genel Toplam"
  satırı tanınıp ayrılır).

## Test

- `mutabakat.py` için birim testleri: toplama, neden kutuları, fark hesabı, Decimal.
- Her okuyucu için elle hesaplanmış küçük dosya: beklenen "dosyada / yazılacak / atlanan" rakamları ve `tutuyor = true`.
- Her okuyucu için bir "sessiz eleme" testi: okuyucunun saymadığı bir satır eklendiğinde `tutuyor = false` ve yazan istek 422.
- Arayüz: mutabakat satırı, "Fark var" durumu, "Hepsini yükle" sayacı.
- Tarayıcı turu: uydurma dosyalarla 8051'de; ekrandaki rakamlar dosyadan elle doğrulanır.

## Muhasebeye açık sorular (doğrulanmalı — Serkan Bey)

Plan bu varsayımlarla ilerler; yanıt farklı gelirse yalnız ilgili okuyucu değişir.

1. Dönem dışı ve hizmet kodu (`H.`) satırlarının onay istenmeden atlanması doğru mu? Mutabakat bunları rakamla gösterecek.
2. Alımlarda dosya toplamı `Toplam Net(TL)` + masraflar sütunlarından alınıyor. Canias'ta bakılan toplamla aynı mı?
3. TBLRESULT'ta kodu boş, miktarı dolu satır ne yapılmalı? Bugün yazılmıyor ve onay da istenmiyor; yalnız mutabakatta "kodu boş"
   diye rakamla görünüyor. Sorunlu satır sayılıp onaya bağlanmalı mı?
4. Alımlar Detay'dan fiyat listesi üretilirken yalnız son alış seçiliyor; önceki alışlar "seçilmedi" diye gösterilecek. Uygun mu?
5. Canias Alımlar / Satış raporlarında kodu "Genel Toplam" (ya da benzeri) yazan bir toplam satırı oluyor mu? Bugün yalnız stok
   raporunda tanınıyor; alım raporunda böyle bir satır normal kalem gibi okunur. (03.12 tarihli gerçek dosyalarda fark çıkmadı.)
6. Alımlar Özet'te hizmet kodlu (`H.`) satırların tutarı Miktar × fiyat ile hesaplanınca gerçekçi olmayan bir toplam çıkıyor (gerçek
   dosyada 34 satır için 44,2 milyar TL). Bu satırlar yazılmıyor; ekranda tutarları nasıl gösterilmeli?

## Riskler

- **Yanlış alarm.** Bağımsız ham toplam, okuyucunun bilerek saymadığı bir satır türünü (ara toplam, dipnot) yakalarsa dosya
  "Fark var" olur. Önlem: 2a-2d boyunca gerçek düzenli uydurma dosyalarla ve deneme sunucusunda denenir; görülen her tür bir neden
  koduna bağlanır.
- **Kod bazında toplama.** Satış, sayım ve Canias stok okuyucuları kod bazında eliyor; satıra bağlamak okuyucu içinde kod başına
  satır / miktar tutmayı gerektirir. Yazılan veri değişmez.
