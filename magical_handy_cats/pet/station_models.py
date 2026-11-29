"""Immutable finite supplies and physical-play episodes, never another pet."""

from dataclasses import dataclass
from typing import Literal

PhysicalActivity = Literal["mouse_play", "scratch_post"]
BowlKind = Literal["food", "water"]


@dataclass(frozen=True, slots=True)
class FoodPortion:
    portion_id: str
    food_id: str


@dataclass(frozen=True, slots=True)
class PhysicalPlayEpisode:
    episode_id: str
    activity: PhysicalActivity
    joint: bool
    phase: Literal["approach", "active"]
    unit_started: float
    completed_units: int = 0
    awarded_fun: float = 0.0


@dataclass(frozen=True, slots=True)
class OfflineApproach:
    kind: BowlKind
    arrive_at: float


@dataclass(frozen=True, slots=True)
class StationSnapshot:
    food: tuple[FoodPortion, ...] = ()
    water: tuple[str, ...] = ()
    next_portion_id: int = 1
    play: PhysicalPlayEpisode | None = None
    play_available_at: float = 0.0
    offline_food: int = 0
    offline_water: int = 0
    starter_granted: bool = True
    approach: OfflineApproach | None = None


@dataclass(frozen=True, slots=True)
class PhysicalPlayResult:
    episode_id: str
    completed_units: int
    fun_gained: float
    complete: bool
