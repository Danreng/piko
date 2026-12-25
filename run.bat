@echo off
REM Arranque en Windows: crea el entorno la primera vez y abre Piko.
cd /d %~dp0
if not exist .venv (
  py -m venv .venv
)
.venv\Scripts\python -c "import fastapi, uvicorn, httpx, edge_tts" 2>nul
if errorlevel 1 (
  echo Instalando dependencias de Piko...
  .venv\Scripts\pip install -r requirements.txt
)
if exist .env (
  for /f "usebackq tokens=1,* delims==" %%a in (".env") do set %%a=%%b
)
start http://127.0.0.1:18765
.venv\Scripts\python -m app.server
pause
