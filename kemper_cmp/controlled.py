"""Build constrained edits from server-generated previews. Never accept client MIDI."""

import copy
import secrets
import subprocess
import time

from .audition import _DIALOG
from .reader import _numeric, _verify_name
from .sysex import AMP_PARAMETERS, CABINET_PARAMETERS, EFFECT_CONTROLS, EFFECT_PAGES


def valid_key(key, types):
    if key in AMP_PARAMETERS or key in CABINET_PARAMETERS:
        return key not in ("amp_model", "kone_imprint")
    slot, *parts = key.split(".")
    if slot not in types or slot not in EFFECT_PAGES:
        return False
    kind = types[slot]
    return parts == ["enabled"] or (
        len(parts) == 2 and parts[0] == str(kind) and parts[1] in EFFECT_CONTROLS.get(kind, {})
    )


def validate(record):
    if not record["changes"] or not record["rig"]:
        raise ValueError("No changed controls")
    for slot, kind in record["types"].items():
        if slot not in EFFECT_PAGES or type(kind) is not int or not 0 < kind <= 16383:
            raise ValueError("Invalid effect identity")
    for key, pair in record["changes"].items():
        if not valid_key(key, record["types"]):
            raise ValueError(f"Blocked control: {key}")
        limit = 1 if key in ("enabled", "eq_position") or key.endswith((".enabled", ".to_tempo")) else 16383
        if any(type(pair[k]) is not int or not 0 <= pair[k] <= limit for k in ("before", "after")):
            raise ValueError("Invalid control value")


def prepare(result, ports, accept_approximate=False):
    if result["source"] != "midi" or not result["complete"] or result["errors"]:
        raise ValueError("Requires a complete hardware preview")
    if result["approximate"] and not accept_approximate:
        raise ValueError("Review approximate fields and explicitly accept them first")
    types, changes, switches, guards = {}, {}, {}, {}
    for slot, plan in result["slots"].items():
        old, new = plan["before"], plan["after"]
        if old["id"] != new["id"] or old["state"] not in ("on", "off"):
            raise ValueError("Type changes require a separate workflow")
        types[slot] = old["id"]
        key = f"{slot}.enabled"
        if old["state"] != new["state"]:
            switches[key] = {"before": int(old["state"] == "on"), "after": int(new["state"] == "on")}
        else:
            guards[key] = int(old["state"] == "on")
    for path, item in result["parameters"].items():
        if not item["changed"]:
            continue
        section, *parts = path.split(".")
        if section == "effects":
            slot, field = parts
            key = f"{slot}.{types[slot]}.{field}"
        else:
            key, = parts
        changes[key] = {k: item[k]["raw"] for k in ("before", "after")}
        changes[key]["labels"] = [item[k]["display"] for k in ("before", "after")]
    record = {"rig": result["rig"], "ports": list(ports), "types": types, "guards": guards,
              "changes": {**changes, **switches}, "approximate": result["approximate"]}
    validate(record)
    return record


class Pending:
    def __init__(self):
        self.clear()

    def clear(self):
        self.token = self.record = None

    def stage(self, record):
        self.token = secrets.token_hex(16)
        self.record = copy.deepcopy(record)
        self.deadline = time.monotonic() + 180
        return self.token

    def consume(self, token):
        if not token or token != self.token or time.monotonic() >= self.deadline:
            raise RuntimeError("Request a fresh preview")
        record = self.record
        self.clear()
        return record


def confirm(record, restore=False):
    """Display plain data in native dialogs. Never interpolate it as script source."""
    action = "Restore" if restore else "Apply"
    lines = []
    for key, pair in record["changes"].items():
        labels = pair.get("labels", [pair["before"], pair["after"]])
        if restore:
            labels = labels[::-1]
        lines.append(f"{key}: {labels[0]} → {labels[1]}")
    for start in range(0, len(lines), 8):
        chunk = lines[start:start + 8]
        text = (f"{action} on {record['rig']} via {record['ports']}?\n"
                "Use a muted spare rig. No Store. Approve all pages before editing.\n"
                + "\n".join(chunk) + f"\nApproximate: {record['approximate']}")
        reply = subprocess.run(["/usr/bin/osascript", "-e", _DIALOG, text],
                               capture_output=True, text=True, timeout=45)
        if reply.returncode or reply.stdout.strip() != "Approve":
            return False
    return True


def guard(query, record):
    _verify_name(query, record["rig"])
    for slot, kind in record["types"].items():
        if _numeric(query, f"{slot}.type") != kind:
            raise RuntimeError(f"Effect changed in {slot}")
    for key, value in record["guards"].items():
        if _numeric(query, key) != value:
            raise RuntimeError(f"Switch changed: {key}")


def execute(query, send, record, changes):
    """Compare before each write and read back immediately. No type changes."""
    validate(record)
    for key, pair in changes.items():
        original = record["changes"][key]
        if {pair["before"], pair["after"]} != {original["before"], original["after"]}:
            raise ValueError("Unapproved target")
        guard(query, record)
        if _numeric(query, key) != pair["before"]:
            raise RuntimeError(f"State changed: {key}")
        send(key, pair["after"])
        if _numeric(query, key) != pair["after"]:
            raise RuntimeError(f"Readback failed: {key}")
