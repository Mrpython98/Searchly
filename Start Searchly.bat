@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Setting up Searchly. Python 3.10 or newer and internet access are required.
  py -3 -m venv .venv
  if errorlevel 1 goto fail
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
start "Searchly" ".venv\Scripts\pythonw.exe" main.py
exit /b 0
:fail
echo Setup failed. Install Python 3 with the Python launcher, then try again.
pause
exit /b 1
