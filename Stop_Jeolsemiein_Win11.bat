@echo off
setlocal EnableExtensions
title Jeolsemiein - Safe Save & Stop Background Server
cd /d "%~dp0"

echo ==============================================================
echo   Jeolsemiein ERP - Safe Save ^& Stop Background Server
echo ==============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop-win11.ps1"
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo [Error] Stop script exited with code %EXITCODE%.
  pause
  exit /b %EXITCODE%
)
timeout /t 3 >nul
exit /b 0
