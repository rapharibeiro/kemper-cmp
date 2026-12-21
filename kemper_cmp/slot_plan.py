"""Pure effect slot transition planning. No device I/O or apply tokens."""

from .catalog import EFFECTS
from .sysex import EFFECT_PAGES


def slot_plan(slot, current, request):
    if slot not in EFFECT_PAGES or not isinstance(request, dict) or not request:
        raise ValueError("Expected a named slot and a nonempty request")
    if set(request) - {"effect_id", "state", "parameters", "replace_id"}:
        raise ValueError("Unknown slot field")
    previous = (current.get("type") or {}).get("raw")
    state = current.get("state")
    if type(previous) is not int or state not in (("empty",) if previous == 0 else ("on", "off")):
        raise ValueError(f"Unknown initial state for {slot}")
    selected = request.get("effect_id", previous)
    if type(selected) is not int or selected not in EFFECTS:
        raise ValueError("Choose a catalog effect ID")
    changed = previous != selected
    action = "load" if not previous else "replace" if changed else "keep"
    if action == "replace":
        old = request.get("replace_id")
        if type(old) is not int or old != previous:
            raise ValueError(f"{slot} occupied. Explicit replace_id must match the loaded type")
    elif "replace_id" in request:
        raise ValueError("Unexpected replacement ID")
    desired = request.get("state", "off" if changed else state)
    if desired not in ("on", "off"):
        raise ValueError("Use on or off")
    if not changed and state != desired:
        action = "enable" if desired == "on" else "bypass"
    return {"action": action, "before": {"id": previous, "state": state},
            "after": {"id": selected, "effect": EFFECTS[selected][0], "state": desired},
            "loses_previous_settings": action == "replace"}
