@echo off
setlocal EnableExtensions
title Jeolsemiein - Windows 11 + PostgreSQL Launcher
cd /d "%~dp0"

echo ==============================================================
echo   Jeolsemiein ERP - Windows 11 (Non-Docker) + PostgreSQL
echo ==============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup-win11.ps1"
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo [Error] Setup or server exited with code %EXITCODE%.
  pause
)
exit /b %EXITCODE%
