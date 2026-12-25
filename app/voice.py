"""Voz natural de Piko con edge-tts (femenina, en español).

La síntesis ocurre en el PC de Dan; si edge-tts o la red fallan, la
interfaz usa como respaldo una voz femenina del navegador.
"""
import os
import re

DEFAULT_VOICE = os.getenv("PIKO_VOICE", "es-CO-SalomeNeural")
ALLOWED_VOICES = {
    "es-CO-SalomeNeural": "Salomé (Colombia)",
    "es-VE-PaolaNeural": "Paola (Venezuela)",
    "es-MX-DaliaNeural": "Dalia (México)",
    "es-ES-ElviraNeural": "Elvira (España)",
}


def clean_for_speech(text: str) -> str:
    """Quita markdown, enlaces y emojis para que no los lea en voz alta."""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#>]", "", text)
    # Emojis y símbolos pictográficos más comunes.
    text = re.sub(
        r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]",
        "",
        text,
    )
    return re.sub(r"\s+", " ", text).strip()


async def synthesize(text: str, voice: str | None = None) -> bytes:
    """Devuelve MP3 con la voz elegida. Lanza RuntimeError si no puede."""
    chosen = voice if voice in ALLOWED_VOICES else DEFAULT_VOICE
    spoken = clean_for_speech(text)
    if not spoken:
        raise RuntimeError("No hay texto para decir.")
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError(
            "edge-tts no está instalado; ejecuta pip install -r requirements.txt"
        ) from exc

    communicate = edge_tts.Communicate(
        spoken,
        chosen,
        rate=os.getenv("PIKO_VOICE_RATE", "+4%"),
        pitch=os.getenv("PIKO_VOICE_PITCH", "+6Hz"),
    )
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    if not audio:
        raise RuntimeError("edge-tts no devolvió audio.")
    return bytes(audio)
