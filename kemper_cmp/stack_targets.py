"""Build preview targets for the active amplifier and cabinet."""

from .sysex import AMP_PARAMETERS, CABINET_PARAMETERS


def stack_targets(section, settings):
    if section not in ("amp", "cabinet") or not isinstance(settings, dict):
        raise ValueError("Expected an amp or cabinet settings object")
    allowed = AMP_PARAMETERS if section == "amp" else CABINET_PARAMETERS
    targets = {}
    for key, value in settings.items():
        if key not in allowed or key in ("amp_model", "kone_imprint"):
            raise ValueError(f"Unsupported {section} setting: {key}")
        if not isinstance(value, str) or not value.strip() or len(value) > 48:
            raise ValueError(f"Use a display string for {key}")
        value = value.strip()
        spec = {"key": key, "target": value}
        if key == "eq_position":
            if value.lower() not in ("pre", "post"):
                raise ValueError("Use Pre or Post")
            spec["enum_raw"] = int(value.lower() == "pre")
        elif key == "enabled":
            if value.lower() not in ("on", "off"):
                raise ValueError("Use On or Off")
            spec["enum_raw"] = int(value.lower() == "on")
        elif key in ("low_cut", "high_cut"):
            spec["off_raw"] = 0 if key == "low_cut" else 16383
        targets[key] = spec
    return targets
