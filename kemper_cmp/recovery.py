"""Durable, local before/after journal for temporary control changes."""

import json
import sqlite3
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class Journal:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path.home() / ".kemper-cmp" / "rigs.sqlite3"

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS recovery (
                id TEXT PRIMARY KEY, created TEXT NOT NULL, status TEXT NOT NULL,
                body TEXT NOT NULL, active INTEGER UNIQUE CHECK(active = 1))""")
            yield db

    def begin(self, record):
        """Commit before sending the first command. Only one outstanding edit."""
        uid = uuid.uuid4().hex
        if not record.get("changes") or not record.get("rig"):
            raise ValueError("Missing recovery data")
        with self.connect() as db:
            try:
                db.execute("INSERT INTO recovery VALUES (?,?,?,?,1)",
                           (uid, timestamp(), "prepared", json.dumps(record, allow_nan=False)))
            except sqlite3.IntegrityError as exc:
                raise RuntimeError("Restore or reconcile the active edit first") from exc
        return uid

    def active(self):
        with self.connect() as db:
            row = db.execute("SELECT * FROM recovery WHERE active=1").fetchone()
            if row:
                return {"id": row["id"], "created": row["created"],
                        "status": row["status"], "record": json.loads(row["body"])}
        return None

    def mark(self, uid, status):
        if status not in ("applied", "uncertain", "restored", "rolled_back"):
            raise ValueError("Unknown recovery status")
        active = None if status in ("restored", "rolled_back") else 1
        with self.connect() as db:
            result = db.execute("UPDATE recovery SET status=?,active=? WHERE id=? AND active=1",
                                (status, active, uid))
            if result.rowcount != 1:
                raise RuntimeError("Recovery record changed")


def reverse_changes(record, current):
    """Recover only fields still at their target. Stop on unexpected external edits."""
    pending = {}
    for key, change in reversed(list(record["changes"].items())):
        if current[key] == change["before"]:
            continue
        if current[key] != change["after"]:
            raise RuntimeError(f"Unexpected current value for {key}. Inspect the rig manually.")
        pending[key] = {"before": change["after"], "after": change["before"]}
    return pending
