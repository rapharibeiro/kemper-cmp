"""Kemper rig, amp and cabinet queries. Mido owns the F0 and F7 framing bytes."""

# See docs/rig-name.md for the product ID discrepancy in the OS 11 manual.
_HEADER = bytes.fromhex("00 20 33 02 7F")
_ADDRESS = bytes.fromhex("00 00 01")  # instance, controller MSB, controller LSB
RIG_NAME_REQUEST = _HEADER + b"\x43" + _ADDRESS
# The observed return header differs from the outgoing request.
_HEADERS = (_HEADER, bytes.fromhex("00 20 33 00 00"))
_REPLIES = tuple(header + b"\x03" + _ADDRESS for header in _HEADERS)


def parse_rig_name(data: bytes) -> str | None:
    """Ignore unrelated payloads and reject malformed matching replies."""
    if not data.startswith(_REPLIES):
        return None
    value = data[len(_REPLIES[0]):]
    if not value.endswith(b"\x00"):
        raise ValueError("Missing rig name terminator")
    name = value[:-1]
    if not name or any(byte < 32 or byte > 126 for byte in name):
        raise ValueError("Expected a nonempty printable ASCII rig name")
    return name.decode("ascii")


# OS 11 parameter list, p. 17. Values are page and controller, in decimal.
BASE_AMP_PARAMETERS = {
    "gain": (10, 4),
    "bass": (11, 4),
    "middle": (11, 5),
    "treble": (11, 6),
    "presence": (11, 7),
    "definition": (10, 6),
    "clarity": (10, 7),
    "compressor": (10, 10),
}


AMP_PARAMETERS = {
    **BASE_AMP_PARAMETERS,
    "power_sagging": (10, 8),
    "pick": (10, 9),
    "tube_shape": (10, 11),
    "tube_bias": (10, 12),
    "direct_mix": (10, 15),
    "clean_compensation": (10, 5),
    "amp_volume": (10, 3),
    "bright_cap_intensity": (10, 21),
    "eq_position": (11, 8),
    "amp_model": (10, 0),
}


# OS 11 parameter list, p. 18. Cabinet address page 0x0C.
CABINET_PARAMETERS = {
    "enabled": (12, 2),
    "high_shift": (12, 4),
    "low_shift": (12, 5),
    "character": (12, 6),
    "pure_cabinet": (12, 7),
    "kone_imprint": (12, 8),
    "low_cut": (12, 9),
    "high_cut": (12, 10),
}

# OS 11 parameter list, pp. 18 and 23. Pages are not contiguous.
EFFECT_PAGES = {"A": 50, "B": 51, "C": 52, "D": 53, "X": 56, "MOD": 58, "DLY": 60, "REV": 61}
EFFECT_PARAMETERS = {
    f"{slot}.{field}": (page, controller)
    for slot, page in EFFECT_PAGES.items()
    for field, controller in (("type", 0), ("enabled", 3))
}
# Selected controls from the OS 11 parameter list, pp. 18-23.
# Controller numbers are reused across algorithms. Include the type in each key.
EFFECT_CONTROLS = {
    32: {"drive": 16, "tone": 17, "definition": 21, "slim_down": 23},
    33: {"drive": 16, "tone": 17},
    49: {"intensity": 18, "attack": 19, "squash": 33},
    98: {  # Studio Equalizer
        "low_gain": 42, "low_frequency": 43, "high_gain": 44, "high_frequency": 45,
        "mid_1_gain": 46, "mid_1_frequency": 47, "mid_1_q": 48,
        "mid_2_gain": 49, "mid_2_frequency": 50, "mid_2_q": 51,
        "low_cut": 67, "high_cut": 68, "volume": 6,
    },
    65: {"mix": 4, "rate": 20, "depth": 21},  # Vintage Chorus
    147: {  # Dual Delay
        "mix": 69, "to_tempo": 80, "time_1": 71, "time_2": 72,
        "note_1": 76, "note_2": 77, "feedback_1": 93, "feedback_2": 96,
        "low_cut": 98, "high_cut": 99,
    },
    178: {  # Natural Reverb
        "mix": 69, "decay_time": 93, "predelay": 72, "high_cut": 68,
    },
}
_CONTROL_ADDRESSES = {
    f"{slot}.{type_id}.{field}": (page, controller)
    for slot, page in EFFECT_PAGES.items()
    for type_id, controls in EFFECT_CONTROLS.items()
    for field, controller in controls.items()
}
_PARAMETERS = {**AMP_PARAMETERS, **CABINET_PARAMETERS, **EFFECT_PARAMETERS, **_CONTROL_ADDRESSES}


def parameter_request(key: str, raw: int | None = None) -> bytes:
    """Request the current value, or its device-rendered text when supplied."""
    address = bytes(_PARAMETERS[key])
    if raw is None:
        return _HEADER + b"\x41\x00" + address
    if not 0 <= raw <= 16383:
        raise ValueError("Expected a 14-bit value")
    return _HEADER + b"\x7c\x00" + address + bytes((raw >> 7, raw & 127))


def parse_parameter(data: bytes, key: str, raw: int | None = None) -> int | str | None:
    request = parameter_request(key, raw)
    # Reply functions 01 and 3C mirror requests 41 and 7C.
    suffix = bytes([request[5] - 0x40]) + request[6:9]
    if not data.startswith(tuple(header + suffix for header in _HEADERS)):
        return None
    if raw is not None:
        if len(data) < 11 or max(data[9:11]) > 127:
            raise ValueError("Invalid rendered value bytes")
        echoed = (data[9] << 7) | data[10]
        if echoed != raw:
            # Keep waiting for a matching frame. Never apply another value's text.
            raise ValueError(f"Rendered value mismatch: requested {raw}, received {echoed}")
    value = data[len(request):]
    if raw is None:
        if len(value) != 2 or max(value) > 127:
            raise ValueError("Expected two 7-bit bytes")
        return (value[0] << 7) | value[1]
    if len(value) < 2 or value[-1] or any(b < 32 or b > 126 for b in value[:-1]):
        raise ValueError("Invalid display string")
    return value[:-1].decode("ascii")
