@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-ball\Scripts\python.exe" (
    call setup-ball.bat || exit /b 1
) else if not exist "workspace\ball\models\balltrack_best.pth" (
    call setup-ball.bat || exit /b 1
)
if not exist "workspace\ball\models\balltrack_best.pth" exit /b 1
set "PY=.venv-ball\Scripts\python.exe"
set "WEIGHTS=workspace\ball\models\yolo26s-pose.pt"
set "YOLO_CONFIG_DIR=%CD%\workspace\ball\yoloconfig"
set "YOLO_OFFLINE=true"
uv pip install --python "%PY%" torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128 || exit /b 1
rem Keep the optional pose stack separate from the tracker environment.
uv pip install --python "%PY%" --target workspace/ball/rally-deps --no-deps ultralytics==8.4.260 ultralytics-thop matplotlib pyparsing fonttools cycler python-dateutil six kiwisolver contourpy scipy psutil pyyaml requests urllib3 idna charset-normalizer certifi polars polars-runtime-32 tqdm colorama packaging || exit /b 1
if not exist "%WEIGHTS%" (
    curl.exe --fail --location --retry 2 "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26s-pose.pt" -o "%WEIGHTS%.part" || exit /b 1
    powershell.exe -NoProfile -Command "if ((Get-FileHash -LiteralPath ($env:WEIGHTS+'.part')).Hash -ne 'A083ADB42303728AE14C4BD6BD56D80DA46F82FB2564DBD6F31DCC92EA321646') { throw 'Unexpected checkpoint hash' }" || exit /b 1
    move "%WEIGHTS%.part" "%WEIGHTS%" >nul || exit /b 1
)
"%PY%" -c "import sys;sys.path.insert(0,'tracking');from rally_worker import load_pose;load_pose()" || exit /b 1
echo Auto Rally ready.
endlocal
