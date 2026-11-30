@echo off
REM Pull newly final games from ESPN and rebuild every table.
cd /d "%~dp0"
if not exist logs mkdir logs
echo ==== %DATE% %TIME% ==== >> logs\nightly_update.log
python -W ignore -m killfeed.build --fetch >> logs\nightly_update.log 2>&1
