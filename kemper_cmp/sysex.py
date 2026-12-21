"""Kemper string parameter 1. Mido owns the F0 and F7 framing bytes."""

# See docs/rig-name.md for the product ID discrepancy in the OS 11 manual.
_HEADER = bytes.fromhex("00 20 33 02 7F")
_ADDRESS = bytes.fromhex("00 00 01")  # instance, controller MSB, controller LSB
RIG_NAME_REQUEST = _HEADER + b"\x43" + _ADDRESS
# The observed return header differs from the outgoing request.
_REPLIES = (
    _HEADER + b"\x03" + _ADDRESS,
    bytes.fromhex("00 20 33 00 00 03") + _ADDRESS,
)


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
