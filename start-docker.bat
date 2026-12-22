@echo off
setlocal
cd /d "%~dp0"
title Kapsa (Docker)

where docker >nul 2>nul
if errorlevel 1 (
  echo [!] Docker is not installed or not in PATH.
  echo     Install Docker Desktop first: https://www.docker.com/products/docker-desktop/
  pause
  exit /b 1
)

docker compose version >nul 2>nul
if errorlevel 1 (
  echo [!] Docker Compose is not available.
  pause
  exit /b 1
)

echo Building and starting Kapsa in Docker...
docker compose up -d --build
if errorlevel 1 (
  echo [!] docker compose failed. Is Docker Desktop running?
  pause
  exit /b 1
)

echo.
echo Kapsa is starting at http://127.0.0.1:8000
echo Data is stored in the Docker volume "kapsa_kapsa-data".
echo Stop: docker compose down
echo.
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:8000"
endlocal
