@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install PySide6-Essentials Pillow pytest
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pytest tests/test_director_v2.py -q
if errorlevel 1 goto fail
call Director-2.0.bat
exit /b
:fail
echo Setup failed. Read the error above.
pause
exit /b 1
