@echo off
REM Start the NFL Play Sim static server if needed, then open the viewer.
cd /d "%~dp0"
curl -s -o nul http://127.0.0.1:8790/web/
if errorlevel 1 (
    start "NFL Play Sim server" /min python -m http.server 8790 --bind 127.0.0.1
    for /l %%i in (1,1,15) do (
        timeout /t 1 /nobreak >nul
        curl -s -o nul http://127.0.0.1:8790/web/ && goto open
    )
)
:open
start "" http://127.0.0.1:8790/web/
