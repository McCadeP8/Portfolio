@echo off
REM Pull newly final games (NBA Killfeed's fetcher) and rebuild the Bonus Stats tables.
cd /d "%~dp0"
if not exist logs mkdir logs
echo ==== %DATE% %TIME% ==== >> logs\nightly_update.log
python -W ignore -m bonus.build --fetch >> logs\nightly_update.log 2>&1
