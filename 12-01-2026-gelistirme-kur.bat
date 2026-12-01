@echo off
chcp 65001 >nul
rem Repodan (git clone) gelistirme kurulumu. Cift tiklayin; yonetici yetkisi gerekmez, INTERNET gerekir.
rem On kosul: Python 3.11+ (python.org) ve Node 22 (nodejs.org) kurulu olmali.
rem Yaptiklari: .venv + bagimliliklar (testler dahil) -> arayuz derlemesi (npm ci + build) -> ayarlar -> sunucuyu baslatir
rem -> ilk Genel Direktor hesabini acar (gecici sifre ekranda) -> masaustune kisayol -> tarayici.
rem Tekrar calistirmak zararsizdir: var olan veri, ayar ve kullanicilara dokunmaz.
setlocal
cd /d "%~dp0"
title Fiyat Calismasi - gelistirme kurulumu

where node >nul 2>nul
if errorlevel 1 (
  echo HATA: Node bulunamadi. nodejs.org adresinden Node 22 LTS kurun, bu pencereyi kapatip yeniden calistirin.
  pause & exit /b 1
)
set "PY="
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY (
  echo HATA: Python bulunamadi. python.org adresinden Python 3.12 kurun, "Add python.exe to PATH" isaretli olsun.
  pause & exit /b 1
)

echo [1/5] Python ortami, bagimliliklar ve arayuz derlemesi (birkac dakika surer)...
powershell -NoProfile -ExecutionPolicy Bypass -File kurulum\11-12-2026-kur.ps1 -Python "%PY%" -OzetYok
if errorlevel 1 ( echo HATA: kurulum tamamlanamadi; yukaridaki mesaja bakin. & pause & exit /b 1 )

echo [2/5] Test bagimliliklari...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -e .[test]

echo [3/5] Ayarlar (yalniz bu bilgisayar, giris zorunlu)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f='kurulum\ayarlar.env'; $t=Get-Content -LiteralPath $f -Encoding UTF8; $t=$t -replace '^HOST=.*$','HOST=127.0.0.1' -replace '^GIRIS_ZORUNLU=.*$','GIRIS_ZORUNLU=1'; Set-Content -LiteralPath $f -Value $t -Encoding UTF8"

echo [4/5] Uygulama baslatiliyor...
powershell -NoProfile -ExecutionPolicy Bypass -File kurulum\11-12-2026-baslat.ps1 >nul
if errorlevel 1 ( echo HATA: uygulama baslatilamadi. & pause & exit /b 1 )
echo ------------------------------------------------
".venv\Scripts\python.exe" scripts\11-04-2026-ilk-genel-direktor.py
echo ------------------------------------------------
echo Gecici sifreyi not edin. Kaybolursa: 12-01-2026-5-direktor-sifre-sifirla.bat

echo [5/5] Masaustu kisayolu...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $k=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Fiyat Calismasi.lnk'); $k.TargetPath='%CD%\11-13-2026-uygulamayi-ac.bat'; $k.WorkingDirectory='%CD%'; $k.IconLocation='%SystemRoot%\System32\shell32.dll,13'; $k.Save()"

echo.
echo Kurulum tamam: http://127.0.0.1:8000  (testler: .venv\Scripts\python -m pytest)
start "" "http://127.0.0.1:8000"
pause
