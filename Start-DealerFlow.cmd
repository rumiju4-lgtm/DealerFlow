@echo off
setlocal
pushd "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Create the DealerFlow virtual environment first. See README.md.
    pause
    popd
    exit /b 1
)
".venv\Scripts\python.exe" -m dealerflow
set "DEALERFLOW_EXIT=%ERRORLEVEL%"
if not "%DEALERFLOW_EXIT%"=="0" pause
popd
exit /b %DEALERFLOW_EXIT%
