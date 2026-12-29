@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv-ball\Scripts\python.exe" (
    echo Run setup-rally.bat first.
    pause
    exit /b 1
)
".venv-ball\Scripts\python.exe" -X utf8 -m tracking.serve_review --test-project %*
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
