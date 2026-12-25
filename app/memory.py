"""Memoria de gustos/rutinas y recordatorios de Piko (SQLite)."""
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(os.getenv("TAMAGOCHI_DB", "tamagochi.db"))


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS memories ("
        "id INTEGER PRIMARY KEY, fact TEXT, created TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS reminders ("
        "id INTEGER PRIMARY KEY, text TEXT, due TEXT, done INTEGER DEFAULT 0)")
    return conn


def remember(fact: str) -> str:
    fact = fact.strip()
    if not fact:
        return "No me dijiste qué recordar."
    with _conn() as conn:
        conn.execute("INSERT INTO memories (fact, created) VALUES (?, ?)",
                     (fact, datetime.now().isoformat(timespec="seconds")))
    return f"¡Anotado en mi memoria! Recordaré: {fact}"


def recall() -> list[str]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT fact FROM memories ORDER BY id DESC LIMIT 20").fetchall()
    return [r[0] for r in rows]


def parse_when(when: str, now: datetime | None = None) -> datetime | None:
    text = when.lower().strip()
    now = now or datetime.now()
    if "media hora" in text:
        return now + timedelta(minutes=30)
    if re.search(r"\buna hora\b", text):
        return now + timedelta(hours=1)
    m = re.search(r"(?:en|dentro de)\s+(\d+)\s*(minuto|min|hora)", text)
    if m:
        amount = int(m.group(1))
        delta = timedelta(hours=amount) if "hora" in m.group(2) \
            else timedelta(minutes=amount)
        return now + delta
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|de la mañana|"
                  r"de la tarde|de la noche)?", text)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        suffix = m.group(3) or ""
        if suffix in ("pm", "de la tarde", "de la noche") and hour < 12:
            hour += 12
        due = now.replace(hour=hour % 24, minute=minute, second=0,
                          microsecond=0)
        if re.search(r"(?<!de la )\bmañana\b", text):
            return due + timedelta(days=1)
        if due <= now:
            # «a las 6» por la tarde son las 18:00 de hoy, no las 06:00
            # de mañana, si esa hora aún no ha pasado.
            afternoon = due + timedelta(hours=12)
            if not suffix and hour < 12 and afternoon > now:
                return afternoon
            due += timedelta(days=1)
        return due
    return None


def set_reminder(text: str, when: str) -> str:
    due = parse_when(when)
    if due is None:
        return f"No entendí cuándo recordarte «{text}». Dime una hora, como «a las 6» o «en 10 minutos»."
    with _conn() as conn:
        conn.execute("INSERT INTO reminders (text, due) VALUES (?, ?)",
                     (text.strip(), due.isoformat(timespec="seconds")))
    return (f"¡Listo! Te recordaré «{text.strip()}» a las "
            f"{due.strftime('%H:%M')} del {due.strftime('%d/%m')}.")


def due_reminders() -> list[dict]:
    now = datetime.now().isoformat(timespec="seconds")
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, text, due FROM reminders WHERE done = 0 AND due <= ?",
            (now,)).fetchall()
        for row in rows:
            conn.execute("UPDATE reminders SET done = 1 WHERE id = ?", (row[0],))
    return [{"id": r[0], "text": r[1], "due": r[2]} for r in rows]


def pending_reminders() -> str:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT text, due FROM reminders WHERE done = 0 ORDER BY due"
        ).fetchall()
    if not rows:
        return "No tienes recordatorios pendientes conmigo."
    lines = [f"- {text} ({due[11:16]} del {due[8:10]}/{due[5:7]})"
             for text, due in rows]
    return "Tus recordatorios pendientes:\n" + "\n".join(lines)
