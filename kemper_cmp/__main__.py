import argparse
import json
import sys

from .ports import list_ports
from .reader import (
    read_amp_snapshot, read_cabinet_snapshot, read_effect_slots, read_rig_name, read_rig_snapshot,
)
from .rig import Simulator, snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Kemper diagnostics")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("simulate", help="Print a fictional rig snapshot")
    commands.add_parser("ports", help="List MIDI endpoints")
    for command in ("rig-name", "rig-snapshot", "amp-snapshot", "cabinet-snapshot", "effect-slots"):
        read = commands.add_parser(command, help="Query one directly connected Player")
        read.add_argument("--input", required=True, help="Exact MIDI input name")
        read.add_argument("--output", required=True, help="Exact MIDI output name")
        read.add_argument("--timeout", type=float, default=2.0, help="Seconds per reply (0, 30]")
        if command == "effect-slots":
            read.add_argument(
                "--parameters", action="store_true",
                help="Read selected controls for supported active effects",
            )
        if command == "amp-snapshot":
            read.add_argument(
                "--extended", action="store_true",
                help="Read 18 amp and EQ parameters instead of the standard eight",
            )
    args = parser.parse_args(argv)
    try:
        if args.command == "simulate":
            result = snapshot(Simulator())
        elif args.command == "ports":
            result = list_ports()
        elif args.command == "rig-snapshot":
            result = read_rig_snapshot(args.input, args.output, args.timeout)
        elif args.command == "effect-slots":
            result = read_effect_slots(
                args.input, args.output, args.timeout, parameters=args.parameters
            )
        elif args.command == "cabinet-snapshot":
            result = read_cabinet_snapshot(args.input, args.output, args.timeout)
        elif args.command == "amp-snapshot":
            result = read_amp_snapshot(
                args.input, args.output, args.timeout, extended=args.extended
            )
        else:
            name = read_rig_name(args.input, args.output, args.timeout)
            result = {"source": "midi", "rig": {"name": name}}
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
