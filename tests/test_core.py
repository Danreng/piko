"""Pruebas del núcleo sin red ni clave:  python -m pytest tests/ -q
(o sin pytest:  python tests/test_core.py)"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.brain import MockBrain, current_search_queries, needs_current_info
from app.state import StateStore
from app.voice import clean_for_speech
from app import tools


def test_state_evolves():
    with tempfile.TemporaryDirectory() as tmp:
        store = StateStore(str(Path(tmp) / "t.db"))
        s = store.load()
        assert 0 <= s.mood <= 100 and s.face in {"idle", "happy", "sad", "sleepy"}
        s2 = store.register_interaction(s)
        assert s2.interactions == 1 and s2.friendship > 10


def test_tools_whitelist():
    cfg = {"programs": {}, "search_roots": [], "obscura_path": ""}
    assert "lista blanca" in tools.open_program("no-existe", cfg)
    assert "carpetas permitidas" in tools.search_files("x", cfg)


def test_search_files(tmp_path=None):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "informe-final.txt").write_text("hola")
        cfg = {"programs": {}, "search_roots": [tmp], "obscura_path": ""}
        out = tools.search_files("informe", cfg)
        assert "informe-final.txt" in out
        assert "fuera de mis carpetas" in tools.open_file("/etc/passwd", cfg)


def test_mock_brain():
    with tempfile.TemporaryDirectory() as tmp:
        store = StateStore(str(Path(tmp) / "t.db"))
        brain = MockBrain()
        assert "Son las" in brain.reply("qué hora es", store.load())
        assert "modo prueba" in brain.reply("hola piko", store.load())


def test_folder_and_search_parse():
    cfg = {"programs": {}, "search_roots": [], "folders": {"proyectos": "/tmp"}}
    assert str(tools.resolve_folder("carpeta Proyectos", cfg)) == "/tmp"
    assert tools.resolve_folder("no-existe", cfg) is None
    html = ('<a class="result__a" href="//duckduckgo.com/l/?uddg='
            'https%3A%2F%2Fexample.com%2F">Ejemplo</a>'
            '<a class="result__snippet">Un resumen</a>')
    results = tools.parse_ddg(html)
    assert results and results[0]["url"] == "https://example.com/"
    assert results[0]["title"] == "Ejemplo"


def test_current_info_and_voice_cleaning():
    assert needs_current_info("¿cuál fue el último campeón de la F1?")
    assert needs_current_info("¿quién ganó este año 2026?")
    assert not needs_current_info("cuéntame un chiste")
    assert not needs_current_info("¿qué piensas sobre el avance de la IA?")
    queries = current_search_queries(
        "¿Puedes decirme quién es el último campeón de la Fórmula 1?")
    assert any("Formula 1 world champion" in q for q in queries)
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "ChatGPT.lnk").write_text("x")
        found = tools.find_installed_app("chat gpt", roots=[Path(tmp)])
        assert found is not None and found.name == "ChatGPT.lnk"
        fuzzy = tools.find_installed_app("chat gpitty", roots=[Path(tmp)])
        assert fuzzy is not None and fuzzy.name == "ChatGPT.lnk"
        exe_dir = Path(tmp, "ChatGPT")
        exe_dir.mkdir()
        Path(exe_dir, "ChatGPT.exe").write_text("x")
        Path(exe_dir, "unins000.exe").write_text("x")
        exe = tools.find_program_exe("chat gpitty", roots=[Path(tmp)])
        assert exe is not None and exe.name == "ChatGPT.exe"
    rss = ("<rss><channel><item><title>Antonelli campeón</title>"
           "<link>https://example.com/a</link>"
           "<pubDate>Sun, 01 Nov 2026</pubDate>"
           "<source>Ejemplo</source></item></channel></rss>")
    news = tools.parse_google_news(rss)
    assert news and news[0]["title"] == "Antonelli campeón"
    from app import memory
    from datetime import datetime
    assert memory.parse_when("en 10 minutos") is not None
    assert memory.parse_when("a las 6 de la tarde").hour == 18
    afternoon = datetime(2026, 12, 12, 16, 41)
    assert memory.parse_when("a las 6", afternoon) == \
        datetime(2026, 12, 12, 18, 0)
    assert memory.parse_when("mañana a las 6", afternoon) == \
        datetime(2026, 12, 13, 6, 0)
    assert memory.parse_when("a las 6 de la mañana", afternoon) == \
        datetime(2026, 12, 13, 6, 0)
    assert memory.parse_when("dentro de 10 minutos", afternoon) == \
        datetime(2026, 12, 12, 16, 51)
    assert clean_for_speech("¡Hola! 🐣 **Dan** https://example.com") == "¡Hola! Dan"
    # Modo Continua: no debe reescuchar mientras espera o habla Piko.
    html = (Path(__file__).resolve().parent.parent
            / "static" / "index.html").read_text(encoding="utf-8")
    assert "waitingReply = true" in html
    assert "waitingReply || isSpeaking" in html
    assert "maybeResumeListening" in html


if __name__ == "__main__":
    test_state_evolves()
    test_tools_whitelist()
    test_search_files()
    test_mock_brain()
    test_folder_and_search_parse()
    test_current_info_and_voice_cleaning()
    print("OK: 6 pruebas del núcleo pasaron")
