"""Saves characters in a SQLite file (game.db by default)."""
import json
import sqlite3

from .character import Character


class Database:
    def __init__(self, path: str = "game.db"):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS characters (
                user_id  INTEGER PRIMARY KEY,
                name     TEXT NOT NULL,
                cls      TEXT NOT NULL,
                level    INTEGER NOT NULL,
                xp       INTEGER NOT NULL,
                ap       INTEGER NOT NULL,
                gold     INTEGER NOT NULL,
                unlocked TEXT NOT NULL
            )"""
        )
        self.conn.commit()

    def get(self, user_id: int) -> Character | None:
        row = self.conn.execute(
            "SELECT user_id, name, cls, level, xp, ap, gold, unlocked FROM characters WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        uid, name, cls, level, xp, ap, gold, unlocked = row
        return Character(uid, name, cls, level, xp, ap, gold, set(json.loads(unlocked)))

    def save(self, c: Character) -> None:
        self.conn.execute(
            """INSERT INTO characters (user_id, name, cls, level, xp, ap, gold, unlocked)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 name=excluded.name, cls=excluded.cls, level=excluded.level, xp=excluded.xp,
                 ap=excluded.ap, gold=excluded.gold, unlocked=excluded.unlocked""",
            (c.user_id, c.name, c.cls, c.level, c.xp, c.ap, c.gold, json.dumps(sorted(c.unlocked))),
        )
        self.conn.commit()

    def delete(self, user_id: int) -> None:
        self.conn.execute("DELETE FROM characters WHERE user_id = ?", (user_id,))
        self.conn.commit()
