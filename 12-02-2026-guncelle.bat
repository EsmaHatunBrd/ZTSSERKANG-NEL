@echo off
chcp 65001 >nul
rem TEK TIKLA GUNCELLEME. Cift tiklayin; INTERNET gerekir.
rem GitHub'daki son surumu (main) ceker -> veritabanini yedekler -> yeniden derler -> uygulamayi baslatir.
rem Veritabanina, ayarlara ve kullanicilara dokunmaz. Elle degistirilmis dosya varsa hicbir seye dokunmadan durur.
rem Asil is kurulum\12-21-2026-github-guncelle.ps1 icindedir.
cd /d "%~dp0"
title Fiyat Calismasi - guncelleme
if not exist "kurulum\12-21-2026-github-guncelle.ps1" ( echo HATA: kurulum\12-21-2026-github-guncelle.ps1 bulunamadi. & pause & exit /b 1 )
rem Asagidaki komut BILEREK tek satirdir: guncelleme bu dosyayi degistirse bile cmd satirin tamamini onceden okumus olur.
powershell -NoProfile -ExecutionPolicy Bypass -File "kurulum\12-21-2026-github-guncelle.ps1" && ( echo. & echo Bitti. Tarayici aciliyor: http://127.0.0.1:8000 & start "" "http://127.0.0.1:8000" & pause & exit /b 0 ) || ( echo. & echo GUNCELLEME TAMAMLANAMADI. Yukaridaki [HATA] satirina bakin. & pause & exit /b 1 )
