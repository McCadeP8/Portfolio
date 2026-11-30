@echo off
REM Start the NBA Killfeed dashboard if needed, then open the browser.
cd /d "%~dp0"
curl -s -o nul http://localhost:8533/_stcore/health
if errorlevel 1 (
    start "NBA Killfeed server" /min python -m streamlit run app.py --server.headless true --server.port 8533
    for /l %%i in (1,1,30) do (
        timeout /t 1 /nobreak >nul
        curl -s -o nul http://localhost:8533/_stcore/health && goto open
    )
)
:open
start "" http://localhost:8533
