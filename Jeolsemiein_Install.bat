@echo off
setlocal EnableExtensions
title Jeolsemiein One-Click Installer
cd /d "%~dp0"

echo ==============================================================
echo   Jeolsemiein - One-Click Installer for Windows
echo   Your personal Gmail + Google Sheets + Google Apps Script
echo ==============================================================
echo.

if not exist "%~dp0jeolsemiein-erp\scripts\auto-install.mjs" goto :bad_folder

where node >nul 2>&1
if not errorlevel 1 goto :run

echo [Setup] Node.js was not found. Installing Node.js LTS automatically...
where winget >nul 2>&1
if errorlevel 1 goto :no_winget

winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
set "PATH=%ProgramFiles%\nodejs;%PATH%"
where node >nul 2>&1
if errorlevel 1 goto :node_restart
echo [Setup] Node.js installed successfully.
echo.

:run
cd /d "%~dp0jeolsemiein-erp"
call node scripts\auto-install.mjs %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" echo Installation did not finish. Read the message above, fix it, and run this file again.
if "%EXITCODE%"=="0" echo All done. You can close this window.
pause
exit /b %EXITCODE%

:bad_folder
echo [Error] The folder "jeolsemiein-erp" was not found next to this file.
echo Extract the whole ZIP file first, then run this file from the extracted folder.
pause
exit /b 1

:no_winget
echo [Error] Automatic Node.js install is not available on this PC - winget is missing.
echo Your browser will open nodejs.org. Install the LTS version, then run this file again.
start "" "https://nodejs.org/en/download"
pause
exit /b 1

:node_restart
echo [Info] Node.js was installed, but this window cannot see it yet.
echo Close this window and double-click Jeolsemiein_Install.bat again.
pause
exit /b 1
