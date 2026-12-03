"""Detached replies from committed application state."""

from __future__ import annotations

from dataclasses import dataclass

from ..application.read_snapshot import PetReadSnapshot
from ..character.animation import PochiClip
from ..pet.care_result import CareResult
from ..pet.mind.reaction_sequence import Cue


@dataclass(frozen=True, slots=True)
class CatSnapshot:
    pet: PetReadSnapshot
    revision: int
    save_pending: bool


@dataclass(frozen=True, slots=True)
class CareReply:
    result: CareResult
    snapshot: CatSnapshot
    text: str
    animation: PochiClip | None
    dialogue: tuple[Cue, ...]
    dialogue_receipt: str | None


class PendingSaveError(RuntimeError):
    """A previous mutation must be saved before another command is admitted."""


class UncertainOperationError(RuntimeError):
    """Unexpected partial execution requires durable-state reconciliation."""
