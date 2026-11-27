import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pygame

from load_image import ROOT
from start_screen_and_cursor import draw_text
from timer import format_time, parse_time


class Scores:
    def __init__(self, path=None, legacy=ROOT / "bd" / "BD_for_axmans.db"):
        if path is None:
            data_dir = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
            base = Path(data_dir) if data_dir else Path.home() / ".local" / "share"
            path = base / "Last Campfire" / "scores.db"
        self.path = path
        self.legacy = legacy

    def legacy_rows(self):
        try:
            uri = self.legacy.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                rows = db.execute("SELECT name, time FROM players_score").fetchall()
        except sqlite3.Error:
            return []
        results = []
        for name, value in rows:
            elapsed = parse_time(value)
            if elapsed is not None:
                results.append(((name or "Лесоруб").strip()[:24] or "Лесоруб", round(elapsed * 1000)))
        return results

    def record(self, nickname, elapsed):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS results (name TEXT NOT NULL, elapsed_ms INTEGER NOT NULL)")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.executemany("INSERT INTO results VALUES (?, ?)", self.legacy_rows())
                db.execute("PRAGMA user_version = 1")
            db.execute("INSERT INTO results VALUES (?, ?)", (nickname, round(elapsed * 1000)))
            return db.execute(
                "SELECT name, elapsed_ms FROM results ORDER BY elapsed_ms DESC, rowid ASC LIMIT 8"
            ).fetchall()


class Final:
    def __init__(self):
        self.title = pygame.font.Font(None, 94)
        self.body = pygame.font.Font(None, 42)
        self.small = pygame.font.Font(None, 34)

    def draw(self, screen, elapsed, scores, save_failed):
        screen.fill((26, 20, 18))
        draw_text(screen, self.title, "Костёр погас", (960, 112), center=True)
        draw_text(screen, self.body, f"Ты продержался {format_time(elapsed)}", (960, 221), center=True)
        draw_text(screen, self.body, "Таблица рекордов", (960, 335), center=True, color=(255, 183, 108))
        if save_failed:
            draw_text(screen, self.small, "Не удалось сохранить результат.", (960, 405), center=True)
        for rank, (nickname, milliseconds) in enumerate(scores, 1):
            y = 406 + (rank - 1) * 48
            draw_text(screen, self.small, f"{rank}.  {nickname}", (656, y))
            draw_text(screen, self.small, format_time(milliseconds / 1000), (1110, y))
        draw_text(screen, self.body, "Enter / R: сыграть снова    Esc: в меню", (960, 906), center=True)
