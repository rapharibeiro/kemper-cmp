"""Enumerate MIDI endpoint names without opening input or output ports."""


def list_ports() -> dict[str, list[str]]:
    try:
        import mido
        backend = mido.Backend("mido.backends.rtmidi")
        return {
            "inputs": backend.get_input_names(),
            "outputs": backend.get_output_names(),
        }
    except ImportError as exc:
        raise RuntimeError("Install MIDI support with uv sync --extra midi") from exc
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(f"MIDI enumeration failed: {exc}") from exc
