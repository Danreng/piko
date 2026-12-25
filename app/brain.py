"""Cerebro: Gemini (con herramientas) o MockBrain para probar sin clave.

Sin GEMINI_API_KEY usa MockBrain: entiende órdenes simples en español
(«abre brave», «busca archivo informe», «qué hora es») para que puedas
probar interfaz, estado y herramientas sin gastar cuota.
"""
import os
import re
import unicodedata
from datetime import datetime

from . import tools
from .personality import system_prompt
from .state import PetState


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.lower())
        if unicodedata.category(c) != "Mn"
    )


CURRENT_MARKERS = (
    "ultimo", "ultima", "actual", "actualmente", "hoy", "ahora",
    "este ano", "esta temporada", "campeon", "ganador", "quien gano",
    "resultado", "precio", "cotizacion", "noticia", "clima",
    "hasta la fecha", "mas reciente", "nuevo modelo", "mejor ia",
    "mejor modelo", "ranking", "lanzamiento", "version mas reciente",
)


def needs_current_info(text: str) -> bool:
    """Detecta preguntas que no deben responderse solo de memoria."""
    folded = _fold(text)
    # Opiniones: se responden conversando, sin buscar, salvo petición expresa.
    if any(p in folded for p in ("que piensas", "que opinas", "tu opinion")) \
            and "busca" not in folded:
        return False
    if any(marker in folded for marker in CURRENT_MARKERS):
        return True
    # Años recientes/futuros mencionados explícitamente.
    years = [int(y) for y in re.findall(r"\b(20\d{2})\b", folded)]
    return any(year >= datetime.now().year - 1 for year in years)


def current_search_queries(text: str) -> list[str]:
    """Consultas cortas y variadas: los buscadores rinden mejor así."""
    year = datetime.now().year
    cleaned = re.sub(r"[¿?¡!]", "", text).strip()
    folded = _fold(cleaned)
    queries = [f"{cleaned} {year}"]

    keywords = re.sub(
        r"\b(puedes|podrias|decirme|dime|quien es|quien fue|cual es|"
        r"cual fue|por favor|busca|buscar|en la web|en internet)\b",
        " ", folded,
    )
    keywords = re.sub(r"\s+", " ", keywords).strip()
    if keywords and keywords != folded:
        queries.append(f"{keywords} {year}")

    if "formula 1" in folded or re.search(r"\bf1\b", folded):
        queries.extend([
            f"campeón mundial Fórmula 1 {year}",
            f"Formula 1 world champion {year}",
        ])
    if any(w in folded for w in ("juego", "goty", "game awards", "videojuego")):
        queries.extend([
            f"The Game Awards {year} ganador Juego del Año GOTY",
            f"Game of the Year winner {year} The Game Awards",
        ])
    return list(dict.fromkeys(queries))


def with_current_context(text: str) -> str:
    """Busca antes de llamar al LLM y le entrega evidencia actual.

    Así no dependemos de que el modelo decida usar web_search: en
    preguntas de actualidad la búsqueda ocurre siempre.
    """
    if not needs_current_info(text):
        return text

    # Clima: dato directo de Open-Meteo, sin pasar por buscadores.
    folded_text = _fold(text)
    if any(w in folded_text for w in ("clima", "temperatura", "llover",
                                      "lluvia", "pronostico")):
        weather = tools.get_weather()
        return (
            f"{text}\n\n[Datos de clima consultados ahora]\n{weather}\n"
            "[Responde con estos datos exactos, en 1-2 frases cariñosas.]"
        )

    queries = current_search_queries(text)
    results = tools.web_search_multi(queries, limit=8)

    # Para campeones/ganadores, leer además la primera fuente: el
    # resumen del buscador a veces no basta para confirmar.
    evidence = ""
    folded = _fold(text)
    if any(w in folded for w in ("campeon", "ganador", "ganadores",
                                  "quien gano", "premio", "goty")):
        urls = re.findall(r"https?://\S+", results)
        if urls:
            page = tools.web_fetch(urls[0], max_chars=2500, timeout=8)
            if page and not page.startswith("No pude"):
                evidence = f"\n[Texto de la primera fuente]\n{page}\n"

    return (
        f"{text}\n\n[Contexto web buscado automáticamente el "
        f"{datetime.now().strftime('%d/%m/%Y')}]\n{results}{evidence}"
        "[Responde usando estos resultados y nombra el dato confirmado. "
        "Si de verdad no lo confirman, di que buscaste pero no quedó "
        "confirmado; no uses tu memoria para completar campeones, "
        "precios, fechas ni resultados.]"
    )

GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
              "{model}:generateContent")


class MockBrain:
    def reply(self, text: str, state: PetState) -> str:
        t = text.lower().strip()
        m = re.search(r"abre (?:el programa )?(.+)", t)
        if m and "archivo" not in t:
            return tools.run_tool("open_program", {"name": m.group(1).strip()})
        m = re.search(r"busca (?:el )?archivo (.+)", t)
        if m:
            return tools.run_tool("search_files", {"query": m.group(1).strip()})
        if "hora" in t or "fecha" in t:
            return tools.run_tool("get_time", {})
        m = re.search(r"(https?://\S+)", text)
        if m:
            page = tools.run_tool("web_fetch", {"url": m.group(1)})
            return f"Leí la página. Empieza así: {page[:300]}…"
        face = {"happy": "¡Estoy feliz! ", "sleepy": "*bostezo* ",
                "sad": "Estoy un poco triste… "}.get(state.face, "")
        return (f"{face}Te escuché decir: «{text}». "
                "Estoy en modo prueba sin cerebro; pon tu GEMINI_API_KEY "
                "en .env y conversamos de verdad.")


class GeminiBrain:
    def __init__(self, api_key: str, model: str | None = None):
        self.api_key = api_key
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.history: list[dict] = []

    @staticmethod
    def _safe_window(history: list[dict], limit: int = 20) -> list[dict]:
        """Recorta el historial sin romper parejas llamada/respuesta.

        Gemini exige que un functionResponse venga justo después de su
        functionCall; si el recorte deja una respuesta huérfana al
        principio, devuelve 400. Se descartan entradas iniciales hasta
        empezar en un turno de texto del usuario.
        """
        window = history[-limit:]
        while window:
            first = window[0]
            parts = first.get("parts", [])
            if first.get("role") == "user" and any("text" in p for p in parts):
                break
            window = window[1:]
        return window

    def reply(self, text: str, state: PetState) -> str:
        import httpx

        prompt_text = with_current_context(text)
        self.history.append({"role": "user", "parts": [{"text": prompt_text}]})
        for _ in range(6):  # hasta 6 rondas de herramientas
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt(state)}]},
                "contents": self._safe_window(self.history),
                "tools": tools.gemini_tool_declarations(),
            }
            # La clave va en cabecera, nunca en la URL: así no aparece
            # en mensajes de error ni registros.
            resp = httpx.post(
                GEMINI_URL.format(model=self.model),
                headers={"x-goog-api-key": self.api_key},
                json=payload, timeout=60,
            )
            if resp.status_code >= 400:
                detail = ""
                try:
                    detail = resp.json()["error"]["message"]
                except Exception:
                    detail = resp.text[:200]
                # Historial corrupto (p. ej. parejas rotas): se limpia y
                # se reintenta una vez solo con el mensaje actual.
                if resp.status_code == 400 and len(self.history) > 1:
                    self.history = [{"role": "user",
                                     "parts": [{"text": prompt_text}]}]
                    continue
                raise RuntimeError(
                    f"Gemini {resp.status_code} ({self.model}): {detail}")
            parts = (resp.json()["candidates"][0]["content"]["parts"])
            calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not calls:
                answer = "".join(p.get("text", "") for p in parts).strip()
                self.history.append({"role": "model",
                                       "parts": [{"text": answer}]})
                return answer or "…"
            self.history.append({"role": "model", "parts": parts})
            results = []
            for call in calls:
                result = tools.run_tool(call["name"], call.get("args", {}))
                fr = {"name": call["name"],
                      "response": {"result": result}}
                if call.get("id"):  # Gemini 3 empareja por id
                    fr["id"] = call["id"]
                results.append({"functionResponse": fr})
            self.history.append({"role": "user", "parts": results})
        return "Me lié con las herramientas, ¿lo intentamos otra vez?"


def make_brain():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return GeminiBrain(key) if key else MockBrain()
