@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Install The Director 2.0 first with Install-Director-2.0.bat.
  pause
  exit /b 1
)
if not exist "director_studio_v2\core.py" (
  echo The Director 2.0 files are missing. Extract the 2.0 release first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m director_studio_v2.progress_app
if errorlevel 1 pause
