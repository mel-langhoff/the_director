@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Install The Director 2.0 before running the Stencil Guard update.
  pause
  exit /b 1
)
if not exist "director_studio_v2\core.py" (
  echo Director 2.0 source is missing. Extract the 2.0 release first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m director_studio_v2.guard_app
if errorlevel 1 pause
