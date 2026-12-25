"""Estado tamagotchi: ánimo, energía y amistad que evolucionan con el tiempo.

Se guarda en SQLite (un solo archivo). Sin dependencias externas.
"""
import sqlite3
import time
from dataclasses import dataclass


@dataclass
class PetState:
    mood: float = 70.0        # 0 triste .. 100 feliz
    energy: float = 80.0      # 0 dormido .. 100 despierto
    friendship: float = 10.0  # crece con cada interacción
    interactions: int = 0
    last_seen: float = 0.0

    @property
    def face(self) -> str:
        """Estado visual para el avatar según ánimo/energía."""
        if self.energy < 25:
            return "sleepy"
        if self.mood >= 75:
            return "happy"
        if self.mood < 35:
            return "sad"
        return "idle"


class StateStore:
    def __init__(self, db_path: str = "tamagochi.db"):
        self.db_path = db_path
        self._init_db()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS pet ("
                "id INTEGER PRIMARY KEY CHECK (id=1), mood REAL, energy REAL,"
                " friendship REAL, interactions INTEGER, last_seen REAL)"
            )
            c.execute(
                "INSERT OR IGNORE INTO pet VALUES (1, 70, 80, 10, 0, ?)",
                (time.time(),),
            )

    def load(self) -> PetState:
        with self._conn() as c:
            row = c.execute(
                "SELECT mood, energy, friendship, interactions, last_seen"
                " FROM pet WHERE id=1"
            ).fetchone()
        state = PetState(*row)
        self._apply_decay(state)
        return state

    def save(self, state: PetState) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE pet SET mood=?, energy=?, friendship=?,"
                " interactions=?, last_seen=? WHERE id=1",
                (state.mood, state.energy, state.friendship,
                 state.interactions, state.last_seen),
            )

    @staticmethod
    def _apply_decay(state: PetState) -> None:
        """Sin atención, el ánimo y la energía bajan poco a poco."""
        hours = max(0.0, (time.time() - state.last_seen) / 3600)
        state.mood = max(5.0, state.mood - hours * 2.0)
        state.energy = max(5.0, state.energy - hours * 3.0)

    def register_interaction(self, state: PetState) -> PetState:
        state.interactions += 1
        state.mood = min(100.0, state.mood + 4)
        state.energy = min(100.0, state.energy + 2)
        state.friendship = min(100.0, state.friendship + 0.5)
        state.last_seen = time.time()
        self.save(state)
        return state
