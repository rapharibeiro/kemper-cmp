"""Simulate the application boundary, without assuming a SysEx format."""

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class Rig:
    name: str
    gain: float
    effects: dict[str, bool]


class RigReader(Protocol):
    source: str

    def read_rig(self) -> Rig: ...


class Simulator:
    source = "simulation"

    def read_rig(self) -> Rig:
        return Rig(
            name="Demo Blues",
            gain=4.2,
            effects={
                "A": True, "B": False, "C": False, "D": False,
                "X": False, "MOD": False, "DLY": True, "REV": True,
            },
        )


def snapshot(reader: RigReader) -> dict:
    return {"source": reader.source, "rig": asdict(reader.read_rig())}
