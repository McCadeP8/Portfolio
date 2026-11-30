@echo off
REM Nightly NBA State Lab update (run by Windows Task Scheduler).
cd /d "%~dp0"
if not exist logs mkdir logs
echo ==== %DATE% %TIME% ==== >> logs\nightly_update.log
".venv\Scripts\python.exe" -W ignore -m nba_state_lab.pipeline --nightly >> logs\nightly_update.log 2>&1
