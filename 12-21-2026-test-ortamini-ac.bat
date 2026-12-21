@echo off
rem Fiyat Calismasi - TEST ortami. Gercek uygulamadan (8000) AYRIDIR: 8051 portunda, kendi bos deneme veritabaniyla calisir.
rem Gercek veriye dokunmaz. Kapatmak icin "Fiyat Calismasi TEST Sunucusu (8051)" penceresini kapatin.
rem Senaryolar: docs\12-21-2026-kapsamli-yukleme-test-senaryolari.md
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo HATA: .venv bulunamadi. Once kurulum yapilmali.
  pause
  exit /b 1
)
if not exist "test-dongusu\kullanici-testi\deneme.db" (
  echo Test dosyalari ve bos deneme veritabani hazirlaniyor...
  ".venv\Scripts\python.exe" scripts\12-21-2026-test-seti-uret.py --db-sifirla
  if errorlevel 1 ( echo HATA: test seti uretilemedi. & pause & exit /b 1 )
)

netstat -ano | findstr /R /C:":8051 .*LISTENING" >nul
if %errorlevel%==0 (
  echo Test sunucusu zaten calisiyor, tarayici aciliyor...
  goto ac
)

echo Test sunucusu baslatiliyor (8051)...
start "Fiyat Calismasi TEST Sunucusu (8051)" /min cmd /c "set VERITABANI_URL=sqlite:///test-dongusu/kullanici-testi/deneme.db&& set GIRIS_ZORUNLU=0&& set ONBELLEK_ISITMA=0&& .venv\Scripts\python.exe -m uvicorn backend.uygulama:app --host 127.0.0.1 --port 8051"

set /a deneme=0
:bekle
timeout /t 1 /nobreak >nul
netstat -ano | findstr /R /C:":8051 .*LISTENING" >nul
if %errorlevel%==0 goto ac
set /a deneme+=1
if %deneme% lss 40 goto bekle
echo HATA: test sunucusu 40 saniyede acilmadi.
pause
exit /b 1

:ac
start "" "http://127.0.0.1:8051/dosya-yukle?senaryo=1"
start "" explorer "test-dongusu\kullanici-testi\dosyalar"
exit /b 0
