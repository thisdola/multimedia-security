"""Small event log shared by the client and the dashboard (two processes, so SQLite)."""
import os
import sqlite3
import time
from contextlib import closing

KEEP = 500


def _open(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, time REAL, kind TEXT, message TEXT)")
    return db


def record(path, kind, message):
    """Add an event. A repeat of the latest one is skipped, so retry loops do not fill the log."""
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with closing(_open(path)) as db, db:
            last = db.execute("SELECT kind, message FROM events ORDER BY id DESC LIMIT 1").fetchone()
            if last != (kind, message):
                row = db.execute("INSERT INTO events (time, kind, message) VALUES (?, ?, ?)",
                                 (time.time(), kind, message)).lastrowid
                db.execute("DELETE FROM events WHERE id <= ?", (row - KEEP,))
    except (OSError, sqlite3.Error) as err:  # a broken log must not stop the pictures
        print(f"Could not write the event log: {err}")


def recent(path, limit=50):
    """Newest first."""
    if not os.path.exists(path):
        return []
    with closing(_open(path)) as db:
        rows = db.execute("SELECT time, kind, message FROM events ORDER BY id DESC LIMIT ?", (limit,))
        return [{"time": t, "kind": k, "message": m} for t, k, m in rows]
