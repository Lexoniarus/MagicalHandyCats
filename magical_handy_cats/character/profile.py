"""Inject original cat dialogue into the retained situational mind."""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from ..pet.mind import PetMind
from ..pet.mind.catalog import DialogueBook
from .animation import PochiCatalog


@dataclass(frozen=True, slots=True)
class CatProfile:
    dialogue_source: Path
    animations: PochiCatalog

    @classmethod
    def load(cls) -> CatProfile:
        data = Path(__file__).resolve().parents[1] / "data"
        return cls(data / "dialogues/de/index.json", PochiCatalog.load())

    def create_mind(self, *, started_at: float, rng: random.Random) -> PetMind:
        """Each session owns its dialogue rotation and RNG."""
        return PetMind(
            DialogueBook.from_file(self.dialogue_source, rng=rng),
            rng=rng,
            started_at=started_at,
        )
