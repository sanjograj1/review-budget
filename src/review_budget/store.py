"""SQLite storage. Every state change and its ledger entry are written in the same transaction."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS actions (
  id TEXT PRIMARY KEY, idempotency_key TEXT, agent TEXT NOT NULL, tool TEXT NOT NULL, facts TEXT NOT NULL,
  fingerprint TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','executed')),
  route TEXT NOT NULL CHECK (route IN ('review','auto')), reason TEXT NOT NULL, signals TEXT NOT NULL,
  multiplier REAL NOT NULL, harm REAL NOT NULL, expected_loss REAL NOT NULL, minutes REAL NOT NULL,
  value_per_minute REAL NOT NULL, probe_flaw TEXT, audit INTEGER NOT NULL DEFAULT 0,
  day TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE (agent, idempotency_key));
CREATE INDEX IF NOT EXISTS actions_queue ON actions (status, value_per_minute);
CREATE INDEX IF NOT EXISTS actions_day ON actions (day);
CREATE TABLE IF NOT EXISTS verdicts (
  action_id TEXT PRIMARY KEY REFERENCES actions (id), kind TEXT NOT NULL CHECK (kind IN ('review','audit')),
  reviewer TEXT NOT NULL, bad INTEGER NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ledger (
  seq INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL, data TEXT NOT NULL,
  previous TEXT NOT NULL, hash TEXT NOT NULL);
"""
GENESIS = "0" * 64


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


class Store:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.executescript(SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def query(self, sql: str, *args: Any) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def one(self, sql: str, *args: Any) -> sqlite3.Row | None:
        rows = self.query(sql, *args)
        return rows[0] if rows else None

    def close(self) -> None:
        with self._lock:
            self._db.close()


def record(db: sqlite3.Connection, at: str, actor: str, event: str, data: dict[str, Any]) -> None:
    last = db.execute("SELECT seq, hash FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
    seq, previous = (last["seq"] + 1, last["hash"]) if last else (1, GENESIS)
    body = canonical(data)
    db.execute("INSERT INTO ledger VALUES (?,?,?,?,?,?,?)",
               (seq, at, actor, event, body, previous, digest(str(seq), at, actor, event, body, previous)))


def first_broken_entry(store: Store) -> int | None:
    """Sequence number of the first ledger entry that was changed, removed or reordered."""
    previous = GENESIS
    for expected, row in enumerate(store.query("SELECT * FROM ledger ORDER BY seq"), start=1):
        actual = digest(str(row["seq"]), row["at"], row["actor"], row["event"], row["data"], previous)
        if row["seq"] != expected or row["previous"] != previous or row["hash"] != actual:
            return expected
        previous = row["hash"]
    return None
