@echo off
setlocal EnableExtensions
title Jeolsemiein - Safe Save ^& Stop Docker Containers
cd /d "%~dp0"

echo ==============================================================
echo   Jeolsemiein ERP - Safe Save ^& Stop Docker Containers
echo ==============================================================
echo.

where docker >nul 2>&1
if errorlevel 1 (
  echo [Error] Docker Desktop is not installed or not in PATH.
  pause
  exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
  echo [Error] Docker Desktop is not running.
  pause
  exit /b 1
)

echo [1/2] Flushing PostgreSQL WAL buffers (CHECKPOINT)...
docker compose exec -T postgres sh -c "psql -U \"${POSTGRES_USER:-jeolsemiein}\" -d \"${POSTGRES_DB:-jeolsemiein}\" -c \"CHECKPOINT;\"" >nul 2>&1

echo [2/2] Stopping Jeolsemiein containers (preserving database volume)...
docker compose down
if errorlevel 1 (
  echo [Error] Failed to stop Docker containers. Check the error output above.
  pause
  exit /b 1
)

echo.
echo Jeolsemiein Docker containers stopped safely. PostgreSQL volume (jeolsemiein_pg_data) is preserved.
timeout /t 3 >nul
exit /b 0
