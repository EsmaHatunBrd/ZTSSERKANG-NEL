# Fiyat Çalışması — Muhasebe Otomasyonu

## Proje
Excel'deki fiyat ve maliyet (SMM) çalışmasını web uygulamasına taşıyan muhasebe otomasyonu.
Tek bir Windows sunucuda çalışır; iç ağdan `http://<sunucu>:8000` adresiyle kullanılır.

## Yapı
- `fiyat_motoru/`: Hesap motoru. `backend/`: FastAPI ve SQLAlchemy API'si (Python 3.11+, bağımlılıklar `pyproject.toml` dosyasında).
- Veritabanı tek dosyadır: `veri/fiyat.db` (SQLite). Onay PDF'i fpdf2 ile üretilir.
- `frontend/`: Arayüz (Node 22 ile derlenir, çıktısı `frontend/dist`).
- `kurulum/`: PowerShell kurulum, başlatma ve yedek betikleri. Kullanımı: `docs/11-12-2026-kurulum-ve-isletim-rehberi.md`
- `docs/`: Faz planları ve kapanış raporları. Güncel durum: `docs/10-23-2026-yol-haritasi-ve-eksikler.md`
- `tests/`: pytest testleri (`.venv\Scripts\python -m pytest`).

## Kurallar
- `veri/` klasörü şirket verisidir (maliyet, fiyat, kullanıcı hesapları). İçindeki dosyaları açma, kopyalama ya da değiştirme.
- Kök klasördeki Excel dosyaları (SMM, fiyat çalışması, puantaj, gerçekleşen) kaynak belgedir ve **asla değiştirilmez**.
- Para tutarları **asla float ile tutulmaz**; Decimal ya da tam sayı kuruş kullanılır. Gösterim `1.234.567,89 TL`, tarih `GG.AA.YYYY` biçimindedir.
- Hesap mantığında yapılan her değişiklikte Excel ile sonuç eşliği (parite) korunur. Parite raporları `docs/` klasöründedir.
- Emin olmadığın muhasebe ya da vergi kuralını tahmin etme; soru olarak ya da "doğrulanmalı" diye işaretle.
- `kurulum/ayarlar.env` dosyasında `GIRIS_ZORUNLU=1` değeri kalmalıdır.
- Yeni dosya adları `MM-DD-YYYY-aciklayici-ad` biçiminde olur.

## Alt ajanlar
- `orkestrator`: Belirsiz bir isteği net bir göreve çevirir. Yeni bir istek geldiğinde ilk bu ajan kullanılır.
- `backend`: Veri modeli, API ve hesaplamalar · `arayuz`: Ekranlar ve formlar
- `kontrolcu`: İş bittiğinde bağımsız kontrol yapar (Excel kıyası, testler, gereksinim listesi). Kod yazmaz.
- Ortak kurallar için `muhasebe-otomasyon-kurallari` skill'i kullanılır (Tekdüzen Hesap Planı, KVKK).
