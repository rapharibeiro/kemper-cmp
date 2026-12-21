"""Versioned local inventory of explicitly captured rigs, without slot changes."""

import json
import uuid

from .recovery import timestamp


class RigCatalog:
    def __init__(self, journal):
        self.journal = journal

    def _connect(self):
        return self.journal.connect()

    @staticmethod
    def _ensure(db):
        db.execute("""CREATE TABLE IF NOT EXISTS captures (
            id TEXT PRIMARY KEY, created TEXT NOT NULL, name TEXT NOT NULL,
            label TEXT NOT NULL, body TEXT NOT NULL)""")

    def capture(self, snapshot, label=""):
        if snapshot.get("source") != "midi" or not snapshot.get("complete") or snapshot.get("errors"):
            raise ValueError("A complete MIDI snapshot is required")
        if not isinstance(label, str) or len(label) > 120:
            raise ValueError("Use a short label")
        rig = snapshot["rig"]
        uid = uuid.uuid4().hex
        with self._connect() as db:
            self._ensure(db)
            db.execute("INSERT INTO captures VALUES (?,?,?,?,?)",
                       (uid, timestamp(), rig["name"], label, json.dumps(snapshot, allow_nan=False)))
        return {"capture_id": uid, "name": rig["name"], "label": label}

    def get(self, capture_id):
        with self._connect() as db:
            self._ensure(db)
            row = db.execute("SELECT * FROM captures WHERE id=?", (capture_id,)).fetchone()
            if not row:
                raise ValueError("Unknown local capture")
            return {"capture_id": row["id"], "created": row["created"], "label": row["label"],
                    "source": "local_catalog", "snapshot": json.loads(row["body"])}

    def search(self, query="", limit=20, offset=0):
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Use a limit of 1–100 and a nonnegative offset")
        terms = query.casefold().split()
        hits = []
        count = 0
        with self._connect() as db:
            self._ensure(db)
            for row in db.execute("SELECT * FROM captures ORDER BY created DESC, id"):
                rig = json.loads(row["body"])["rig"]
                effects = {s: e["type"]["display"] for s, e in rig["effects"].items()
                           if e["state"] == "on"}
                model = rig["amp"]["amp_model"]["display"]
                text = " ".join([row["name"], row["label"], model, *effects.values()]).casefold()
                if all(term in text for term in terms):
                    if offset <= count < offset + limit:
                        hits.append({"capture_id": row["id"], "created": row["created"],
                                     "name": row["name"], "label": row["label"],
                                     "model": model, "active": effects})
                    count += 1
        return {"source": "local_catalog", "total": count, "captures": hits}
