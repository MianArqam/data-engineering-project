@echo off
REM Start Postgres + Redpanda from repo root (double-click or: .\start-db.cmd in PowerShell)

cd /d "%~dp0"

if not exist .env (
  copy /Y .env.example .env
  echo [start-db] Created .env from .env.example
)

set "DOCKER_CMD=docker"
where docker >nul 2>nul
if %errorlevel% neq 0 (
  if exist "C:\Program Files\Docker\Docker\resources\bin\docker.exe" (
    set "DOCKER_CMD=C:\Program Files\Docker\Docker\resources\bin\docker.exe"
  ) else if exist "%LocalAppData%\Programs\Docker\Docker\resources\bin\docker.exe" (
    set "DOCKER_CMD=%LocalAppData%\Programs\Docker\Docker\resources\bin\docker.exe"
  ) else (
    echo.
    echo [start-db] Docker CLI not found on PATH.
    echo 1 Open "Docker Desktop" from the Start Menu and wait until it says Engine running.
    echo 2 Close this window, open a NEW PowerShell or CMD, and run:  .\start-db.cmd
    echo 3 If it still fails: Docker Settings -^> General -^> "Use Docker Compose V2" enabled
    echo    and ensure "Add CLI to system PATH" is on, then sign out of Windows or reboot.
    echo.
    exit /b 1
  )
)

echo [start-db] Using: %DOCKER_CMD%
"%DOCKER_CMD%" compose up -d
if %errorlevel% neq 0 (
  echo [start-db] compose failed. Is Docker Desktop running?
  exit /b 1
)
"%DOCKER_CMD%" compose ps
echo.
echo If postgres shows "running", JDBC is: localhost:5433  database: soccer_dw
