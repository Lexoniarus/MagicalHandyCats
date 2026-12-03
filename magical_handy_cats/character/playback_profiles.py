"""One immutable native-frame schedule shared by simulation and asset packaging."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class PlaybackProfile:
    id: str
    clip: str
    sequence: tuple[int, ...]
    frame_seconds: float
    hold_seconds: float
    cycles: int

    @property
    def duration(self) -> float:
        return len(self.sequence) * self.frame_seconds * self.cycles + self.hold_seconds


@lru_cache(maxsize=1)
def playback_profiles() -> Mapping[str, PlaybackProfile]:
    path = Path(__file__).resolve().parents[1] / "data/pochi_playback.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("Unsupported Pochi playback profiles")
    return MappingProxyType({
        identity: PlaybackProfile(
            identity,
            row.get("clip", identity),
            tuple(row["sequence"]),
            row["durationMs"] / 1000,
            row["holdMs"] / 1000,
            max(1, row["maxCycles"]),
        )
        for identity, row in data["profiles"].items()
    })
