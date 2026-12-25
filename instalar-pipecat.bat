@echo off
REM Fase Pipecat (opcional): instala el pipeline de voz en tiempo real.
REM Es pesado (Whisper + Kokoro locales); el modo continuo del navegador
REM ya funciona sin esto. Solo si quieres voz 100%% local.
cd /d %~dp0
.venv\Scripts\pip install -r requirements-voice.txt
echo Pipecat instalado. El pipeline vive en app\voice_pipecat.py
pause
