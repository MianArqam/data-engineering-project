@echo off
REM FastAPI default port 8090 (see web\frontend\.env.development API_PROXY_TARGET).

cd /d "%~dp0"
python -m pip install fastapi uvicorn psycopg2-binary python-dotenv -q
python -m uvicorn web.backend.app:app --host 127.0.0.1 --port 8090 --reload
