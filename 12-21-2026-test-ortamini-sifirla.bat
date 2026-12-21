@echo off
rem Fiyat Calismasi - TEST ortamini BASTAN kurar: test sunucusunu (8051) kapatir, deneme veritabanini bosaltir, test dosyalarini yeniden uretir.
rem Yalniz test-dongusu\kullanici-testi klasorune dokunur; gercek veriye ve gercek uygulamaya (8000) dokunmaz.
cd /d "%~dp0"

for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":8051 .*LISTENING"') do taskkill /PID %%p /T /F >nul 2>&1
timeout /t 2 /nobreak >nul
".venv\Scripts\python.exe" scripts\12-21-2026-test-seti-uret.py --db-sifirla
if errorlevel 1 ( echo HATA: sifirlanamadi. Test sunucusu penceresi acik kalmis olabilir; kapatip yeniden deneyin. & pause & exit /b 1 )
echo.
echo Test ortami sifirlandi. Acmak icin: 12-21-2026-test-ortamini-ac.bat
pause
