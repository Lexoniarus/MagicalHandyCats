"""Restore a desktop pet session without coupling application code to disk I/O.

The repository only decodes saved values. This service advances closed time
with unknown activity before anchoring a session; it never generates resources.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from typing import Callable, Protocol

from ..pet.mind.adaptive import AdaptiveRoutine
from ..pet.mind.adaptive_models import AdaptiveMemory
from ..pet.mind.object_knowledge import ObjectMemorySnapshot
from ..pet.mind.object_memory import ObjectMemory
from ..pet.state import PetState
from ..pet.station_models import StationSnapshot
from ..pet.wishes import WishContext
from ..world.contracts import WorldSnapshot
from ..world.state import WorldState
from .active_time import ActiveSessionClock, SessionInputs
from .cat_behavior import CatBehavior
from .cat_stations import CatStationCoordinator
from .horoscope_models import HoroscopeHistory
from .session_time import SessionTimeProgression
from .settings import PetSettings
from .social_history import SocialContentHistory
from .storage_contracts import SaveRevision
from .wish_forecast import RoomTimeProgression


@dataclass(frozen=True, slots=True)
class WorldSessionSnapshot:
    """Capture the paired physical/cognitive owners on the application thread."""

    world: WorldSnapshot
    object_memory: ObjectMemorySnapshot
    recovery_x: float


@dataclass(frozen=True, slots=True)
class LoadedPetData:
    """Decoded repository data, with explicit provenance for catch-up rules."""

    state: PetState
    settings: PetSettings
    adaptive_memory: AdaptiveMemory
    restored_from_save: bool
    world: WorldSnapshot | None = None
    object_memory: ObjectMemorySnapshot | None = None
    social_history: SocialContentHistory = SocialContentHistory()
    revision: SaveRevision = SaveRevision()
    horoscope: HoroscopeHistory = HoroscopeHistory()
    stations: StationSnapshot | None = None


class SavedPetReader(Protocol):
    """Read saved values without performing any domain simulation."""

    def load_session(self, *, now: float | None = None) -> LoadedPetData: ...


class SavedPetWriter(Protocol):
    """Save all owners together and return a revision only after successful commit."""

    def save(
        self,
        pet: PetState,
        settings: PetSettings,
        *,
        expected_revision: SaveRevision,
        adaptive: AdaptiveMemory,
        social_history: SocialContentHistory,
        world: WorldSnapshot | None = None,
        world_recovery_x: float = 0,
        object_memory: ObjectMemorySnapshot | None = None,
        horoscope: HoroscopeHistory = HoroscopeHistory(),
        stations: StationSnapshot | None = None,
    ) -> SaveRevision: ...


class SavedPetStore(SavedPetReader, SavedPetWriter, Protocol):
    """One configured persistence adapter for session reads and guarded writes."""


@dataclass(frozen=True, slots=True)
class RestoredPetSession:
    """References to the mutable objects used for this desktop session."""

    state: PetState
    settings: PetSettings
    adaptive: AdaptiveRoutine
    world: WorldSnapshot | None = None
    object_memory: ObjectMemorySnapshot | None = None
    social_history: SocialContentHistory = SocialContentHistory()
    revision: SaveRevision = SaveRevision()
    horoscope: HoroscopeHistory = HoroscopeHistory()
    stations: StationSnapshot | None = None


class PetSessionRestorer:
    """Restore saved values and advance all unobserved closed time once."""

    def __init__(
        self,
        reader: SavedPetReader,
        *,
        wall_time: Callable[[], float] = time.time,
        clock: ActiveSessionClock | None = None,
        wish_context: Callable[[PetState, PetSettings], WishContext] | None = None,
        routine_factory: Callable[[AdaptiveMemory], AdaptiveRoutine] = AdaptiveRoutine,
        behavior: CatBehavior | None = None,
        station_accessible: Callable[[PetState, WorldState | None, str], bool]
        | None = None,
        station_travel_seconds: Callable[[PetState, WorldState | None, str], float]
        | None = None,
        station_arrive: Callable[[PetState, WorldState | None, str], None]
        | None = None,
    ) -> None:
        self._reader = reader
        self._wall_time = wall_time
        self._clock = clock
        self._wish_context = wish_context
        self._routine_factory = routine_factory
        self._behavior = behavior
        self._station_accessible = station_accessible
        self._station_travel_seconds = station_travel_seconds
        self._station_arrive = station_arrive

    def restore(self) -> RestoredPetSession:
        now = self._wall_time()
        if self._clock is not None:
            # Align the live anchor with the closed-time endpoint before I/O
            # and catch-up work, so initialization itself is not lost/replayed.
            self._clock.consume(wall_time=now)
        loaded = self._reader.load_session(now=now)
        adaptive = self._routine_factory(loaded.adaptive_memory)
        if (
            adaptive.sleep_context().cat_naps
            and loaded.state.sleep_episode.kind == "main"
        ):
            loaded.state.restore_checkpoint(
                replace(
                    loaded.state.capture_checkpoint(),
                    sleep_episode=replace(loaded.state.sleep_episode, kind="nap"),
                )
            )
        world = None
        memory = ObjectMemory(loaded.object_memory)
        if loaded.world is not None:
            world = WorldState(loaded.world.surface, loaded.world.definitions)
            world.restore_snapshot(loaded.world)
        access = self._station_accessible
        travel, arrive = self._station_travel_seconds, self._station_arrive
        stations = (
            CatStationCoordinator(
                loaded.state,
                loaded.stations,
                accessible=lambda station: (
                    access(loaded.state, world, station) if access else False
                ),
                travel_seconds=lambda station: (
                    travel(loaded.state, world, station) if travel else 0.0
                ),
                arrive=lambda station: (
                    arrive(loaded.state, world, station) if arrive else None
                ),
            )
            if loaded.stations is not None
            else None
        )
        elapsed = now - loaded.state.updated_at
        if loaded.restored_from_save and math.isfinite(elapsed) and elapsed > 0:
            context = adaptive.sleep_context()
            if world is not None:
                base = SessionTimeProgression(
                    world, memory, stations=stations, behavior=self._behavior
                )
                progression: SessionTimeProgression | RoomTimeProgression = base
                context_for = self._wish_context
                if context_for is not None:
                    progression = RoomTimeProgression(
                        base,
                        lambda state: context_for(state, loaded.settings),
                    )
                progression.advance(
                    loaded.state,
                    SessionInputs(
                        now,
                        0,
                        loaded.settings.auto_routine,
                        None,
                        False,
                        False,
                        None,
                        sleep_context=context,
                    ),
                    elapsed,
                    reconstruct=True,
                )
            else:
                loaded.state.advance(
                    now,
                    auto_routine=loaded.settings.auto_routine,
                    elapsed_seconds=elapsed,
                    sleep_context=context,
                    observed=False,
                )
        loaded.state.introduce_hydration(now)
        loaded.state.anchor_live_session(now)
        if stations is None:
            stations = CatStationCoordinator(loaded.state)
        # Physical contact rewards never reconstruct while the app is absent.
        stations.cancel_play()
        return RestoredPetSession(
            state=loaded.state,
            settings=loaded.settings,
            adaptive=adaptive,
            social_history=loaded.social_history,
            horoscope=loaded.horoscope,
            world=world.snapshot() if world is not None else None,
            object_memory=memory.export(now=0) if world is not None else None,
            revision=loaded.revision,
            stations=stations.snapshot(),
        )
