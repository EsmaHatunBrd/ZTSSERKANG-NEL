# Devir notu: geliştirmeye başka bilgisayarda devam (01.12.2026)

Bu not, aynı repoyu başka bilgisayarda Claude Code ile geliştirmeye devam edecek kişi ve oturum içindir. Önce `CLAUDE.md` okunur.

## Kurulum (repodan)
- Ön koşul: Python 3.11+ ve Node 22 kurulu, internet var.
- Kökteki `12-01-2026-gelistirme-kur.bat` çift tıklanır. Sanal ortamı, bağımlılıkları (testler dahil) ve arayüz derlemesini kurar, uygulamayı `http://127.0.0.1:8000` adresinde açar, ilk Genel Direktör hesabını (`direktor`, geçici şifre ekranda) açar.
- Sonraki açılışlar: masaüstündeki "Fiyat Calismasi" kısayolu (`11-13-2026-uygulamayi-ac.bat`).
- Geçici şifre kaybolursa: `12-01-2026-5-direktor-sifre-sifirla.bat`.
- Testler: `.venv\Scripts\python -m pytest` · arayüz: `cd frontend; npx vitest run; npx tsc --noEmit -p .; npm run lint`.
- `kurulum\pilot\*.bat` dosyaları repodan kurulum için DEĞİL; internetsiz pilot zip paketi içindir.
- `veri\` klasörü repoda yoktur (şirket verisi); yeni kurulumda boş veritabanıyla başlar.

## Durum
- Son commit'ler `giris-ana-sayfa-elle-hucre` dalında. Backend 781, vitest 683 test geçiyordu (30.11.2026).
- Canias raporları (Alımlar Detay/Özet, Stok Detay/Özet, Satış Raporu) olduğu gibi yükleniyor; ekran eşlemesi `sablonlar/11-16-2026-sablonlar-rehberi.md`.
- `Reçete.xlsx` (Canias ürün ağacı, sayfa `TBLRESULT`) yalnız **SMM › Reçeteler**'e yükleniyor (1.171 ürün / 5.216 satır, hatasız).
- Ürün Maliyeti: hesap çalışmasa da (parametre / üretim bilgisi eksik) reçete satırları hesapsız listede görünür (commit e35186d).

## Sıradaki iş: Fiyat Çalışması'na toplu reçete aktarımı (onay bekliyor)
Kullanıcı isteği: Fiyat Çalışması'nda reçeteler tek tek (ürün sayfası şablonu) değil, Canias `Reçete.xlsx` ile toplu yüklenebilmeli.
Önerilen plan (kullanıcıya sunuldu, onay bekliyordu):
1. Veri Aktar › Ürün reçetesi sekmesi Canias ürün ağacı dökümünü de kabul eder (mevcut ürün sayfası düzeni de çalışmaya devam eder). Okuyucu: `backend/servisler/smm_recete_servisi.py` `dosya_oku` yeniden kullanılabilir; mevcut akış `backend/servisler/recete_aktarim_servisi.py`.
2. Ürünler: `03.` kodlu mamuller (~595). Fiyat Çalışması ürün sayfaları `03.` kodlu; `02.` = yarı mamul, `01.` = salamura. Kartı olmayan ürüne kod+adla kart açılır; üretim bilgisi boş kalır.
3. Satırlar: yarı mamul / salamura katmanları ara satır (`dugum_tipi="ara_mamul"`, `seviye`) + altında kendi malzemeleri; alt miktarlar ürün başına çarpılır (Canias miktarının üst kalem birimi başına olduğu varsayımı: **doğrulanmalı**). Motor her satırı bağımsız fiyatlar (alt miktarlar mutlak olmalı).
4. Fire: Canias fireli miktar = miktar × (1 + f) (954 fireli satırın 947'si); motor brüt = miktar ÷ (1 − f'). Çevrim f' = f ÷ (1 + f).
5. Alternatif "00" (yoksa ilk). Var olan reçeteler korunur: reçetesiz ürünler seçili, farklı olanlar "değişti" ve seçilmemiş, aynı olanlar atlanır. "Canias reçetesi — bütçe reçetesiyle aynı olmalı mı, doğrulanmalı" uyarısı. Kartsız malzeme sayısı uyarıda. Son yükleme Geri al.
Muhasebeye sorular: Fiyat Çalışması reçetesi Canias reçetesiyle aynı mı olmalı? Ürün kodu `02.` mi `03.` mü (Üretim Adetleri'nde `02.`, ürün sayfalarında `03.` görülmüştü)?

## Kurallar (özet, ayrıntısı CLAUDE.md)
- Para float değil (Decimal). Excel paritesi korunur. Emin olunmayan muhasebe kuralı "doğrulanmalı" diye işaretlenir.
- `veri/`, kökteki Excel'ler, `.db`, `.xlsx`, `docs/ozel` commit'lenmez. `GIRIS_ZORUNLU=1` kalır.
- Yeni dosya adları `MM-DD-YYYY-aciklayici-ad`. Kullanıcıyla Türkçe konuşulur.
- Push: depo `EsmaHatunBrd/ZTSSERKANG-NEL`, dal `giris-ana-sayfa-elle-hucre`.
