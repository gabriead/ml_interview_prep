from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_connection() -> sqlite3.Connection:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS Topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS Interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER,
                mode TEXT NOT NULL CHECK(mode IN ('practice', 'interview')),
                user_message TEXT NOT NULL,
                assistant_message TEXT NOT NULL,
                correctness REAL NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(topic_id) REFERENCES Topics(id)
            );

            CREATE TABLE IF NOT EXISTS Mastery (
                topic_id INTEGER PRIMARY KEY,
                p_know REAL NOT NULL DEFAULT 0.20,
                p_slip REAL NOT NULL DEFAULT 0.10,
                p_guess REAL NOT NULL DEFAULT 0.20,
                p_transit REAL NOT NULL DEFAULT 0.15,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(topic_id) REFERENCES Topics(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS AppState (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_interactions_topic_created
            ON Interactions(topic_id, created_at DESC);
            """
        )

        # Backfill created_at/updated_at if rows were inserted manually before constraints.
        conn.execute(
            "UPDATE Topics SET created_at = COALESCE(created_at, ?) WHERE created_at IS NULL OR created_at = ''",
            (utc_now_iso(),),
        )
        conn.execute(
            "UPDATE Mastery SET updated_at = COALESCE(updated_at, ?) WHERE updated_at IS NULL OR updated_at = ''",
            (utc_now_iso(),),
        )
        conn.execute(
            """
            INSERT INTO AppState(key, value, updated_at)
            VALUES ('active_mode', 'practice', ?)
            ON CONFLICT(key) DO NOTHING
            """,
            (utc_now_iso(),),
        )
