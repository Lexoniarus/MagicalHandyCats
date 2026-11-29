"""Describe available Pochi sources without inventing frames or playback timing."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Mapping

from ..pet.catalog_validation import load_json, object_fields


class CatIntent(StrEnum):
    IDLE = "idle"
    MOVE = "move"
    PETTING = "petting"
    SLEEP = "sleep"
    JOY = "joy"
    FEED = "feed"


@dataclass(frozen=True, slots=True)
class PochiClip:
    """One inspected brown reference strip; color atlas crops remain separate."""

    id: str
    source: str
    frame_count: int
    frame_width: int = 64
    frame_height: int = 64


@dataclass(frozen=True, slots=True)
class PochiCatalog:
    clips: Mapping[str, PochiClip]
    intents: Mapping[CatIntent, str | None]

    def resolve(self, intent: CatIntent) -> PochiClip | None:
        """An unavailable action remains unavailable instead of borrowing a pose."""
        identity = self.intents[intent]
        return self.clips[identity] if identity is not None else None

    @classmethod
    def load(cls, path: Path | None = None) -> PochiCatalog:
        source = path or Path(__file__).resolve().parents[1] / "data/pochi.json"
        data = object_fields(
            load_json(source), ("version", "family", "frame_size", "clips", "intents"),
            context="Pochi animation capabilities",
        )
        if (type(data["version"]) is not int or data["version"] != 1
                or data["family"] != "pochi" or data["frame_size"] != [64, 64]):
            raise ValueError("Unsupported Pochi animation description")
        rows = data["clips"]
        if not isinstance(rows, dict) or not rows:
            raise ValueError("Missing Pochi clips")
        clips: dict[str, PochiClip] = {}
        for identity, value in rows.items():
            row = object_fields(value, ("source", "frames"), context="Pochi clip")
            filename, frames = row["source"], row["frames"]
            if (not isinstance(identity, str) or not identity.isidentifier()
                    or not isinstance(filename, str)
                    or type(frames) is not int or not 1 <= frames <= 16):
                raise ValueError("Invalid Pochi clip")
            relative = PurePosixPath(filename)
            if (relative.is_absolute() or ".." in relative.parts
                    or "\\" in filename or ":" in filename
                    or relative.as_posix() != filename or relative.suffix != ".png"):
                raise ValueError("Pochi clip must reference a relative PNG source")
            clips[identity] = PochiClip(identity, filename, frames)
        raw_intents = object_fields(
            data["intents"], tuple(intent.value for intent in CatIntent),
            context="Pochi action coverage",
        )
        intents: dict[CatIntent, str | None] = {}
        for intent in CatIntent:
            clip = raw_intents[intent.value]
            if clip is not None and (not isinstance(clip, str) or clip not in clips):
                raise ValueError("Unknown Pochi clip in action coverage")
            intents[intent] = clip
        return cls(MappingProxyType(clips), MappingProxyType(intents))
