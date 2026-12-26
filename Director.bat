@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m director_studio
if errorlevel 1 pause
