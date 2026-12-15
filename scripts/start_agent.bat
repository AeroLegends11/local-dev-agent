@echo off
REM Double-click this file any time to start the Local Dev Agent.
REM It activates the Python virtual environment, starts the local web
REM server, and opens your browser to the chat page automatically.

cd /d "%~dp0\.."

if not exist ".venv\Scripts\activate.bat" (
    echo.
    echo It looks like setup hasn't run yet.
    echo Please run scripts\install_windows.ps1 first ^(right-click it,
    echo choose "Run with PowerShell"^), then try this file again.
    echo.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat

REM Open the browser 3 seconds after the server starts, in the background.
start "" cmd /c "timeout /t 3 >nul && start http://127.0.0.1:8765"

echo.
echo Starting Local Dev Agent... your browser will open automatically.
echo Keep this window open while you use the agent. Close it to stop.
echo.

python -m uvicorn agent.server:app --host 127.0.0.1 --port 8765

pause
