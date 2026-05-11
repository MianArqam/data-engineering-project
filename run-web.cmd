@echo off
setlocal enabledelayedexpansion
title Soccer Hybrid Pipeline - Web Launcher

cd /d "%~dp0"

echo =====================================================================
echo [1/2] Ensuring Database Infrastructure is Running...
echo =====================================================================
call start-db.cmd
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Failed to start Docker services.
    echo Please make sure Docker Desktop is running and try again.
    echo.
    pause
    exit /b 1
)

echo.
echo =====================================================================
echo [2/2] Checking Python Virtual Environment...
echo =====================================================================
if not exist .venv (
    echo [run-web] Creating virtual environment .venv...
    python -m venv .venv
)

echo [run-web] Checking python dependencies...
.venv\Scripts\python -c "import streamlit, fastapi, uvicorn, psycopg2, dotenv" 2>nul
if %errorlevel% neq 0 (
    echo [run-web] Installing missing requirements from requirements.txt...
    .venv\Scripts\python -m pip install -r requirements.txt
) else (
    echo [run-web] Python packages are up to date.
)

:menu
cls
echo =====================================================================
echo           SOCCER HYBRID PIPELINE - INTEGRATED WEB LAUNCHER
echo =====================================================================
echo.
echo Please select which web service(s) you would like to start:
echo.
echo  [1] FastAPI + React (Single Port, recommended)
echo      - Automatically builds the React frontend.
echo      - Serves both API and UI together on: http://127.0.0.1:8090/
echo      - Clean, single terminal window execution.
echo.
echo  [2] FastAPI + React (Developer Dev Mode)
echo      - Starts Vite hot-reloading dev server on: http://localhost:5173/ui/
echo      - Starts FastAPI Backend API on: http://127.0.0.1:8090/
echo      - Opens parallel command windows for active development.
echo.
echo  [3] Streamlit Dashboard (Analytical Insights)
echo      - Launches Streamlit dashboard on: http://localhost:8501/
echo      - Displays batch analytics ^& streaming snapshots.
echo.
echo  [4] Run BOTH (Single Port React + Streamlit)
echo      - Starts Streamlit in a background window.
echo      - Runs single-port FastAPI serving React in the current window.
echo.
echo  [5] Exit
echo.
echo =====================================================================
set /p choice="Enter your choice [1-5]: "

if "%choice%"=="1" goto option1
if "%choice%"=="2" goto option2
if "%choice%"=="3" goto option3
if "%choice%"=="4" goto option4
if "%choice%"=="5" goto exit
echo [Invalid Choice] Please enter a number between 1 and 5.
timeout /t 2 >nul
goto menu

:option1
echo.
echo =====================================================================
echo Launching Option 1: FastAPI + React (Single Port Served Mode)
echo =====================================================================
echo.
if not exist "web\frontend\dist\index.html" (
    echo [run-web] React production build not found in web\frontend\dist.
    echo [run-web] Building frontend - this may take a minute on first run...
    goto build_and_run_option1
)
set /p rebuild="React build exists. Do you want to rebuild it first? (y/N): "
if /i "%rebuild%"=="y" goto build_and_run_option1
goto run_option1

:build_and_run_option1
echo [run-web] Preparing to build React Frontend...
cd /d "%~dp0web\frontend"
if not exist node_modules (
    echo [run-web] node_modules folder not found. Running npm install...
    call npm install
)
echo [run-web] Building React static bundle...
call npm run build
cd /d "%~dp0"

:run_option1
echo.
echo [run-web] Starting FastAPI unified server...
echo [run-web] Opening your web browser to http://127.0.0.1:8090/ ...
start http://127.0.0.1:8090/
.venv\Scripts\python -m uvicorn web.backend.app:app --host 127.0.0.1 --port 8090
goto end

:option2
echo.
echo =====================================================================
echo Launching Option 2: FastAPI + React (Developer Dev Mode)
echo =====================================================================
echo.
echo [run-web] Spawning FastAPI Backend API in a separate window...
start "FastAPI Backend (Port 8090)" cmd /c "cd /d "%~dp0" && title FastAPI Backend && .venv\Scripts\python -m uvicorn web.backend.app:app --host 127.0.0.1 --port 8090 --reload"

echo [run-web] Spawning React Frontend (Vite) in a separate window...
start "React Frontend (Vite - Port 5173)" cmd /c "cd /d "%~dp0web\frontend" && title React Dev Server && if not exist node_modules call npm install && npm run dev"

echo.
echo [SUCCESS] Both servers are starting up in separate windows!
echo - React Dev Server: http://localhost:5173/ui/
echo - Backend API: http://127.0.0.1:8090/docs
echo.
echo [run-web] Opening http://localhost:5173/ui/ in your browser...
timeout /t 3 >nul
start http://localhost:5173/ui/
goto end

:option3
echo.
echo =====================================================================
echo Launching Option 3: Streamlit Analytical Dashboard
echo =====================================================================
echo.
echo [run-web] Starting Streamlit...
echo [run-web] Opening your web browser to http://localhost:8501/ ...
start http://localhost:8501/
.venv\Scripts\streamlit run dashboard\streamlit_app.py
goto end

:option4
echo.
echo =====================================================================
echo Launching Option 4: FastAPI Single-Port UI + Streamlit Dashboard
echo =====================================================================
echo.
echo [run-web] Starting Streamlit Dashboard in a separate window...
start "Streamlit Dashboard (Port 8501)" cmd /c "cd /d "%~dp0" && title Streamlit Dashboard && .venv\Scripts\streamlit run dashboard\streamlit_app.py"

echo.
if not exist "web\frontend\dist\index.html" (
    echo [run-web] React production build not found in web\frontend\dist.
    echo [run-web] Building frontend - this may take a minute...
    goto build_and_run_option4
)
set /p rebuild="React build exists. Do you want to rebuild it first? (y/N): "
if /i "%rebuild%"=="y" goto build_and_run_option4
goto run_option4

:build_and_run_option4
cd /d "%~dp0web\frontend"
if not exist node_modules (
    echo [run-web] node_modules not found. Running npm install...
    call npm install
)
echo [run-web] Building React static bundle...
call npm run build
cd /d "%~dp0"

:run_option4
echo [run-web] Starting FastAPI unified server...
echo [run-web] Opening web browsers...
timeout /t 2 >nul
start http://localhost:8501/
start http://127.0.0.1:8090/
.venv\Scripts\python -m uvicorn web.backend.app:app --host 127.0.0.1 --port 8090
goto end

:exit
echo.
echo Thank you for using Soccer Hybrid Pipeline! Exiting...
timeout /t 2 >nul
exit /b 0

:end
echo.
echo =====================================================================
echo Web services have terminated.
echo =====================================================================
echo.
pause
goto menu
