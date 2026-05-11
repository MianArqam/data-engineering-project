@echo off
REM One-time Docker Desktop install (Windows Package Manager).
REM Requires: Windows 10/11, winget enabled, Administrator recommended (UAC may appear).

echo.
echo === Docker Desktop installer (downloads ~600+ MB) ===
echo Close this window if you prefer to install manually from https://docker.com/products/docker-desktop
echo.

winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements

echo.
echo === Next steps ===
echo  1. Open "Docker Desktop" from the Start Menu and finish first-run setup (WSL/Hyper-V if prompted).
echo  2. Wait until Docker shows "Running" / whale icon idle.
echo  3. In this project folder run: start-db.cmd
echo  4. Then run: run-api.cmd  and  run-frontend.cmd
echo.
pause
