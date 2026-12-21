"""Temporary single-slot edits. No persistent storage or arbitrary MIDI."""

import json
import secrets
import subprocess
import time

from .reader import _numeric, _session, _verify_name

_DIALOG = """
on run argv
    set answer to display dialog (item 1 of argv) with title "Kemper audition" buttons {"Cancel", "Approve"} default button "Cancel" cancel button "Cancel" giving up after 40
    if gave up of answer then return "timeout"
    return button returned of answer
end run
"""


def approve(action, plan, before):
    # Pass device text as an argument, never as code.
    text = json.dumps({"rig": plan["rig"], "slot": plan["slot"], "effect": plan["effect"],
                       "goal": plan["goal"], "level": plan["level"], "before": before,
                       "audition": plan["target_raw"]}, indent=1)
    message = f"{action}? Use a spare rig at low volume.\n{text}"
    result = subprocess.run(["/usr/bin/osascript", "-e", _DIALOG, message],
                            capture_output=True, text=True, timeout=45)
    return result.returncode == 0 and result.stdout.strip() == "Approve"


def inspect_slot(query, plan):
    _verify_name(query, plan["rig"])
    slot = plan["slot"]
    kind = _numeric(query, f"{slot}.type")
    if kind == 0:
        return {"type": 0}
    if kind != plan["type_id"]:
        raise RuntimeError("Different effect loaded. No replacement allowed.")
    values = {field: _numeric(query, f"{slot}.{kind}.{field}") for field in plan["target_raw"]}
    return {"type": kind, "enabled": _numeric(query, f"{slot}.enabled"), "values": values}


def transition(query, send, plan, target):
    slot = plan["slot"]
    type_key = f"{slot}.type"
    switch = f"{slot}.enabled"

    def change(key, value, expected):
        _verify_name(query, plan["rig"])
        if _numeric(query, type_key) != expected:
            raise RuntimeError("Slot changed during audition")
        send(key, value)
        if _numeric(query, key) != value:
            raise RuntimeError(f"Readback failed for {key}")

    kind = _numeric(query, type_key)
    if kind not in (0, plan["type_id"]):
        raise RuntimeError("Unexpected effect type")
    if kind == 0 and target["type"]:
        change(type_key, target["type"], 0)
        kind = target["type"]
    if kind:
        if _numeric(query, switch):
            change(switch, 0, kind)
        if not target["type"]:
            change(type_key, 0, kind)
        else:
            for field, value in target["values"].items():
                change(f"{slot}.{kind}.{field}", value, kind)
            if target["enabled"]:
                change(switch, 1, kind)
    if inspect_slot(query, plan) != target:
        raise RuntimeError("Final slot verification failed")


class Audition:
    """One pending preview and one undo record per serialized server."""

    def __init__(self, args):
        self.ports = (args.input, args.output, args.timeout)
        self.pending = None
        self.undo = None

    def stage(self, plan):
        token = secrets.token_hex(12)
        self.pending = (token, time.monotonic() + 180, plan)
        return token

    def apply(self, token):
        if not self.pending or self.pending[0] != token or self.pending[1] < time.monotonic():
            raise RuntimeError("Preview missing or expired. Request a fresh preview.")
        if self.undo:
            raise RuntimeError("Restore the previous audition before another edit.")
        _, _, plan = self.pending
        self.pending = None
        target = {"type": plan["type_id"], "enabled": 1, "values": plan["target_raw"]}
        with _session(*self.ports, audition=True) as (query, send):
            before = inspect_slot(query, plan)
            if before["type"] != plan["previous_type"] or (
                before["type"] and before["enabled"] != int(plan["previous_state"] == "on")
            ):
                raise RuntimeError("Slot changed since preview")
            if not approve("Apply temporary effect", plan, before):
                return {"status": "cancelled"}
            if inspect_slot(query, plan) != before:
                raise RuntimeError("Slot changed during approval")
            try:
                transition(query, send, plan, target)
            except Exception as exc:
                try:
                    transition(query, send, plan, before)
                except Exception as restore:
                    raise RuntimeError("Edit and recovery failed. Check the Player manually.") from restore
                raise RuntimeError("Edit failed. Previous controls restored.") from exc
            self.undo = (plan, before, target)
            return {"status": "applied", "verified": target, "stored": False}

    def restore(self):
        if not self.undo:
            raise RuntimeError("No active audition in this process")
        plan, before, target = self.undo
        with _session(*self.ports, audition=True) as (query, send):
            if inspect_slot(query, plan) != target:
                raise RuntimeError("Audition changed. Refusing to overwrite edits.")
            if not approve("Restore previous slot", plan, before):
                return {"status": "cancelled"}
            if inspect_slot(query, plan) != target:
                raise RuntimeError("Slot changed during approval")
            transition(query, send, plan, before)
            self.undo = None
            self.pending = None
            return {"status": "restored", "verified": before, "stored": False}
