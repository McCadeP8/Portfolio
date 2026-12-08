@echo off
REM Nightly Summit data pull (run by Windows Task Scheduler at 5:00 AM).
cd /d "%~dp0"
if not exist logs mkdir logs
echo ==== %DATE% %TIME% ==== >> logs\nightly_update.log
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -X utf8 -W ignore -m summit.pipeline >> logs\nightly_update.log 2>&1
