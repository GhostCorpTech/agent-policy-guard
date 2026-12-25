"""Access keys, daily limits, the money ceiling and consented reports. One SQLite file.

Only the SHA-256 of a key is stored. A key is 32 random bytes, so a slow password hash would
add nothing.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

PREFIX = "apg_"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS keys (
    id INTEGER PRIMARY KEY, hash TEXT NOT NULL UNIQUE, label TEXT NOT NULL,
    expires_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, daily_runs INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    day TEXT NOT NULL, key_id INTEGER NOT NULL, runs INTEGER NOT NULL,
    PRIMARY KEY (day, key_id)
);
CREATE TABLE IF NOT EXISTS spend (day TEXT PRIMARY KEY, amount REAL NOT NULL);
CREATE TABLE IF NOT EXISTS failures (ip TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY, key_id INTEGER NOT NULL, at TEXT NOT NULL, body TEXT NOT NULL
);
"""


class AccessError(Exception):
    def __init__(self, code: str, status: int) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class Key:
    id: int
    label: str
    expires_at: str
    revoked: bool
    daily_runs: int


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Access:
    MAX_FAILURES = 10
    FAILURE_WINDOW = timedelta(minutes=15)
    REPORTS_PER_KEY = 20

    def __init__(
        self,
        path: str | Path,
        *,
        server_daily_runs: int,
        daily_budget: float,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.server_daily_runs = server_daily_runs
        self.daily_budget = daily_budget
        self._now = now
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA busy_timeout = 5000")
        self._db.executescript(_SCHEMA)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """IMMEDIATE: the admin CLI is a second process writing to the same file."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _day(self) -> str:
        return self._now().strftime("%Y-%m-%d")

    # --- keys ----------------------------------------------------------------------------

    def create_key(self, label: str, *, days: int, daily_runs: int) -> str:
        key = PREFIX + secrets.token_urlsafe(32)
        expires = (self._now() + timedelta(days=days)).isoformat(timespec="seconds")
        with self._transaction() as db:
            db.execute(
                "INSERT INTO keys (hash, label, expires_at, daily_runs) VALUES (?, ?, ?, ?)",
                (_hash(key), label, expires, daily_runs),
            )
        return key

    def list_keys(self) -> list[tuple[Key, int]]:
        """All keys with today's number of runs."""
        with self._transaction() as db:
            rows = db.execute(
                "SELECT k.*, COALESCE(u.runs, 0) AS used FROM keys k "
                "LEFT JOIN usage u ON u.key_id = k.id AND u.day = ? ORDER BY k.id",
                (self._day(),),
            ).fetchall()
        return [(self._key(r), r["used"]) for r in rows]

    def revoke_key(self, key_id: int) -> bool:
        with self._transaction() as db:
            return db.execute("UPDATE keys SET revoked = 1 WHERE id = ?", (key_id,)).rowcount == 1

    def extend_key(self, key_id: int, days: int) -> str | None:
        with self._transaction() as db:
            row = db.execute("SELECT expires_at FROM keys WHERE id = ?", (key_id,)).fetchone()
            if row is None:
                return None
            start = max(datetime.fromisoformat(row["expires_at"]), self._now())
            expires = (start + timedelta(days=days)).isoformat(timespec="seconds")
            db.execute("UPDATE keys SET expires_at = ? WHERE id = ?", (expires, key_id))
            return expires

    def authenticate(self, key: str | None, ip: str) -> Key:
        now = self._now()
        since = (now - self.FAILURE_WINDOW).isoformat()
        with self._transaction() as db:
            db.execute("DELETE FROM failures WHERE at < ?", (since,))
            count = db.execute("SELECT COUNT(*) FROM failures WHERE ip = ?", (ip,)).fetchone()[0]
            if count >= self.MAX_FAILURES:
                raise AccessError("too_many_attempts", 429)
            row = db.execute("SELECT * FROM keys WHERE hash = ?", (_hash(key or ""),)).fetchone()
            if row is None:
                db.execute("INSERT INTO failures VALUES (?, ?)", (ip, now.isoformat()))
        if row is None:
            raise AccessError("invalid_key", 401)
        found = self._key(row)
        if found.revoked:
            raise AccessError("revoked_key", 403)
        if datetime.fromisoformat(found.expires_at) <= now:
            raise AccessError("expired_key", 403)
        return found

    @staticmethod
    def _key(row: sqlite3.Row) -> Key:
        return Key(
            row["id"], row["label"], row["expires_at"], bool(row["revoked"]), row["daily_runs"]
        )

    # --- limits --------------------------------------------------------------------------

    def reserve_run(self, key: Key) -> str:
        """Take one run from both limits, or raise. Returns the day to refund to."""
        day = self._day()
        with self._transaction() as db:
            spent = db.execute("SELECT amount FROM spend WHERE day = ?", (day,)).fetchone()
            if spent and spent["amount"] >= self.daily_budget:
                raise AccessError("daily_budget", 429)
            total = db.execute(
                "SELECT COALESCE(SUM(runs), 0) FROM usage WHERE day = ?", (day,)
            ).fetchone()[0]
            if total >= self.server_daily_runs:
                raise AccessError("server_limit", 429)
            if self._used(db, day, key.id) >= key.daily_runs:
                raise AccessError("key_limit", 429)
            db.execute(
                "INSERT INTO usage VALUES (?, ?, 1) "
                "ON CONFLICT (day, key_id) DO UPDATE SET runs = runs + 1",
                (day, key.id),
            )
        return day

    def refund_run(self, key: Key, day: str) -> None:
        with self._transaction() as db:
            db.execute(
                "UPDATE usage SET runs = runs - 1 WHERE day = ? AND key_id = ? AND runs > 0",
                (day, key.id),
            )

    def add_spend(self, amount: float) -> None:
        with self._transaction() as db:
            db.execute(
                "INSERT INTO spend VALUES (?, ?) "
                "ON CONFLICT (day) DO UPDATE SET amount = amount + excluded.amount",
                (self._day(), amount),
            )

    def remaining(self, key: Key) -> int:
        with self._transaction() as db:
            return max(0, key.daily_runs - self._used(db, self._day(), key.id))

    @staticmethod
    def _used(db: sqlite3.Connection, day: str, key_id: int) -> int:
        row = db.execute(
            "SELECT runs FROM usage WHERE day = ? AND key_id = ?", (day, key_id)
        ).fetchone()
        return int(row["runs"]) if row else 0

    # --- reports -------------------------------------------------------------------------

    def add_report(self, key: Key, body: dict[str, Any]) -> None:
        with self._transaction() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM reports WHERE key_id = ?", (key.id,)
            ).fetchone()[0]
            if count >= self.REPORTS_PER_KEY:
                raise AccessError("report_limit", 429)
            db.execute(
                "INSERT INTO reports (key_id, at, body) VALUES (?, ?, ?)",
                (
                    key.id,
                    self._now().isoformat(timespec="seconds"),
                    json.dumps(body, ensure_ascii=False),
                ),
            )

    def reports(self) -> list[dict[str, Any]]:
        with self._transaction() as db:
            rows = db.execute("SELECT * FROM reports ORDER BY id").fetchall()
        return [
            {"id": r["id"], "key_id": r["key_id"], "at": r["at"], **json.loads(r["body"])}
            for r in rows
        ]

    def delete_report(self, report_id: int) -> bool:
        with self._transaction() as db:
            return db.execute("DELETE FROM reports WHERE id = ?", (report_id,)).rowcount == 1

    def close(self) -> None:
        self._db.close()
