"""Durable Cat activity admission, independent of rendering and speech."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ..pet.balance import BALANCE
from ..pet.state import PetState

NEEDS = ("satiety", "hydration", "energy", "hygiene")
TEXT = {
    "satiety": "Pochi möchte zuerst etwas fressen.",
    "hydration": "Pochi möchte zuerst etwas trinken.",
    "energy": "Pochi braucht zuerst ein Nickerchen.",
    "hygiene": "Pochi möchte zuerst gepflegt werden.",
}


@dataclass
class CatBehavior:
    last_input: float
    next_roam: float
    blocked: set[str] = field(default_factory=set)
    last_play: str = "scratch_post"
    last_chill: str = ""
    presentation_paused: bool = False
    roaming: bool = False

    @classmethod
    def restore(cls, data: dict[str, Any], elapsed: float) -> CatBehavior:
        if not data:
            return cls(
                elapsed,
                elapsed + BALANCE.number("cat_behavior", "roam_initial_seconds"),
            )
        if type(data.get("version")) is not int or data["version"] != 1:
            raise ValueError("Unsupported Cat behavior checkpoint")
        numbers: list[Any] = [data.get("last_input"), data.get("next_roam")]
        if any(
            type(v) not in (int, float) or not math.isfinite(v) or v < 0
            for v in numbers
        ):
            raise ValueError("Invalid Cat behavior time")
        if type(data.get("roaming", False)) is not bool:
            raise ValueError("Invalid roaming state")
        if type(data.get("presentation_paused", False)) is not bool:
            raise ValueError("Invalid presentation state")
        if data.get("last_play", "scratch_post") not in ("mouse_play", "scratch_post"):
            raise ValueError("Invalid last play activity")
        blocked = data.get("blocked", [])
        if not isinstance(blocked, list) or any(v not in NEEDS for v in blocked):
            raise ValueError("Invalid Cat readiness reasons")
        return cls(
            float(numbers[0]),
            float(numbers[1]),
            set(blocked),
            str(data.get("last_play", "scratch_post")),
            str(data.get("last_chill", "")),
            bool(data.get("presentation_paused", False)),
            bool(data.get("roaming", False)),
        )

    def export(self) -> dict[str, Any]:
        return {
            "version": 1,
            "last_input": self.last_input,
            "next_roam": self.next_roam,
            "blocked": sorted(self.blocked),
            "last_play": self.last_play,
            "last_chill": self.last_chill,
            "presentation_paused": self.presentation_paused,
            "roaming": self.roaming,
            "profile": "cat-naps-v1",
        }

    def readiness(self, state: PetState, *, update: bool = True) -> dict[str, Any]:
        blocked = set(self.blocked)
        for need in NEEDS:
            value = float(getattr(state, need))
            entry = BALANCE.number("cat_behavior", f"game_{need}")
            release = (
                BALANCE.number("cat_behavior", "resume_energy")
                if need == "energy"
                else entry
            )
            if value <= entry:
                blocked.add(need)
            elif value + 1e-7 >= release if need == "energy" else value > release:
                blocked.discard(need)
        if update:
            self.blocked = blocked
        reasons = [
            {
                "need": need,
                "value": float(getattr(state, need)),
                "release_at": BALANCE.number(
                    "cat_behavior",
                    "resume_energy" if need == "energy" else f"game_{need}",
                ),
                "text": TEXT[need],
            }
            for need in NEEDS
            if need in blocked
        ]
        return {"ready": not reasons and not state.sleeping, "reasons": reasons}

    def input(self, elapsed: float) -> None:
        self.last_input = elapsed
        self.next_roam = max(
            self.next_roam,
            elapsed + BALANCE.number("cat_behavior", "roam_initial_seconds"),
        )
