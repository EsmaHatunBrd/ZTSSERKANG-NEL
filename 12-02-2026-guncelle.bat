@echo off
chcp 65001 >nul
rem Repodan kurulmus uygulamayi son surume gunceller. Cift tiklayin; INTERNET gerekir.
rem Yaptiklari: GitHub'dan son kodu ceker -> uygulamayi durdurur -> bagimliliklari ve arayuzu yeniden derler -> uygulamayi baslatir.
rem Veritabanina, ayarlara ve kullanicilara dokunmaz.
setlocal
cd /d "%~dp0"
title Fiyat Calismasi - guncelleme

if not exist ".venv\Scripts\python.exe" (
  echo HATA: Bu klasorde kurulum yok. Once 12-01-2026-gelistirme-kur.bat calistirin.
  pause & exit /b 1
)
where git >nul 2>nul
if errorlevel 1 (
  echo HATA: git bulunamadi. git-scm.com adresinden kurun ya da kodu elle guncelleyin.
  pause & exit /b 1
)

echo [1/4] Son kod cekiliyor...
git pull --ff-only
if errorlevel 1 (
  echo HATA: kod cekilemedi. Bu klasorde elle degistirilmis dosya olabilir; yukaridaki mesaja bakin.
  pause & exit /b 1
)

echo [2/4] Uygulama durduruluyor...
powershell -NoProfile -ExecutionPolicy Bypass -File kurulum\11-12-2026-durdur.ps1 >nul

echo [3/4] Bagimliliklar ve arayuz derlemesi (birkac dakika surer)...
set "YENI_AYAR="
if not exist "kurulum\ayarlar.env" set "YENI_AYAR=1"
powershell -NoProfile -ExecutionPolicy Bypass -File kurulum\11-12-2026-kur.ps1 -OzetYok
if errorlevel 1 ( echo HATA: derleme tamamlanamadi; yukaridaki mesaja bakin. & pause & exit /b 1 )
rem Ayar dosyasi bu calistirmada sablondan yeni olustuysa: yalniz bu bilgisayar, giris zorunlu. Var olan ayar dosyasina dokunulmaz.
if defined YENI_AYAR powershell -NoProfile -ExecutionPolicy Bypass -Command "$f='kurulum\ayarlar.env'; $t=Get-Content -LiteralPath $f -Encoding UTF8; $t=$t -replace '^HOST=.*$','HOST=127.0.0.1' -replace '^GIRIS_ZORUNLU=.*$','GIRIS_ZORUNLU=1'; Set-Content -LiteralPath $f -Value $t -Encoding UTF8"
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -e .[test]

echo [4/4] Uygulama baslatiliyor...
powershell -NoProfile -ExecutionPolicy Bypass -File kurulum\11-12-2026-baslat.ps1 >nul
if errorlevel 1 ( echo HATA: uygulama baslatilamadi. & pause & exit /b 1 )

echo.
echo Guncelleme tamam: http://127.0.0.1:8000
start "" "http://127.0.0.1:8000"
pause
