@echo off
setlocal
cd /d "%~dp0"
title Kapsa

set "NODE_DIR=%USERPROFILE%\.local\nodejs"
if exist "%NODE_DIR%\node.exe" set "PATH=%NODE_DIR%;%PATH%"

set "PORT=8000"
if not "%~1"=="" set "PORT=%~1"

if not exist ".venv\Scripts\python.exe" (
  echo [!] Python venv not found: .venv\Scripts\python.exe
  echo     Create .venv and install backend\requirements.txt first.
  pause
  exit /b 1
)

if not exist "backend\data\czech-pdt-ud-2.5-191206.udpipe" (
  echo [!] UDPipe model not found: backend\data\czech-pdt-ud-2.5-191206.udpipe
  echo     Run: .venv\Scripts\python.exe scripts\fetch_model.py
  pause
  exit /b 1
)

if not exist "frontend\dist\index.html" (
  if not exist "frontend\node_modules" (
    echo [!] Frontend dependencies not found: frontend\node_modules
    echo     Run "npm install" in the frontend folder first.
    pause
    exit /b 1
  )
  echo Building frontend...
  pushd frontend
  call npm run build
  if errorlevel 1 (
    echo [!] Frontend build failed.
    popd
    pause
    exit /b 1
  )
  popd
)

echo.
echo Kapsa is starting at http://127.0.0.1:%PORT%
echo Keep this window open while using the app. Press Ctrl+C to stop.
echo.
if not defined KAPSA_NO_BROWSER (
  set "KAPSA_OPEN_BROWSER=1"
  set "KAPSA_URL=http://127.0.0.1:%PORT%"
)
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port %PORT%
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
  echo.
  echo [!] Kapsa stopped with error code %EXIT_CODE%.
  echo     Check that port %PORT% is free and that .venv is set up correctly.
  pause
)
endlocal & exit /b %EXIT_CODE%
