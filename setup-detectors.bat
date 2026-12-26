@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv-ball\Scripts\python.exe"
if not exist "%PY%" (
    echo Run setup-ball.bat first.
    exit /b 1
)
uv pip install --python "%PY%" "Pillow>=11,<14" || exit /b 1
"%PY%" -X utf8 tracking\install_detectors.py || exit /b 1
endlocal
