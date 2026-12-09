@echo off
title SANJEEVANI-5 // Launcher
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

REM Ensure System32 and Node.js default folders are on PATH
set "PATH=%PATH%;%SystemRoot%\System32;%ProgramFiles%\nodejs;%LocalAppData%\Programs\Python\Python312;%LocalAppData%\Programs\Python\Python311;%LocalAppData%\Programs\Python\Python310"

echo ==================================================
echo   SANJEEVANI-5 // Launcher Diagnostics
echo ==================================================
echo Folder: %ROOT%
echo.

REM --- Check Python ---
set "PY_EXE="
python --version >nul 2>nul
if not errorlevel 1 set "PY_EXE=python"
if "%PY_EXE%"=="" (
    py -3 --version >nul 2>nul
    if not errorlevel 1 set "PY_EXE=py -3"
)
if "%PY_EXE%"=="" (
    echo [ERROR] Python 3.10+ not found. Please install Python and check "Add Python to PATH".
    pause
    exit /b 1
)
echo [OK] Python: %PY_EXE%

REM --- Check Node / npm ---
call npm --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js / npm not found. Please install Node.js LTS from https://nodejs.org/
    pause
    exit /b 1
)
echo [OK] npm is available.

REM --- Ensure backend\.env ---
if not exist "%ROOT%\backend\.env" copy /Y "%ROOT%\backend\.env.example" "%ROOT%\backend\.env" >nul

REM --- Setup Backend venv ---
if not exist "%ROOT%\backend\.venv\Scripts\uvicorn.exe" (
    echo [SETUP] Creating backend virtual environment...
    %PY_EXE% -m venv "%ROOT%\backend\.venv"
    if errorlevel 1 (
        echo [ERROR] Could not create venv.
        pause
        exit /b 1
    )
    echo [SETUP] Installing backend packages...
    "%ROOT%\backend\.venv\Scripts\python.exe" -m pip install -r "%ROOT%\backend\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] pip install failed.
        pause
        exit /b 1
    )
)

REM --- Setup Frontend node_modules ---
if not exist "%ROOT%\frontend\node_modules" (
    echo [SETUP] Installing frontend npm packages...
    pushd "%ROOT%\frontend"
    call npm install
    if errorlevel 1 (
        popd
        echo [ERROR] npm install failed.
        pause
        exit /b 1
    )
    popd
)

echo.
echo [START] Launching Backend (port 8000) and Frontend (port 5173)...
start "SANJEEVANI-5 Backend" /D "%ROOT%\backend" cmd /k ".venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000"
start "SANJEEVANI-5 Frontend" /D "%ROOT%\frontend" cmd /k "npm run dev"

echo [WAIT] Waiting 6 seconds for Vite to start...
ping -n 7 127.0.0.1 >nul
start "" "http://127.0.0.1:5173"

echo.
echo Keep the Backend and Frontend windows open!
echo URL: http://localhost:5173  (or http://127.0.0.1:5173)
pause
