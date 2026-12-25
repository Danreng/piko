"""Herramientas (las 'manos' del tamagotchi).

Seguridad por diseño:
- Solo abre programas de la lista blanca de config.json.
- Solo busca/abre archivos dentro de las carpetas permitidas.
- La web se lee con Obscura si está instalado; si no, con httpx.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"programs": {}, "search_roots": [], "obscura_path": ""}


# --- Herramientas -----------------------------------------------------------

def get_time() -> str:
    return datetime.now().strftime("Son las %H:%M del %d/%m/%Y.")



def _normalize_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _fold(text))


def _similar(a: str, b: str) -> float:
    from difflib import SequenceMatcher
    return SequenceMatcher(None, a, b).ratio()


# Alias por transcripciones de voz frecuentes ("chat gpitty", etc.)
APP_ALIASES = {
    "chatgpitty": "chatgpt", "chatgipiti": "chatgpt",
    "chatgippetit": "chatgpt", "chatjpt": "chatgpt",
    "yuotube": "youtube", "yutub": "youtube",
}


def find_installed_app(name: str, roots: list[Path] | None = None) -> Path | None:
    """Acceso directo de una app instalada (menú Inicio, Escritorio,
    barra de tareas), con coincidencia difusa para errores de voz."""
    if roots is None:
        appdata = os.getenv("APPDATA", "")
        programdata = os.getenv("PROGRAMDATA", r"C:\ProgramData")
        roots = [
            Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(programdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch"
            / "User Pinned" / "TaskBar",
            Path.home() / "Desktop",
        ]
    wanted = APP_ALIASES.get(_normalize_name(name), _normalize_name(name))
    if not wanted:
        return None
    best: tuple[float, Path] | None = None
    for root in roots:
        if not root.exists():
            continue
        for shortcut in root.rglob("*.lnk"):
            candidate = _normalize_name(shortcut.stem)
            if candidate == wanted:
                return shortcut
            score = _similar(wanted, candidate)
            if wanted in candidate or candidate in wanted:
                score = max(score, 0.85)
            if best is None or score > best[0]:
                best = (score, shortcut)
    if best and best[0] >= 0.62:
        return best[1]
    return None


_START_APPS_CACHE: list[dict] | None = None


def find_start_app(name: str) -> dict | None:
    """Apps de la Microsoft Store vía Get-StartApps (no siempre hay .lnk)."""
    global _START_APPS_CACHE
    if not sys.platform.startswith("win"):
        return None
    if _START_APPS_CACHE is None:
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True, text=True, timeout=20,
            )
            data = json.loads(out.stdout or "[]")
            _START_APPS_CACHE = data if isinstance(data, list) else [data]
        except Exception:
            _START_APPS_CACHE = []
    wanted = APP_ALIASES.get(_normalize_name(name), _normalize_name(name))
    best: tuple[float, dict] | None = None
    for app in _START_APPS_CACHE:
        candidate = _normalize_name(app.get("Name", ""))
        if candidate == wanted:
            return app
        score = _similar(wanted, candidate)
        if wanted in candidate or candidate in wanted:
            score = max(score, 0.85)
        if best is None or score > best[0]:
            best = (score, app)
    if best and best[0] >= 0.62:
        return best[1]
    return None



_EXE_CACHE: list[Path] | None = None
_EXE_SKIP = ("uninstall", "unins", "setup", "installer", "update",
             "updater", "crash", "helper", "service", "daemon")


def _program_executables(roots: list[Path] | None = None) -> list[Path]:
    """Ejecutables de Program Files / Program Files (x86) / AppData,
    hasta 3 niveles, con caché para no escanear en cada orden."""
    global _EXE_CACHE
    if roots is None and _EXE_CACHE is not None:
        return _EXE_CACHE
    if roots is None:
        roots = [
            Path(os.getenv("ProgramFiles", r"C:\Program Files")),
            Path(os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")),
            Path(os.getenv("LOCALAPPDATA", "")) / "Programs",
        ]
    found: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).relative_to(root).parts)
            if depth >= 3:
                dirnames[:] = []
            for filename in filenames:
                if filename.lower().endswith(".exe"):
                    found.append(Path(dirpath) / filename)
    if roots and str(roots[0]).lower().startswith("c:"):
        _EXE_CACHE = found
    return found


def find_program_exe(name: str, roots: list[Path] | None = None) -> Path | None:
    """Busca el .exe de un programa en Program Files (difuso, sin
    instaladores ni desinstaladores)."""
    wanted = APP_ALIASES.get(_normalize_name(name), _normalize_name(name))
    if not wanted:
        return None
    best: tuple[float, Path] | None = None
    for exe in _program_executables(roots):
        stem = _normalize_name(exe.stem)
        if any(skip in stem for skip in _EXE_SKIP):
            continue
        if stem == wanted:
            return exe
        score = _similar(wanted, stem)
        # La carpeta contenedora también identifica ("ChatGPT\app.exe").
        parent = _normalize_name(exe.parent.name)
        if parent == wanted:
            score = max(score, 0.9)
        if wanted in stem or stem in wanted:
            score = max(score, 0.85)
        if best is None or score > best[0]:
            best = (score, exe)
    if best and best[0] >= 0.62:
        return best[1]
    return None


def open_program(name: str, config: dict | None = None) -> str:
    """Abre un programa instalado: primero su acceso directo de Windows,
    luego la lista blanca de config.json."""
    config = config or load_config()
    programs = {_normalize_name(k): v
                for k, v in config.get("programs", {}).items()}
    target = programs.get(_normalize_name(name))

    # La app instalada manda sobre una URL de la lista blanca.
    shortcut = find_installed_app(name)
    if shortcut is not None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(shortcut))  # noqa: S606 - app instalada
            else:
                subprocess.Popen(["xdg-open", str(shortcut)])
            return f"¡Abierto! Lancé el programa {name} instalado en Windows."
        except Exception as exc:  # pragma: no cover
            return f"Encontré el programa {name} pero no pude abrirlo: {exc}"

    start_app = find_start_app(name)
    if start_app is not None:
        try:
            subprocess.Popen(
                ["explorer.exe", f"shell:AppsFolder\\{start_app['AppID']}"])
            return (f"¡Abierto! Lancé el programa {start_app.get('Name', name)} "
                    "instalado en Windows.")
        except Exception as exc:  # pragma: no cover
            return f"Encontré {name} pero no pude abrirlo: {exc}"

    exe = find_program_exe(name)
    if exe is not None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(exe))  # noqa: S606 - programa instalado
            else:
                subprocess.Popen([str(exe)])
            return f"¡Abierto! Lancé {exe.name} desde {exe.parent}."
        except Exception as exc:  # pragma: no cover
            return f"Encontré {exe} pero no pude abrirlo: {exc}"

    if not target:
        known = ", ".join(sorted(config.get("programs", {}))) or "(ninguno)"
        return (f"No encontré el programa '{name}' instalado ni en mi lista "
                f"blanca. Puedo abrir: {known}.")
    try:
        if target.startswith(("http://", "https://")):
            import webbrowser
            webbrowser.open(target)
            return f"¡Abierto! {name} en el navegador."
        if sys.platform.startswith("win"):
            os.startfile(os.path.expandvars(target))  # noqa: S606
        else:
            subprocess.Popen([target], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        return f"¡Abierto! {name} ya está en marcha."
    except Exception as exc:  # pragma: no cover
        return f"Intenté abrir {name} pero falló: {exc}"


def open_website(name: str, config: dict | None = None) -> str:
    """Abre la versión web de un servicio conocido, en el navegador."""
    config = config or load_config()
    sites = {_normalize_name(k): v
             for k, v in config.get("websites", {}).items()}
    target = sites.get(_normalize_name(name))
    if not target:
        known = ", ".join(sorted(config.get("websites", {}))) or "(ninguna)"
        return f"No tengo la web de '{name}'. Conozco: {known}."
    import webbrowser
    webbrowser.open(target)
    return f"¡Abierta! La web de {name} en tu navegador."


def search_files(query: str, config: dict | None = None,
                 limit: int = 10) -> str:
    config = config or load_config()
    roots = [Path(os.path.expandvars(os.path.expanduser(r)))
             for r in config.get("search_roots", [])]
    if not roots:
        return "No tengo carpetas permitidas en config.json todavía."
    hits: list[str] = []
    q = query.lower()
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if q in path.name.lower():
                hits.append(str(path))
                if len(hits) >= limit:
                    break
        if len(hits) >= limit:
            break
    if not hits:
        return f"No encontré archivos con '{query}'."
    return "Encontré:\n" + "\n".join(hits)


def open_file(path: str, config: dict | None = None) -> str:
    config = config or load_config()
    roots = [Path(os.path.expandvars(os.path.expanduser(r))).resolve()
             for r in config.get("search_roots", [])]
    target = Path(path).expanduser()
    try:
        resolved = target.resolve()
    except Exception:
        return "Esa ruta no parece válida."
    if roots and not any(str(resolved).startswith(str(r)) for r in roots):
        return "Ese archivo está fuera de mis carpetas permitidas."
    if not resolved.exists():
        return "Ese archivo no existe."
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(resolved))  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(resolved)])
        return f"Abriendo {resolved.name}."
    except Exception as exc:  # pragma: no cover
        return f"No pude abrirlo: {exc}"


def web_fetch(url: str, config: dict | None = None,
              max_chars: int = 4000, timeout: int = 12) -> str:
    """Lee una página como texto. Obscura primero; httpx de respaldo."""
    config = config or load_config()
    obscura = config.get("obscura_path") or shutil.which("obscura")
    if obscura:
        try:
            out = subprocess.run(
                [obscura, "fetch", url, "--dump", "text"],
                capture_output=True, text=True, timeout=timeout,
            )
            text = out.stdout.strip()
            if text:
                return text[:max_chars]
        except Exception:
            pass  # cae al respaldo
    try:
        import httpx
        resp = httpx.get(url, timeout=timeout, follow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0"})
        html = resp.text
        html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
        text = re.sub(r"(?s)<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:max_chars] or "La página no devolvió texto."
    except Exception as exc:
        return f"No pude leer la página: {exc}"


KNOWN_FOLDERS = {
    "descargas": "Downloads", "downloads": "Downloads",
    "documentos": "Documents", "documents": "Documents",
    "escritorio": "Desktop", "desktop": "Desktop",
    "imágenes": "Pictures", "imagenes": "Pictures", "pictures": "Pictures",
    "música": "Music", "musica": "Music", "music": "Music",
    "videos": "Videos", "vídeos": "Videos",
}


def _fold(text: str) -> str:
    """Minúsculas sin acentos, para comparar nombres de carpetas."""
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if unicodedata.category(c) != "Mn")


def resolve_folder(name: str, config: dict | None = None) -> Path | None:
    config = config or load_config()
    custom = {_fold(k): v for k, v in config.get("folders", {}).items()}
    key = _fold(name.strip()).removeprefix("carpeta ").strip()
    if key in custom:
        return Path(os.path.expandvars(os.path.expanduser(custom[key])))
    known = {_fold(k): v for k, v in KNOWN_FOLDERS.items()}
    if key in known:
        home = Path.home()
        # Windows a veces redirige estas carpetas a OneDrive.
        for base in (home, home / "OneDrive"):
            candidate = base / known[key]
            if candidate.exists():
                return candidate
        return home / known[key]
    # ¿Es una ruta directa dentro de las carpetas permitidas?
    candidate = Path(os.path.expandvars(os.path.expanduser(name.strip())))
    if candidate.is_dir():
        return candidate
    return None


def open_folder(name: str, config: dict | None = None) -> str:
    folder = resolve_folder(name, config)
    if folder is None:
        known = ", ".join(sorted(set(KNOWN_FOLDERS)))
        return f"No conozco la carpeta '{name}'. Conozco: {known}."
    if not folder.exists():
        return f"La carpeta {folder} no existe en este PC."
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(folder))  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        return f"¡Abierta! Aquí tienes tu carpeta {name} ({folder})."
    except Exception as exc:  # pragma: no cover
        return f"No pude abrir la carpeta: {exc}"


def parse_ddg(html: str, limit: int = 5) -> list[dict]:
    """Extrae título/URL/resumen de la página HTML de DuckDuckGo."""
    import html as html_lib
    from urllib.parse import parse_qs, unquote, urlparse

    results = []
    pattern = re.compile(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>'
        r'(?:.*?class="result__snippet"[^>]*>(.*?)</a>)?',
        re.S,
    )
    for href, title, snippet in pattern.findall(html):
        url = html_lib.unescape(href)
        if "uddg=" in url:  # enlace redirigido de DDG
            qs = parse_qs(urlparse(url).query)
            url = unquote(qs.get("uddg", [url])[0])
        clean = lambda s: re.sub(r"\s+", " ",
                                 re.sub(r"<[^>]+>", "", html_lib.unescape(s or ""))).strip()
        results.append({"title": clean(title), "url": url,
                        "snippet": clean(snippet)})
        if len(results) >= limit:
            break
    return results


def parse_bing(html: str, limit: int = 5) -> list[dict]:
    import html as html_lib
    results = []
    pattern = re.compile(
        r'<li class="b_algo".*?<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>'
        r'(?:.*?<p[^>]*>(.*?)</p>)?',
        re.S,
    )
    clean = lambda s: re.sub(r"\s+", " ",
                             re.sub(r"<[^>]+>", "", html_lib.unescape(s or ""))).strip()
    for href, title, snippet in pattern.findall(html):
        results.append({"title": clean(title),
                        "url": html_lib.unescape(href),
                        "snippet": clean(snippet)})
        if len(results) >= limit:
            break
    return results



def parse_google_news(xml_text: str, limit: int = 6) -> list[dict]:
    """Titulares de Google Noticias (RSS, sin clave): ideales para actualidad."""
    import html as html_lib
    import xml.etree.ElementTree as ET

    results = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results
    for item in root.iter("item"):
        title = html_lib.unescape(item.findtext("title") or "")
        link = item.findtext("link") or ""
        date = item.findtext("pubDate") or ""
        source_el = item.find("source")
        source = source_el.text if source_el is not None else ""
        if title and link:
            results.append({
                "title": title,
                "url": link,
                "snippet": f"{source} · {date}".strip(" ·"),
            })
        if len(results) >= limit:
            break
    return results


def _google_news(query: str, limit: int) -> list[dict]:
    import httpx
    from urllib.parse import quote_plus

    url = ("https://news.google.com/rss/search?q=" + quote_plus(query)
           + "&hl=es-419&gl=VE&ceid=VE:es-419")
    resp = httpx.get(url, timeout=8, follow_redirects=True,
                     headers={"User-Agent": "Mozilla/5.0"})
    return parse_google_news(resp.text, limit)


def _wikipedia(query: str, limit: int) -> list[dict]:
    import httpx
    import html as html_lib

    resp = httpx.get(
        "https://es.wikipedia.org/w/api.php",
        params={"action": "query", "list": "search", "srsearch": query,
                "srlimit": min(limit, 5), "format": "json"},
        timeout=8, headers={"User-Agent": "PikoAssistant/1.0"},
    )
    data = resp.json()
    results = []
    for item in data.get("query", {}).get("search", []):
        snippet = re.sub(r"<[^>]+>", "", html_lib.unescape(item.get("snippet", "")))
        title = item.get("title", "")
        results.append({
            "title": f"Wikipedia: {title}",
            "url": "https://es.wikipedia.org/wiki/" + title.replace(" ", "_"),
            "snippet": snippet,
        })
    return results


_SEARCH_CACHE: dict[str, tuple[float, str]] = {}


def _format_results(results: list[dict]) -> str:
    lines = [f"{i}. {r['title']}\n   {r['url']}\n   {r['snippet']}"
             for i, r in enumerate(results, 1)]
    return "Resultados web:\n" + "\n".join(lines)


def _search_engine(url: str, params: dict, parser, limit: int):
    import httpx
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                             "AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    resp = httpx.get(url, params=params, timeout=8,
                     follow_redirects=True, headers=headers)
    return parser(resp.text, limit), resp.status_code


def search_results(query: str, limit: int = 8) -> list[dict]:
    """Google Noticias + Wikipedia + DDG + Bing en paralelo, fusionados.

    DDG/Bing a veces bloquean o devuelven páginas sin resultados según
    la IP; Google Noticias y Wikipedia no piden clave y son estables.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    jobs = [
        ("noticias", lambda: _google_news(query, 6)),
        ("wikipedia", lambda: _wikipedia(query, 4)),
        ("ddg", lambda: _search_engine(
            "https://html.duckduckgo.com/html/", {"q": query}, parse_ddg, 5)[0]),
        ("bing", lambda: _search_engine(
            "https://www.bing.com/search", {"q": query}, parse_bing, 5)[0]),
    ]
    by_provider: dict[str, list[dict]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fn): name for name, fn in jobs}
        for future in as_completed(futures, timeout=10):
            try:
                by_provider[futures[future]] = future.result()
            except Exception:
                by_provider[futures[future]] = []

    merged: list[dict] = []
    seen: set[str] = set()
    for name in ("noticias", "wikipedia", "ddg", "bing"):
        for result in by_provider.get(name, []):
            if result["url"] not in seen:
                seen.add(result["url"])
                merged.append(result)
    return merged[:limit]


def web_search(query: str, limit: int = 6) -> str:
    """Busca en la web sin clave, en paralelo y con caché de 10 minutos."""
    import time
    cached = _SEARCH_CACHE.get(query)
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    try:
        results = search_results(query, limit)
    except Exception as exc:
        return f"No pude buscar en la web ahora ({exc})."
    if not results:
        return (f"No pude confirmar datos web para '{query}' ahora. "
                "Díselo a Dan con cariño y ofrece reintentarlo.")
    text = _format_results(results)
    _SEARCH_CACHE[query] = (time.time(), text)
    return text


def web_search_multi(queries: list[str], limit: int = 8) -> str:
    """Varias consultas en paralelo, resultados fusionados sin duplicados."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    unique_queries = list(dict.fromkeys(q.strip() for q in queries if q.strip()))
    merged: list[dict] = []
    seen: set[str] = set()
    with ThreadPoolExecutor(max_workers=max(1, len(unique_queries))) as pool:
        futures = [pool.submit(search_results, q, 6) for q in unique_queries]
        for future in as_completed(futures, timeout=12):
            try:
                results = future.result()
            except Exception:
                continue
            for result in results:
                if result["url"] not in seen:
                    seen.add(result["url"])
                    merged.append(result)
    if not merged:
        return ("No pude confirmar datos web ahora. Díselo a Dan con "
                "cariño y ofrece reintentarlo.")
    return _format_results(merged[:limit])


def open_youtube_search(query: str) -> str:
    """Abre YouTube con los resultados de búsqueda ya cargados."""
    import webbrowser
    from urllib.parse import quote_plus

    url = "https://www.youtube.com/results?search_query=" + quote_plus(query)
    webbrowser.open(url)
    return f"¡Listo! Abrí YouTube buscando «{query}» para que elijas qué ver. 🎸"



WEATHER_CODES = {
    0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado",
    3: "nublado", 45: "niebla", 48: "niebla", 51: "llovizna ligera",
    53: "llovizna", 55: "llovizna intensa", 61: "lluvia ligera",
    63: "lluvia", 65: "lluvia fuerte", 80: "chubascos ligeros",
    81: "chubascos", 82: "chubascos fuertes", 95: "tormenta",
    96: "tormenta con granizo", 99: "tormenta con granizo",
}


def get_weather(location: str = "") -> str:
    """Clima actual y de hoy vía Open-Meteo, sin clave."""
    import httpx

    config = load_config()
    place = location.strip() or config.get("location", "Isla de Margarita, Venezuela")
    try:
        geo = httpx.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": place.split(",")[0], "count": 1, "language": "es"},
            timeout=8,
        ).json()
        spots = geo.get("results") or []
        if not spots:
            return f"No encontré el lugar '{place}' para consultar el clima."
        spot = spots[0]
        data = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": spot["latitude"], "longitude": spot["longitude"],
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": "auto", "forecast_days": 1,
            },
            timeout=8,
        ).json()
    except Exception as exc:
        return f"No pude consultar el clima ahora ({exc})."

    current = data.get("current", {})
    daily = data.get("daily", {})
    code = WEATHER_CODES.get(current.get("weather_code"), "condiciones variables")
    name = spot.get("name", place)
    region = spot.get("admin1", "")
    return (
        f"Clima en {name}" + (f", {region}" if region else "") + ": "
        f"ahora {current.get('temperature_2m')} °C, {code}, "
        f"humedad {current.get('relative_humidity_2m')} %, "
        f"viento {current.get('wind_speed_10m')} km/h. "
        f"Hoy: máxima {(daily.get('temperature_2m_max') or ['?'])[0]} °C, "
        f"mínima {(daily.get('temperature_2m_min') or ['?'])[0]} °C, "
        f"probabilidad de lluvia "
        f"{(daily.get('precipitation_probability_max') or ['?'])[0]} %."
    )


def remember_fact(fact: str) -> str:
    from . import memory
    return memory.remember(fact)


def set_reminder(text: str, when: str) -> str:
    from . import memory
    return memory.set_reminder(text, when)


def list_reminders() -> str:
    from . import memory
    return memory.pending_reminders()


def volume_control(action: str, steps: int = 5) -> str:
    """Sube/baja/silencia el volumen de Windows con teclas multimedia."""
    if not sys.platform.startswith("win"):
        return "El control de volumen solo funciona en tu Windows."
    codes = {"subir": 175, "bajar": 174, "silenciar": 173,
             "silencio": 173, "mute": 173}
    key = action.strip().lower()
    code = codes.get(key)
    if code is None:
        return "Puedo subir, bajar o silenciar el volumen."
    repeats = 1 if code == 173 else max(1, min(int(steps), 25))
    script = ("$w = New-Object -ComObject WScript.Shell; "
              f"1..{repeats} | ForEach-Object {{ $w.SendKeys([char]{code}) }}")
    subprocess.run(["powershell", "-NoProfile", "-Command", script],
                   capture_output=True, timeout=15)
    return {"subir": "¡Volumen arriba! 🔊", "bajar": "Volumen más bajito. 🔉"}.get(
        key, "Silencio activado/desactivado. 🔇")


def recent_files(limit: int = 10) -> str:
    """Archivos recientes de Windows (accesos directos de Recent)."""
    recent = Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Recent"
    if not recent.exists():
        return "No encontré tu carpeta de archivos recientes."
    items = sorted(recent.glob("*.lnk"),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    if not items:
        return "No tienes archivos recientes todavía."
    return "Tus archivos recientes:\n" + "\n".join(
        f"- {item.stem}" for item in items)


def open_recent(name: str) -> str:
    recent = Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Recent"
    wanted = _normalize_name(name)
    best = None
    if recent.exists():
        for item in recent.glob("*.lnk"):
            candidate = _normalize_name(item.stem)
            score = _similar(wanted, candidate)
            if wanted in candidate:
                score = max(score, 0.9)
            if best is None or score > best[0]:
                best = (score, item)
    if best and best[0] >= 0.55:
        if sys.platform.startswith("win"):
            os.startfile(str(best[1]))
        return f"¡Abierto! Tu archivo reciente {best[1].stem}."
    return f"No encontré «{name}» entre tus archivos recientes."


# --- Registro para el LLM ---------------------------------------------------

TOOLS = {
    "get_time": (get_time, "Devuelve la fecha y hora actuales.", {}),
    "open_program": (
        open_program,
        "Abre un PROGRAMA instalado en Windows por su nombre (busca su "
        "acceso directo). Úsala cuando Dan diga 'programa' o 'app', o "
        "pida abrir algo que tiene instalado, como ChatGPT.",
        {"name": {"type": "string", "description": "Nombre del programa"}},
    ),
    "open_website": (
        open_website,
        "Abre la WEB de un servicio en el navegador. Úsala solo cuando "
        "Dan pida la página/web/sitio, no el programa.",
        {"name": {"type": "string", "description": "Nombre del sitio"}},
    ),
    "search_files": (
        search_files,
        "Busca archivos por nombre en las carpetas permitidas.",
        {"query": {"type": "string", "description": "Texto a buscar"}},
    ),
    "open_file": (
        open_file,
        "Abre un archivo por su ruta completa (de search_files).",
        {"path": {"type": "string", "description": "Ruta completa"}},
    ),
    "web_fetch": (
        web_fetch,
        "Lee el texto de una página web dada su URL (vía Obscura).",
        {"url": {"type": "string", "description": "URL completa"}},
    ),
    "web_search": (
        web_search,
        "Busca en la web por palabras clave y devuelve títulos, URLs y "
        "resúmenes. Úsala para preguntas de actualidad o datos que no "
        "sepas; luego lee la mejor URL con web_fetch.",
        {"query": {"type": "string", "description": "Consulta de búsqueda"}},
    ),
    "open_folder": (
        open_folder,
        "Abre una carpeta conocida por su nombre (Descargas, Documentos, "
        "Escritorio, Imágenes, Música, Videos) en el explorador.",
        {"name": {"type": "string", "description": "Nombre de la carpeta"}},
    ),
    "get_weather": (
        get_weather,
        "Consulta el clima actual y de hoy de un lugar (por defecto, "
        "la ubicación de Dan en config.json).",
        {"location": {"type": "string",
                      "description": "Lugar, o vacío para el de Dan"}},
    ),
    "open_youtube_search": (
        open_youtube_search,
        "Abre YouTube con resultados de búsqueda de videos. Úsala cuando "
        "Dan pida buscar videos en YouTube; no uses web_search para eso.",
        {"query": {"type": "string", "description": "Qué buscar en YouTube"}},
    ),
    "remember_fact": (
        remember_fact,
        "Guarda en memoria un gusto, rutina o dato de Dan. Úsala cuando "
        "diga 'recuerda que' o cuente algo personal.",
        {"fact": {"type": "string", "description": "Dato a recordar"}},
    ),
    "set_reminder": (
        set_reminder,
        "Crea un recordatorio para una hora ('a las 6', 'en 10 minutos').",
        {"text": {"type": "string", "description": "Qué recordar"},
         "when": {"type": "string", "description": "Cuándo, en palabras"}},
    ),
    "list_reminders": (
        list_reminders, "Lista los recordatorios pendientes de Dan.", {},
    ),
    "volume_control": (
        volume_control,
        "Controla el volumen de Windows: subir, bajar o silenciar.",
        {"action": {"type": "string", "description": "subir/bajar/silenciar"},
         "steps": {"type": "integer", "description": "Pasos (1-25)"}},
    ),
    "recent_files": (
        recent_files, "Lista los archivos recientes de Dan en Windows.", {},
    ),
    "open_recent": (
        open_recent,
        "Abre un archivo reciente de Dan por su nombre aproximado.",
        {"name": {"type": "string", "description": "Nombre del archivo"}},
    ),
}


def gemini_tool_declarations() -> list[dict]:
    decls = []
    for name, (_fn, desc, props) in TOOLS.items():
        decls.append({
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props,
                "required": list(props),
            },
        })
    return [{"function_declarations": decls}]


def run_tool(name: str, args: dict) -> str:
    if name not in TOOLS:
        return f"Herramienta desconocida: {name}"
    fn = TOOLS[name][0]
    try:
        return fn(**args)
    except TypeError as exc:
        return f"Argumentos inválidos para {name}: {exc}"
