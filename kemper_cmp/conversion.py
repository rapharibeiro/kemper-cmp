"""Resolve display targets using bounded, read-only device formatting requests."""

import re
from decimal import Decimal

_NUMBER = re.compile(r"([+-]?[0-9]{1,8}(?:\.[0-9]{1,8})?)\s*(khz|hz|db|ms|s|%)?", re.I)


def quantity(text):
    """Return a comparable magnitude and canonical unit without float rounding."""
    if not isinstance(text, str) or len(text) > 48:
        raise ValueError("Use a short display string with its unit")
    text = text.strip()
    if text.startswith("<") and text.endswith(">"):
        text = text[1:-1]
    match = _NUMBER.fullmatch(text)
    if not match:
        raise ValueError(f"Unsupported numeric display: {text!r}")
    value, unit = Decimal(match[1]), (match[2] or "").lower()
    if unit in ("khz", "s"):
        return value * 1000, {"khz": "hz", "s": "ms"}[unit]
    return value, unit


_BALANCED = re.compile(r"100(?:[.]0+)?%?\s*/\s*100(?:[.]0+)?%")


def ambience_percent(label):
    """Only the equal-level pair is equivalent to a single 100% target."""
    if _BALANCED.fullmatch(label.strip()):
        return Decimal(100)
    value, unit = quantity(label)
    if unit != "%" or not 0 <= value <= 100:
        raise ValueError("Use a Mix percentage from 0% through 100%")
    return value


def resolve(target, render, *, chorus_rate=False, off_raw=None, ambience_mix=False):
    """Search an increasing numeric range. Never extrapolate a device value."""
    if isinstance(target, str) and target.strip().casefold() == "off":
        if off_raw not in (0, 16383):
            raise ValueError("Off is not mapped for this control")
        label = render(off_raw)
        if label.strip().casefold() != "off":
            raise ValueError("Device did not confirm Off")
        return {"raw": off_raw, "display": label, "exact": True}

    wanted, unit = quantity(target)
    low, high = (0, 127) if chorus_rate else (0, 16383)
    if ambience_mix:
        if unit != "%" or not 0 <= wanted <= 100:
            raise ValueError("Use a Mix percentage from 0% through 100%")
        # Above the midpoint the dry signal attenuates. Stay on the wet ramp.
        high = 8191
        # Prefer the observed midpoint over lower values rounded to 100%.
        if wanted == 100:
            label = render(high)
            if ambience_percent(label) != wanted:
                raise ValueError("Device did not confirm the Mix midpoint")
            return {"raw": high, "display": label, "exact": True}
    best = None
    bounds = set()
    while low <= high:
        value = (low + high) // 2
        label = render(value)
        if label.strip().casefold() == "off" and off_raw in (0, 16383):
            if off_raw == 0:
                low = value + 1
            else:
                high = value - 1
            continue
        if ambience_mix:
            actual, actual_unit = ambience_percent(label), "%"
        else:
            actual, actual_unit = quantity(label)
        if actual_unit != unit:
            raise ValueError(f"Device rendered {label!r}. Check target units.")
        delta = actual - wanted
        candidate = (abs(delta), value, label)
        if best is None or candidate < best:
            best = candidate
        if not delta:
            break
        bounds.add(delta > 0)
        if delta > 0:
            high = value - 1
        else:
            low = value + 1
    if best is None or (best[0] and len(bounds) != 2):
        raise ValueError("Target outside the confirmed device range")
    distance, value, label = best
    return {"raw": value << 7 if chorus_rate else value, "display": label,
            "exact": distance == 0}
