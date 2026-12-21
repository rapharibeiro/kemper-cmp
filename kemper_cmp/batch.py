"""Local approval, durable recovery and verification for existing controls."""

import json
from contextlib import contextmanager

from .controlled import Pending, confirm, execute, guard, prepare, validate
from .reader import _session
from .recovery import reverse_changes
from .verification import compare, require_match


class Batch:
    def __init__(self, args, journal):
        self.ports = (args.input, args.output)
        self.timeout = args.timeout
        self.journal = journal
        self.pending = Pending()

    @contextmanager
    def exclusive(self):
        # A process crash releases the OS lock but preserves the SQLite record.
        import fcntl
        path = self.journal.path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def stage(self, result, accept_approximate):
        self.pending.clear()
        if self.journal.active():
            raise RuntimeError("Restore the active batch first")
        return self.pending.stage(prepare(result, self.ports, accept_approximate))

    def _active(self, uid):
        saved = self.journal.active()
        if not saved or saved["id"] != uid:
            raise ValueError("Unknown active recovery ID")
        record = saved["record"]
        validate(record)
        if record["ports"] != list(self.ports):
            raise RuntimeError("MIDI port names differ from the backup")
        return record

    def verify(self, uid):
        with self.exclusive():
            record = self._active(uid)
            with _session(*self.ports, self.timeout) as query:
                return compare(query, record, "after")

    def _recover(self, uid, record, query, send, status):
        try:
            state = compare(query, record, "before")
            guard(query, record)
            changes = reverse_changes(record, state["observed"])
            if set(changes) - set(record["attempted"]):
                raise RuntimeError("An unsent control changed externally")
            execute(query, send, record, changes)
            report = require_match(query, record, "before")
        except Exception as exc:
            self.journal.mark(uid, "uncertain")
            raise RuntimeError(f"Unverified recovery {uid}. Inspect the rig: {exc}") from exc
        self.journal.mark(uid, status)
        return {"status": status, "backup_id": uid, "verification": report, "stored": False}

    def apply(self, token):
        with self.exclusive():
            record = self.pending.consume(token)
            if self.journal.active():
                raise RuntimeError("Restore the active batch first")
            if not confirm(record):
                return {"status": "cancelled"}
            with _session(*self.ports, self.timeout, audition=True) as (query, send):
                require_match(query, record, "before")
                record["attempted"] = []
                uid = self.journal.begin(record)

                def logged_send(key, raw):
                    # Persist intent before sending, including when a reply is lost.
                    record["attempted"].append(key)
                    with self.journal.connect() as db:
                        updated = db.execute(
                            "UPDATE recovery SET body=? WHERE id=? AND active=1",
                            (json.dumps(record, allow_nan=False), uid))
                        if updated.rowcount != 1:
                            raise RuntimeError("Lost recovery record")
                    send(key, raw)

                try:
                    execute(query, logged_send, record, record["changes"])
                    report = require_match(query, record, "after")
                except Exception as exc:
                    result = self._recover(uid, record, query, send, "rolled_back")
                    return {**result, "failure": str(exc)}
                self.journal.mark(uid, "applied")
                return {"status": "applied", "backup_id": uid, "verification": report,
                        "stored": False}

    def restore(self, uid):
        with self.exclusive():
            record = self._active(uid)
            if not confirm(record, restore=True):
                return {"status": "cancelled"}
            with _session(*self.ports, self.timeout, audition=True) as (query, send):
                return self._recover(uid, record, query, send, "restored")
