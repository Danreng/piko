"""FASE 2 — Voz en tiempo real con Pipecat (opcional, no bloquea el núcleo).

Diseño previsto (verificar contra https://docs.pipecat.ai al activarlo,
la API evoluciona rápido):

    Micrófono -> Silero VAD -> Whisper (local) -> Gemini (con las mismas
    herramientas de app/tools.py) -> Kokoro (local) -> Altavoz

Transporte: SmallWebRTC o WebSocket local, para conectar la misma
interfaz web (static/index.html) sin cuentas ni nube. El estado
tamagotchi (app/state.py) y la personalidad (app/personality.py) se
reutilizan tal cual: el system prompt se regenera con cada turno.

Instalación cuando toque:
    pip install -r requirements-voice.txt
"""
# TODO(fase 2): implementar el pipeline Pipecat reutilizando
# brain/tools/state. Mantener este módulo sin imports pesados hasta
# entonces para que el núcleo siga arrancando en <1 s.
