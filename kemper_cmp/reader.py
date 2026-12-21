"""Single-request MIDI transport for a directly connected Player."""

import math
import time

from .sysex import RIG_NAME_REQUEST, parse_rig_name


def _wait_for_name(port, timeout: float) -> str:
    deadline = time.monotonic() + timeout
    last_error = None
    while (remaining := deadline - time.monotonic()) > 0:
        message = port.poll()
        if message is None:
            time.sleep(min(remaining, 0.005))
        elif message.type == "sysex":
            try:
                name = parse_rig_name(bytes(message.data))
            except ValueError as exc:
                last_error = str(exc)
                continue
            if name is not None:
                return name

    if last_error:
        raise RuntimeError(f"Invalid rig name reply: {last_error}")
    raise RuntimeError("Timed out waiting for the rig name. Check both MIDI ports.")


def read_rig_name(input_name: str, output_name: str, timeout: float = 2.0) -> str:
    """Send one read request using explicit, unambiguous port names."""
    if not math.isfinite(timeout) or not 0 < timeout <= 30:
        raise RuntimeError("Timeout must be greater than 0 and at most 30 seconds")
    try:
        import mido
        backend = mido.Backend("mido.backends.rtmidi")
        for direction, name, available in (
            ("input", input_name, backend.get_input_names()),
            ("output", output_name, backend.get_output_names()),
        ):
            if not name.strip() or available.count(name) != 1:
                raise RuntimeError(f"Select a unique MIDI {direction} from 'ports'")

        request = mido.Message("sysex", data=RIG_NAME_REQUEST)
        with backend.open_output(output_name, autoreset=False) as output:
            with backend.open_input(input_name) as incoming:
                output.send(request)
                return _wait_for_name(incoming, timeout)
    except ImportError as exc:
        raise RuntimeError("Install MIDI support with uv sync --extra midi") from exc
    except (OSError, ValueError, EOFError) as exc:
        raise RuntimeError(f"MIDI communication failed: {exc}") from exc
