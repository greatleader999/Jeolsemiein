@echo off
chcp 65001 > nul
setlocal
title 절세미인 (節稅美人) 원클릭 자동 설치

where node > nul 2>&1
if errorlevel 1 (
  echo [안내] Node.js가 설치되어 있지 않습니다.
  echo 브라우저에서 https://nodejs.org 를 열어 LTS 버전을 설치한 뒤 다시 실행해 주세요.
  start "" "https://nodejs.org/"
  pause
  exit /b 1
)

cd /d "%~dp0jeolsemiein-erp"
node scripts\auto-install.mjs %*
echo.
pause
