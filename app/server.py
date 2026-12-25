"""Servidor local: sirve la interfaz y el chat por WebSocket.

Arranque:  python -m app.server   ->  http://127.0.0.1:18765
Solo escucha en localhost: nada queda expuesto a la red.
"""
import os
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .brain import make_brain
from .state import StateStore
from .voice import ALLOWED_VOICES, DEFAULT_VOICE, synthesize

ROOT = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    """Carga ROOT/.env en el entorno (la ventana ya no usa run.bat)."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"\''))


_load_env()
app = FastAPI(title="Tamagotchi asistente")
store = StateStore(str(ROOT / "tamagochi.db"))
brain = make_brain()

app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html",
                        headers={"Cache-Control": "no-store"})


@app.get("/api/state")
def api_state():
    s = store.load()
    return {"mood": s.mood, "energy": s.energy, "friendship": s.friendship,
            "interactions": s.interactions, "face": s.face,
            "brain": type(brain).__name__,
            "voice": DEFAULT_VOICE, "voices": ALLOWED_VOICES}


def _windows_toast(title: str, body: str) -> None:
    """Notificación nativa de Windows, aunque Piko esté en la bandeja."""
    import subprocess
    import sys
    if sys.platform != "win32":
        return
    xml = (
        "<toast><visual><binding template=\"ToastGeneric\">"
        f"<text>{title}</text><text>{body}</text>"
        "</binding></visual></toast>"
    )
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, "
        "Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
        f"$xml.LoadXml('{xml}'); "
        "$toast = New-Object Windows.UI.Notifications.ToastNotification $xml; "
        "[Windows.UI.Notifications.ToastNotificationManager]::"
        "CreateToastNotifier('Piko').Show($toast)"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
             "-Command", script],
            creationflags=0x0800_0000,
        )
    except OSError:
        pass


@app.get("/api/recordatorios")
def api_recordatorios():
    """Recordatorios vencidos; avisa también con notificación de Windows."""
    from . import memory
    due = memory.due_reminders()
    for r in due:
        _windows_toast("Piko te recuerda", r.get("text", ""))
    return {"due": due}


@app.get("/api/diagnostico")
def api_diagnostico():
    """Prueba rápida de proveedores, para pegar el resultado si algo falla."""
    from . import tools

    query = "campeón Fórmula 1 2026"
    checks = {}
    for name, fn in [
        ("google_noticias", lambda: tools._google_news(query, 3)),
        ("wikipedia", lambda: tools._wikipedia(query, 3)),
        ("clima", lambda: [tools.get_weather()]),
    ]:
        try:
            result = fn()
            checks[name] = {"ok": bool(result),
                            "ejemplo": str(result[0])[:220] if result else ""}
        except Exception as exc:
            checks[name] = {"ok": False, "error": str(exc)[:220]}
    return checks


@app.post("/api/tts")
async def api_tts(request: Request):
    payload = await request.json()
    text = str(payload.get("text", ""))[:1200]
    voice = payload.get("voice")
    try:
        audio = await synthesize(text, voice)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=503)
    return Response(content=audio, media_type="audio/mpeg")


@app.websocket("/ws")
async def ws_chat(ws: WebSocket):
    await ws.accept()
    while True:
        text = await ws.receive_text()
        state = store.load()
        await ws.send_json({"type": "face", "face": "thinking"})
        try:
            answer = brain.reply(text, state)
        except Exception as exc:
            answer = f"Uy, algo falló en mi cerebro: {exc}"
        state = store.register_interaction(state)
        await ws.send_json({
            "type": "reply", "text": answer, "face": state.face,
            "mood": state.mood, "energy": state.energy,
            "friendship": state.friendship,
        })


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("TAMAGOCHI_PORT", "18765"))
    uvicorn.run(app, host="127.0.0.1", port=port)
