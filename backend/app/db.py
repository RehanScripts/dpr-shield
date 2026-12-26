"""SQLite storage. Jobs, results, questions and decisions survive a restart."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents(
  id TEXT PRIMARY KEY, filename TEXT NOT NULL, ext TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL,
  status TEXT NOT NULL, stage TEXT, error TEXT, uploaded_by TEXT NOT NULL, created_at TEXT NOT NULL, seconds REAL,
  pages TEXT, result TEXT, commentary TEXT);
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  asked_by TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  decision TEXT NOT NULL, note TEXT NOT NULL, suggested TEXT, decided_by TEXT NOT NULL, created_at TEXT NOT NULL);
"""
_lock = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(settings.storage_dir / "dpr_shield.db", timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with _lock, con:
            yield con
    finally:
        con.close()


def init() -> None:
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)


def one(sql: str, *args) -> dict | None:
    with connect() as c:
        r = c.execute(sql, args).fetchone()
        return dict(r) if r else None


def all_(sql: str, *args) -> list[dict]:
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def run(sql: str, *args) -> int:
    with connect() as c:
        return c.execute(sql, args).lastrowid


def set_doc(id_: str, **fields) -> None:
    values = [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in fields.values()]
    run(f"UPDATE documents SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", *values, id_)
