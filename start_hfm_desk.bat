@echo off
title HFM Trading Desk Server
cd /d "%~dp0hfm_trading_bot"

echo ==================================================
echo   HFM Trading Desk (Server + Dashboard :5000)
echo ==================================================
echo   Checklist sebelum klik Jalankan Analisis / Order:
echo   1. MetaTrader 5 (HFM) sudah terbuka dan login
echo      (aktifkan tombol Algo Trading jika mau eksekusi)
echo   2. Aplikasi Ollama sudah dibuka (qwen35-latih:4b)
echo ==================================================
echo.

rem Buka dashboard di browser setelah server siap (3 detik)
start /b cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:5000"

python Dashboard.py
echo.
echo Server berhenti. Tekan tombol apa saja untuk menutup jendela ini...
pause >nul
