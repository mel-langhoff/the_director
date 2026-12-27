@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" director_stage_manager.py
if errorlevel 1 pause
