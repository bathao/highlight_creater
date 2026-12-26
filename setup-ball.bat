@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>&1 || (
    echo Install uv first, then run setup-ball.bat again.
    exit /b 1
)
set "PY=.venv-ball\Scripts\python.exe"
if not exist "%PY%" (
    uv venv .venv-ball --python 3.12 || exit /b 1
)
uv pip install --python "%PY%" torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128 || exit /b 1
uv pip install --python "%PY%" "av>=15,<20" "numpy>=2,<3" "opencv-python-headless>=4.10,<6" || exit /b 1
if not exist "workspace\ball\models" mkdir "workspace\ball\models"
set "BALL_MODEL=workspace\ball\models\balltrack_best.pth"
if not exist "%BALL_MODEL%" (
    curl.exe --fail --location --retry 2 "https://huggingface.co/linfeng302/RacketVision-Models/resolve/main/checkpoints/balltrack_best.pth" -o "%BALL_MODEL%.part" || exit /b 1
    powershell.exe -NoProfile -Command "if ((Get-FileHash -LiteralPath ($env:BALL_MODEL+'.part')).Hash -ne '00D707B9DB7A49561C411E4765956E79BCD7C7E20C7A0A535073440B3E972342') { throw 'Unexpected checkpoint hash' }" || exit /b 1
    move "%BALL_MODEL%.part" "%BALL_MODEL%" >nul || exit /b 1
)
"%PY%" -c "import sys, torch, cv2, av; sys.path.insert(0,'tracking');from net import BallTrack; print(torch.cuda.get_device_name()); BallTrack().eval().cuda()" || exit /b 1
echo BallTrack ready. Optional main table mode uses Ollama with qwen3-vl:8b.
endlocal
