"""Actor and shared-room references composed around the existing domain owners."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NewType
from uuid import uuid4

from ..pet.mind import PetMind
from ..pet.mind.object_memory import ObjectMemory
from ..pet.state import PetState
from ..world.state import WorldState
from .cat_behavior import CatBehavior
from .cat_stations import CatStationCoordinator

CatId = NewType("CatId", str)


def restore_cat_id(value: object) -> CatId:
    """Assign an identity once; malformed persisted identities never get replaced."""
    if value is None:
        return CatId(f"cat_{uuid4().hex}")
    if not isinstance(value, str) or re.fullmatch(r"cat_[a-f0-9]{32}", value) is None:
        raise ValueError("Invalid persisted cat identity")
    return CatId(value)


@dataclass(frozen=True, slots=True)
class CatContext:
    """References, not a second simulation, for one independently living actor."""

    actor_id: CatId
    state: PetState
    mind: PetMind
    memory: ObjectMemory
    behavior: CatBehavior

    def require_actor(self, explicit: object) -> None:
        if explicit is not None and explicit != self.actor_id:
            raise ValueError("Diese Aktion gehört nicht zu dieser Katze.")


@dataclass(frozen=True, slots=True)
class RoomContext:
    """The room owns shared object identity and finite supplies exactly once."""

    world: WorldState
    stations: CatStationCoordinator
