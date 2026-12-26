@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
".venv\Scripts\python.exe" -m pip install PySide6-Essentials pytest
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pytest tests/test_director_studio.py -q
if errorlevel 1 goto fail
call Director.bat
exit /b
:fail
pause
exit /b 1
