"""OS 11 MIDI Appendix B identifiers. Categories are editorial, not device data."""

from .sysex import EFFECT_CONTROLS

EFFECTS = {
    1: ("Wah Wah", "wah"),
    2: ("Wah Low Pass", "wah"),
    3: ("Wah High Pass", "wah"),
    4: ("Wah Vowel Filter", "wah"),
    6: ("Wah Phaser", "wah"),
    7: ("Wah Flanger", "wah"),
    8: ("Wah Rate Reducer", "wah"),
    9: ("Wah Ring Modulator", "wah"),
    10: ("Wah Freq Shifter", "wah"),
    11: ("Pedal Pitch", "pitch"),
    12: ("Wah Formant Shifter", "wah"),
    13: ("Pedal Vinyl Stop", "pitch"),
    17: ("Bit Shaper", "drive"),
    18: ("Octa Shaper", "drive"),
    19: ("Soft Shaper", "drive"),
    20: ("Hard Shaper", "drive"),
    21: ("Wave Shaper", "drive"),
    32: ("Kemper Drive", "drive"),
    33: ("Green Scream", "drive"),
    34: ("Plus DS", "drive"),
    35: ("One DS", "drive"),
    36: ("Muffin", "drive"),
    37: ("Mouse", "drive"),
    38: ("Kemper Fuzz", "drive"),
    39: ("Metal DS", "drive"),
    42: ("Full OC", "drive"),
    49: ("Compressor", "dynamics"),
    50: ("Auto Swell", "dynamics"),
    57: ("Noise Gate 2:1", "dynamics"),
    58: ("Noise Gate 4:1", "dynamics"),
    64: ("Space", "reverb"),
    65: ("Vintage Chorus", "modulation"),
    66: ("Hyper Chorus", "modulation"),
    67: ("Air Chorus", "modulation"),
    68: ("Vibrato", "modulation"),
    69: ("Rotary Speaker", "modulation"),
    70: ("Tremolo", "modulation"),
    71: ("Micro Pitch", "modulation"),
    81: ("Phaser", "modulation"),
    82: ("Phaser Vibe", "modulation"),
    83: ("Phaser Oneway", "modulation"),
    89: ("Flanger", "modulation"),
    91: ("Flanger Oneway", "modulation"),
    97: ("Graphic Equalizer", "eq"),
    98: ("Studio Equalizer", "eq"),
    99: ("Metal Equalizer", "eq"),
    100: ("Acoustic Simulator", "simulator"),
    101: ("Stereo Widener", "stereo"),
    102: ("Phase Widener", "stereo"),
    103: ("Delay Widener", "stereo"),
    104: ("Double Tracker", "stereo"),
    113: ("Treble Booster", "boost"),
    114: ("Lead Booster", "boost"),
    115: ("Pure Booster", "boost"),
    116: ("Wah Pedal Booster", "boost"),
    121: ("Loop Mono", "loop"),
    122: ("Loop Stereo", "loop"),
    123: ("Loop Distortion", "loop"),
    129: ("Transpose", "pitch"),
    130: ("Chromatic Pitch", "pitch"),
    131: ("Harmonic Pitch", "pitch"),
    132: ("Analog Octaver", "pitch"),
    137: ("Dual Chromatic", "pitch"),
    138: ("Dual Harmonic", "pitch"),
    139: ("Dual Crystal", "pitch"),
    140: ("Dual Loop Pitch", "pitch"),
    145: ("Legacy Delay", "delay"),
    146: ("Single Delay", "delay"),
    147: ("Dual Delay", "delay"),
    148: ("Two Tap Delay", "delay"),
    149: ("Serial TwoTap Delay", "delay"),
    150: ("Crystal Delay", "delay"),
    151: ("Loop Pitch Delay", "delay"),
    152: ("Freq Shifter Delay", "delay"),
    161: ("Rhythm Delay", "delay"),
    162: ("Melody Chromatic", "delay"),
    163: ("Melody Harmonic", "delay"),
    164: ("Quad Delay", "delay"),
    165: ("Quad Chromatic", "delay"),
    166: ("Quad Harmonic", "delay"),
    177: ("Legacy Reverb", "reverb"),
    178: ("Natural Reverb", "reverb"),
    179: ("Easy Reverb", "reverb"),
    180: ("Echo Reverb", "reverb"),
    181: ("Cirrus Reverb", "reverb"),
    182: ("Formant Reverb", "reverb"),
    183: ("Ionosphere Reverb", "reverb"),
    193: ("Spring Reverb", "reverb"),
}

# Labels reported by one Level III Player, not a capability handshake.
OBSERVED = {49, 132, 115, 70, 98, 65, 147, 178}
ALIASES = {70: ["Tube Bias Tremolo"]}


def get_effect_schema(effect_id: int) -> dict[str, object]:
    """Look up a documented effect ID and the subset of mapped controls."""
    if type(effect_id) is not int or effect_id not in EFFECTS:
        raise ValueError("Unknown effect ID. Search the catalog first.")
    name, category = EFFECTS[effect_id]
    return {
        "id": effect_id, "name": name, "category": category,
        "aliases": list(ALIASES.get(effect_id, [])),
        "observed_on_player": effect_id in OBSERVED,
        "read_controls": dict(EFFECT_CONTROLS.get(effect_id, {})),
    }


def list_available_effects(query: str = "") -> dict[str, object]:
    """Search documented names, aliases and categories. Device support varies."""
    terms = query.casefold().split()
    matches = []
    for effect_id, (name, category) in EFFECTS.items():
        text = " ".join([name, category, *ALIASES.get(effect_id, [])]).casefold()
        if all(term in text for term in terms):
            matches.append({"id": effect_id, "name": name, "category": category})
    return {"source": "protocol_catalog", "count": len(matches), "effects": matches}
