@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Install Director 2.0 first.
  pause
  exit /b 1
)
if not exist "director_studio_v2\guard_app.py" (
  echo Install Director Stencil Guard first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m director_studio_v2.memory_app
if errorlevel 1 pause
