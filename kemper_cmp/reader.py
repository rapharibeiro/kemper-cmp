"""Read-only MIDI transport for a directly connected Player."""

import math
import time
from contextlib import contextmanager
from functools import partial

from .sysex import (
    AMP_PARAMETERS, BASE_AMP_PARAMETERS, CABINET_PARAMETERS, EFFECT_CONTROLS, EFFECT_PAGES,
    RIG_NAME_REQUEST, parameter_request, parse_parameter, parse_rig_name,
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
def _session(input_name: str, output_name: str, timeout: float, *, audition=False):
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

                def change(key, raw):
                    # OS 11 Table 6. No Morph B or Store.
                    frame = parameter_request(key, raw)
                    output.send(mido.Message("sysex", data=frame[:5] + bytes([1]) + frame[6:]))

                yield (query, change) if audition else query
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


def _numeric(query, key):
    return query(parameter_request(key), partial(parse_parameter, key=key), key)


def _display(query, key, raw):
    return query(
        parameter_request(key, raw),
        partial(parse_parameter, key=key, raw=raw),
        f"{key} display",
    )


def _collect_parameters(query, selected):
    parameters = {}
    errors = {}
    for key in selected:
        try:
            raw = _numeric(query, key)
            entry = {"raw": raw, "display": None}
            parameters[key] = entry
            entry["display"] = _display(query, key, raw)
        except ReplyError as exc:
            errors[key] = str(exc)
    return parameters, errors


def _snapshot(input_name, output_name, timeout, section, selected):
    """Check the rig name before and after sequential parameter reads."""
    with _session(input_name, output_name, timeout) as query:
        name = query()
        parameters, errors = _collect_parameters(query, selected)
        _verify_name(query, name)
        if not parameters:
            first = next(iter(errors.values()))
            raise RuntimeError(f"No {section} values received. First error: {first}")
        return {
            "source": "midi",
            "complete": not errors,
            "rig": {"name": name, section: parameters},
            "errors": errors,
        }


def _read_controls(query, slot, entry, errors):
    type_id = entry["type"]["raw"]
    controls = EFFECT_CONTROLS.get(type_id)
    if controls is None:
        errors[f"{slot}.parameters"] = f"Unsupported effect type {type_id}"
        return
    values = {}
    for field in controls:
        key = f"{slot}.{type_id}.{field}"
        try:
            raw = _numeric(query, key)
            values[field] = {"raw": raw, "display": None}
            # Player Vintage Chorus can return a 7-bit Rate in the high byte.
            # Only unpack aligned readings. Keep the original numeric value in JSON.
            render_value = raw
            if type_id == 65 and field == "rate" and raw % 128 == 0:
                render_value = raw >> 7
            values[field]["display"] = _display(query, key, render_value)
        except ReplyError as exc:
            errors[f"{slot}.{field}"] = str(exc)

    try:
        if _numeric(query, f"{slot}.type") != type_id or _numeric(query, f"{slot}.enabled") != 1:
            raise ReplyError("Effect type or switch changed during capture")
    except ReplyError as exc:
        errors[f"{slot}.parameters"] = f"Discarded unverified controls: {exc}"
        entry["state"] = "unknown"
        return
    entry["parameters"] = values


def _collect_effects(query, parameters):
    slots = {}
    errors = {}
    for slot in EFFECT_PAGES:
        entry = {"type": None, "state": "unknown"}
        slots[slot] = entry
        key = f"{slot}.type"
        try:
            raw = _numeric(query, key)
        except ReplyError as exc:
            errors[key] = str(exc)
            continue
        entry["type"] = {"raw": raw, "display": None}
        if raw == 0:
            entry["state"] = "empty"
            continue
        try:
            entry["type"]["display"] = _display(query, key, raw)
        except ReplyError as exc:
            errors[f"{slot}.display"] = str(exc)
        key = f"{slot}.enabled"
        try:
            flag = _numeric(query, key)
            if flag not in (0, 1):
                raise ReplyError(f"Unexpected module switch value: {flag}")
            entry["state"] = "on" if flag else "off"
        except ReplyError as exc:
            errors[key] = str(exc)

        if parameters and entry["state"] == "on":
            _read_controls(query, slot, entry, errors)
    return slots, errors


def read_effect_slots(
    input_name: str, output_name: str, timeout: float = 2.0, *, parameters: bool = False
) -> dict:
    """Discover module types and individual bypass states without editing the rig."""
    with _session(input_name, output_name, timeout) as query:
        name = query()
        slots, errors = _collect_effects(query, parameters)
        _verify_name(query, name)
        if all(entry["type"] is None for entry in slots.values()):
            raise RuntimeError(f"No effect types received. First error: {errors['A.type']}")
        return {
            "source": "midi",
            "complete": not errors,
            "rig": {"name": name, "effects": slots},
            "errors": errors,
        }


def _verify_name(query, name):
    if query() != name:
        raise RuntimeError("Rig name changed during capture. Retry with a stable rig.")


def read_rig_snapshot(input_name: str, output_name: str, timeout: float = 2.0) -> dict:
    """Read all supported sections in one session, checking each boundary."""
    with _session(input_name, output_name, timeout) as query:
        name = query()
        rig = {"name": name}
        errors = {}
        for section, selected in (("amp", AMP_PARAMETERS), ("cabinet", CABINET_PARAMETERS)):
            values, failures = _collect_parameters(query, selected)
            _verify_name(query, name)
            rig[section] = values
            errors.update({f"{section}.{key}": value for key, value in failures.items()})

        slots, failures = _collect_effects(query, parameters=True)
        _verify_name(query, name)
        rig["effects"] = slots
        errors.update({f"effects.{key}": value for key, value in failures.items()})
        if not rig["amp"] and not rig["cabinet"] and all(
            slot["type"] is None for slot in slots.values()
        ):
            raise RuntimeError("No rig parameters or effect types received.")
        return {"source": "midi", "complete": not errors, "rig": rig, "errors": errors}
