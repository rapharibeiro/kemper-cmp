"""Audition starting points. Values are raw MIDI positions, not display units."""

from .catalog import EFFECTS
from .sysex import EFFECT_PAGES

PRE = ("C", "B", "D", "A")
POST = ("MOD", "X", "DLY", "REV")

# intent: type, preferred slots, rationale, (subtle, balanced, pronounced) raw values
VOICES = {
    "blues_lead": (32, PRE, "Add drive before the amp while keeping pick dynamics.",
                   {"drive": (1400, 3000, 4800), "tone": (7200, 7800, 8300)}),
    "tight_rhythm": (33, PRE, "Use low drive and a brighter attack before distortion.",
                     {"drive": (200, 950, 1800), "tone": (8200, 9000, 9800)}),
    "clean_sustain": (49, ("A", "B", "C", "D"), "Smooth clean peaks before the stack.",
                      {"intensity": (1400, 2800, 4200), "attack": (6000, 7500, 8800)}),
    "wide_chorus": (65, POST, "Add pitch movement after the amp and retain a dry center.",
                    {"mix": (2000, 4200, 7117), "depth": (5200, 9500, 13000)}),
    "lead_presence": (98, ("X", "MOD", "DLY", "REV"), "Help a lead cut through near 1.5 kHz.",
                      {"mid_2_frequency": (9500,)*3, "mid_2_q": (8192,)*3,
                       "mid_2_gain": (8500, 8793, 9200)}),
    "rhythmic_delay": (147, ("DLY", "MOD", "X", "REV"),
                       "Pair quarter and dotted eighth repeats. Check the rig tempo.",
                       {"to_tempo": (1,)*3, "note_1": (4,)*3, "note_2": (3,)*3,
                        "feedback_1": (2500, 3800, 4800), "feedback_2": (2500, 3800, 4800),
                        "mix": (1200, 2200, 3200)}),
    "room": (178, ("REV", "DLY", "MOD", "X"), "Use a short tail to keep phrases distinct.",
             {"mix": (500, 900, 1400), "decay_time": (1400, 2600, 3900)}),
    "ambient": (178, ("REV", "DLY", "MOD", "X"), "Build a longer tail behind sustained notes.",
                {"mix": (1400, 2300, 3200), "decay_time": (4800, 7000, 9100)}),
}
LEVELS = ("subtle", "balanced", "pronounced")


def list_tone_goals() -> dict[str, object]:
    """Match a musical request to a goal. Ask for clarification if priorities conflict."""
    return {"levels": list(LEVELS), "goals": [
        {"goal": goal, "id": kind, "effect": EFFECTS[kind][0], "reason": reason,
         "controls": list(controls), "preferred_slots": list(order)}
        for goal, (kind, order, reason, controls) in VOICES.items()
    ]}


def demo_rig():
    """Dedicated illustrative fixture, never a fallback for missing MIDI data."""
    return {"name": "Demo Blues", "effects": {
        slot: {"type": {"raw": 0}, "state": "empty"} for slot in EFFECT_PAGES
    }}


def design(rig, goal, level="balanced", slot=None):
    if goal not in VOICES or level not in LEVELS:
        raise ValueError("Select a listed goal and intensity")
    kind, order, reason, controls = VOICES[goal]
    if slot is not None and slot not in order:
        raise ValueError("Slot is outside the suggested signal-chain section")
    candidates = (slot,) if slot else order
    effects = rig["effects"]
    for desired in (kind, 0):
        for target in candidates:
            entry = effects[target]
            states = ("empty",) if desired == 0 else ("on", "off")
            if entry["state"] in states and (entry["type"] or {}).get("raw") == desired:
                return {
                    "rig": rig["name"], "goal": goal, "level": level, "slot": target,
                    "effect": EFFECTS[kind][0], "type_id": kind, "reason": reason,
                    "previous_type": desired, "previous_state": entry["state"],
                    "action": "load" if desired == 0 else "adjust",
                    "target_raw": {k: v[LEVELS.index(level)] for k, v in controls.items()},
                    "target_state": "on",
                }
    raise ValueError("No matching or empty slot. Preserve loaded effects. Try a spare rig.")
