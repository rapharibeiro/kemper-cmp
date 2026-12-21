"""Validate custom controls against the requested algorithm, not the slot name."""

from .sysex import EFFECT_CONTROLS, EFFECT_PAGES


def effect_targets(slot, type_id, parameters):
    """Compile display targets. The caller checks the loaded type before rendering."""
    if slot not in EFFECT_PAGES or type(type_id) is not int:
        raise ValueError("Invalid effect slot or type")
    if not isinstance(parameters, dict):
        raise ValueError("Parameters must be an object")
    targets = {}
    for field, value in parameters.items():
        if field not in EFFECT_CONTROLS.get(type_id, {}):
            raise ValueError(f"Unmapped control {field} for type {type_id}")
        if not isinstance(value, str) or not value.strip() or len(value) > 48:
            raise ValueError(f"Use a display string for {field}")
        spec = {"key": f"{slot}.{type_id}.{field}", "target": value.strip()}
        if type_id in (147, 178) and field == "mix":
            spec["ambience_mix"] = True
        if type_id == 65 and field == "rate":
            spec["chorus_rate"] = True
        if field in ("low_cut", "high_cut"):
            spec["off_raw"] = 0 if field == "low_cut" else 16383
        if field == "to_tempo":
            flags = {"enabled": 1, "disabled": 0}
            if value.strip().lower() not in flags:
                raise ValueError("Use Enabled or Disabled for to_tempo")
            spec["enum_raw"] = flags[value.strip().lower()]
        if field in ("note_1", "note_2"):
            # Only labels confirmed on the Player. Never interpolate note indices.
            notes = {"4/16 (1/4)": 4, "3/16 (1/8 dot)": 3}
            if value.strip() not in notes:
                raise ValueError("Unverified delay subdivision")
            spec["enum_raw"] = notes[value.strip()]
        targets[field] = spec
    return targets
