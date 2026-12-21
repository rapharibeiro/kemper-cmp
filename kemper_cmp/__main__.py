import argparse
import json
import sys

from .ports import list_ports
from .rig import Simulator, snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Kemper diagnostics")
    parser.add_argument("command", choices=["simulate", "ports"])
    args = parser.parse_args(argv)
    try:
        result = snapshot(Simulator()) if args.command == "simulate" else list_ports()
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
