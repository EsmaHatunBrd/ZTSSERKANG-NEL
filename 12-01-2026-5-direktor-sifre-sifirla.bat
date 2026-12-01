@echo off
chcp 65001 >nul
rem Genel Direktor sifresini sifirlar: yeni gecici sifreyi ekranda gosterir. Cift tiklayin.
cd /d "%~dp0"
title Fiyat Calismasi - Genel Direktor sifresi
if not exist ".venv\Scripts\python.exe" (
  echo Once 11-18-2026-1-kur.bat ile kurulum yapin.
  pause
  exit /b 1
)
echo.
".venv\Scripts\python.exe" scripts\12-01-2026-direktor-sifre-sifirla.py
echo.
echo Kullanici adini ve gecici sifreyi not edin, sonra bu pencereyi kapatin.
pause
