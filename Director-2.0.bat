@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Install-Director-2.0.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m director_studio_v2
if errorlevel 1 pause
