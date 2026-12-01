# Geçmiş hatalar ve öğrenilenler

Her kontrol sonunda yeni bulduğun hataları ve öğrendiklerini en alta ekle. Eski kayıtları silme.

Biçim:
- **AA-GG-YYYY – konu:** ne bulundu, nerede (dosya/ekran), durum (açık/düzeltildi), ders.

## Kayıtlar
- **11-17-2026 – 5ee1527 ekran adı değişikliği ("Müşavir Excel'i" → "Fiyat Çalışması Excel'i" / "SMM Excel'i"):** Ekran metinlerinde eski ad kalmadı; frontend 630/630, backend 676/676 geçti. Eski ad yalnız yorumlarda, test başlıklarında (OnayCiktisiDiyalogu.test.tsx 158/168/225, SmmMusavirExcel.test.tsx 50) ve backend OpenAPI `summary`/docstring'lerinde (import_.py 63/73, musavir_excel.py 21/34, smm.py; sema.d.ts'e de yansıyor) duruyor; bunlar yalnız /docs (Swagger) ekranında görünür. Durum: açık (düşük önem). Ders: ad değişikliğinde kullanıcı metni + OpenAPI summary + test başlığı ayrı ayrı taranmalı; "SMM Excel'i" artık hem yüklenen hem indirilen dosya için kullanılıyor ("SMM Excel'inden yükle" ile karışabilir). Backend paketi ~18 dk sürüyor; arka planda çalıştır.
