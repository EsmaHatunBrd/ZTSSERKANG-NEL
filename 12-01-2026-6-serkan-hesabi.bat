@echo off
chcp 65001 >nul
rem serkan.gunel (Genel Direktor) hesabini acar ya da sifresini Serkan2026 yapar. Cift tiklayin.
cd /d "%~dp0"
title Fiyat Calismasi - Serkan Gunel hesabi
if not exist ".venv\Scripts\python.exe" (
  echo Once kurulum yapin: 12-01-2026-gelistirme-kur.bat ^(repodan^) ya da 11-18-2026-1-kur.bat ^(zip paketinden^).
  pause
  exit /b 1
)
echo.
".venv\Scripts\python.exe" scripts\12-01-2026-serkan-hesabi.py
echo.
echo Tarayicida http://127.0.0.1:8000 adresinden girin.
pause
