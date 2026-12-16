@echo off
REM Starts the mock Calendly API (port 8801) and the Integration Builder (port 8800).
cd /d %~dp0
REM Settings in .env are loaded by the app itself.
set NO_PROXY=localhost,127.0.0.1
start "Mock Calendly API" /min python -m mock_apis.calendly_mock
timeout /t 2 >nul
echo.
echo   Integration Builder:  http://localhost:8800
echo   Mock Calendly API:    http://localhost:8801/api-docs
echo.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8800
