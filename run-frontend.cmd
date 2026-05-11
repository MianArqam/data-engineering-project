@echo off
REM Vite SPA — open http://localhost:5173/ui/

cd /d "%~dp0web\frontend"
if not exist node_modules npm install
npm run dev -- --host
