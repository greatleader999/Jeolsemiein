@echo off
setlocal EnableExtensions
title Jeolsemiein - Docker + PostgreSQL Launcher
cd /d "%~dp0"

echo ==============================================================
echo   Jeolsemiein ERP - Docker + PostgreSQL Starter
echo ==============================================================
echo.

where docker >nul 2>&1
if errorlevel 1 (
  echo [Error] Docker Desktop is not installed or not in PATH.
  echo Use Start_Jeolsemiein_Win11.bat if you do not use Docker.
  pause
  exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
  echo [Error] Docker Desktop is installed, but the Docker daemon is not running.
  echo Start Docker Desktop first, wait until it is ready, then run this file again.
  pause
  exit /b 1
)

if not exist ".env" if exist ".env.example" (
  copy /y ".env.example" ".env" >nul
  powershell -NoProfile -Command "$c='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'; $rng=[System.Security.Cryptography.RandomNumberGenerator]::Create(); $b1=New-Object byte[] 24; $b2=New-Object byte[] 32; $rng.GetBytes($b1); $rng.GetBytes($b2); $p=-join($b1|ForEach-Object{$c[$_%$c.Length]}); $s=-join($b2|ForEach-Object{$c[$_%$c.Length]}); $raw=Get-Content '.env' -Raw; $raw=$raw -replace '(?m)^POSTGRES_PASSWORD=.*$',('POSTGRES_PASSWORD='+$p) -replace '(?m)^DATABASE_URL=.*$',('DATABASE_URL=postgresql+psycopg://jeolsemiein:'+$p+'@localhost:5432/jeolsemiein') -replace '(?m)^APP_SECRET_KEY=.*$',('APP_SECRET_KEY='+$s); [System.IO.File]::WriteAllText((Join-Path (Get-Location) '.env'), $raw, (New-Object System.Text.UTF8Encoding($false)))"
)

echo [1/3] Starting PostgreSQL 16 + Jeolsemiein (FastAPI backend)...
docker compose up -d --build
if errorlevel 1 (
  echo [Error] Failed to start Docker containers. Check the error output above.
  pause
  exit /b 1
)

echo [2/3] Waiting for http://localhost:8000/api/health ...
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing http://localhost:8000/api/health -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Seconds 2 }; exit 1"
if errorlevel 1 (
  echo [Warning] Server took longer than expected. Opening browser anyway...
)

echo [3/3] Opening http://localhost:8000/?login=1 in a new browser tab...
start "" "http://localhost:8000/?login=1"
echo.
echo Multi-user LAN access: share http://^<YOUR_PC_IP^>:8000 with staff on the same network.
pause
