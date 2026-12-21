"""Read-only MIDI transport for a directly connected Player."""

import math
import time
from contextlib import contextmanager
from functools import partial

from .sysex import (
    AMP_PARAMETERS, BASE_AMP_PARAMETERS, CABINET_PARAMETERS, RIG_NAME_REQUEST, parameter_request, parse_parameter, parse_rig_name,
)


class ReplyError(RuntimeError):
    """No valid matching reply arrived before the deadline."""


def _wait(port, timeout, parser, label):
    deadline = time.monotonic() + timeout
    last_error = None
    sysex_count = 0
    headers = []
    while (remaining := deadline - time.monotonic()) > 0:
        message = port.poll()
        if message is None:
            time.sleep(min(remaining, 0.005))
        elif message.type == "sysex":
            data = bytes(message.data)
            sysex_count += 1
            # Show only the Kemper header through the function, never the name.
            if data.startswith(bytes.fromhex("00 20 33")) and len(headers) < 4:
                header = data[:6].hex(" ").upper()
                if header not in headers:
                    headers.append(header)
            try:
                result = parser(data)
            except ValueError as exc:
                last_error = str(exc)
                continue
            if result is not None:
                return result

    if last_error:
        raise ReplyError(f"Invalid {label} reply: {last_error}")
    detail = f"Received {sysex_count} SysEx messages."
    if headers:
        detail += " Kemper headers: " + ", ".join(headers)
    raise ReplyError(f"Timed out waiting for the {label}. {detail}")


@contextmanager
def _session(input_name: str, output_name: str, timeout: float):
    """Open one port pair using explicit, unambiguous port names."""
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

        with backend.open_output(output_name, autoreset=False) as output:
            with backend.open_input(input_name) as incoming:
                def query(payload=RIG_NAME_REQUEST, parser=parse_rig_name, label="rig name"):
                    output.send(mido.Message("sysex", data=payload))
                    return _wait(incoming, timeout, parser, label)

                yield query
    except ImportError as exc:
        raise RuntimeError("Install MIDI support with uv sync --extra midi") from exc
    except (OSError, ValueError, EOFError) as exc:
        raise RuntimeError(f"MIDI communication failed: {exc}") from exc


def read_rig_name(input_name: str, output_name: str, timeout: float = 2.0) -> str:
    with _session(input_name, output_name, timeout) as query:
        return query()


def read_amp_snapshot(
    input_name: str, output_name: str, timeout: float = 2.0, *, extended: bool = False
) -> dict:
    selected = AMP_PARAMETERS if extended else BASE_AMP_PARAMETERS
    return _snapshot(input_name, output_name, timeout, "amp", selected)


def read_cabinet_snapshot(input_name: str, output_name: str, timeout: float = 2.0) -> dict:
    return _snapshot(input_name, output_name, timeout, "cabinet", CABINET_PARAMETERS)


def _snapshot(input_name, output_name, timeout, section, selected):
    """Check the rig name before and after sequential parameter reads."""
    with _session(input_name, output_name, timeout) as query:
        name = query()
        parameters = {}
        errors = {}
        for key in selected:
            try:
                raw = query(parameter_request(key), partial(parse_parameter, key=key), key)
                entry = {"raw": raw, "display": None}
                parameters[key] = entry
                entry["display"] = query(
                    parameter_request(key, raw),
                    partial(parse_parameter, key=key, raw=raw),
                    f"{key} display",
                )
            except ReplyError as exc:
                errors[key] = str(exc)
        if query() != name:
            raise RuntimeError("Rig name changed during capture. Retry with a stable rig.")
        if not parameters:
            first = next(iter(errors.values()))
            raise RuntimeError(f"No {section} values received. First error: {first}")
        return {
            "source": "midi",
            "complete": not errors,
            "rig": {"name": name, section: parameters},
            "errors": errors,
        }
