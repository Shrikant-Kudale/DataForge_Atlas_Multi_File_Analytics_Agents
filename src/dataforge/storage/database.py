"""Audit log of runs (metadata only, never user data). SQLite in WAL mode locally; disabled on Vercel.

The browser's IndexedDB is the source of truth for a user's results (R11); this log is for operators."""
from __future__ import annotations

import sqlite3
from dataclasses import asdict
from pathlib import Path

from .models import RunRecord

_MIGRATIONS = Path(__file__).parent / "migrations"


class AuditStore:
    enabled = True

    def __init__(self, path: str) -> None:
        self.path = path
        self._ready = False  # the file is created on first use, so importing the app has no side effects

    def _ensure(self) -> None:
        if self._ready:
            return
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=5) as c:
            c.execute("PRAGMA journal_mode=WAL")
            version = c.execute("PRAGMA user_version").fetchone()[0]
            for f in sorted(_MIGRATIONS.glob("*.sql")):
                n = int(f.name.split("_")[0])
                if n > version:
                    c.executescript(f.read_text(encoding="utf-8"))
                    c.execute(f"PRAGMA user_version = {n}")
        self._ready = True

    def _conn(self) -> sqlite3.Connection:
        self._ensure()
        return sqlite3.connect(self.path, timeout=5)

    def record_run(self, rec: RunRecord) -> None:
        cols = ", ".join(asdict(rec))
        marks = ", ".join(":" + k for k in asdict(rec))
        with self._conn() as c:  # one atomic transaction
            c.execute(f"INSERT OR REPLACE INTO runs ({cols}) VALUES ({marks})", asdict(rec))

    def list_runs(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            c.row_factory = sqlite3.Row
            return [dict(r) for r in c.execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,))]

    def delete_all(self) -> int:
        with self._conn() as c:
            return c.execute("DELETE FROM runs").rowcount

    def ping(self) -> bool:
        try:
            with self._conn() as c:
                c.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError):
            return False


class NullAuditStore:
    enabled = False

    def record_run(self, rec: RunRecord) -> None:
        return None

    def list_runs(self, limit: int = 50) -> list[dict]:
        return []

    def delete_all(self) -> int:
        return 0

    def ping(self) -> bool:
        return True
