"""Compose existing owner mappers in the caller's one snapshot transaction.

No clock, offline progression or mutable aggregate is introduced. A restored
PetState is assembled from its existing immutable checkpoint representation.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace

from ...application.horoscope_models import HoroscopeHistory, validate_book_bindings
from ...application.session import LoadedPetData
from ...application.settings import PetSettings
from ...application.social_history import SocialContentHistory
from ...application.storage_contracts import SaveRevision
from ...pet.mind.adaptive_models import AdaptiveMemory
from ...pet.mind.object_knowledge import ObjectMemorySnapshot
from ...pet.state import PetState
from ...pet.state_values import PetValues
from ...pet.station_models import StationSnapshot
from ...world.contracts import ObjectDefinition, WorldSnapshot
from .adaptive_rows import read_adaptive, write_adaptive
from .horoscope_rows import read_horoscope, write_horoscope
from .moodlet_rows import read_moodlets, write_moodlets
from .pet_rows import read_pet_core, write_pet_core
from .relationship_rows import read_friendship, write_friendship
from .room_rows import read_room, write_room
from .rows import singleton
from .settings_rows import read_settings, write_settings
from .social_rows import read_social_history, write_social_history
from .station_rows import read_stations, write_stations
from .wish_rows import read_wishes, write_wishes
from .world_rows import read_world_memory, write_world_memory


def write_session_rows(
    connection: sqlite3.Connection,
    values: PetValues,
    settings: PetSettings,
    *,
    adaptive: AdaptiveMemory,
    social_history: SocialContentHistory,
    horoscope: HoroscopeHistory = HoroscopeHistory(),
    world: WorldSnapshot | None,
    object_memory: ObjectMemorySnapshot | None,
    world_recovery_x: float,
    stations: StationSnapshot | None = None,
) -> None:
    """Time/revision were written by the transaction owner; no mapper commits."""
    validate_book_bindings(horoscope, world)
    write_pet_core(connection, values)
    write_settings(connection, settings)
    write_friendship(connection, values.relationship)
    write_moodlets(connection, values.moodlets)
    write_wishes(connection, values.wishes)
    write_world_memory(connection, world, object_memory, recovery_x=world_recovery_x)
    write_room(connection, world)
    write_adaptive(connection, adaptive)
    write_social_history(connection, social_history)
    write_horoscope(connection, horoscope)
    write_stations(connection, stations)


def read_session_rows(
    connection: sqlite3.Connection,
    definitions: tuple[ObjectDefinition, ...],
) -> LoadedPetData:
    anchor = singleton(connection, "save_state")
    revision = SaveRevision(anchor["revision"])
    if revision.value == 0:
        raise ValueError("Persisted checkpoint must have a positive revision")
    state = PetState(
        updated_at=anchor["updated_at"], lived_seconds=anchor["lived_seconds"]
    )
    values = read_pet_core(connection, state.capture_checkpoint())
    state.restore_checkpoint(
        replace(
            values,
            relationship=read_friendship(connection),
            moodlets=read_moodlets(connection),
            wishes=read_wishes(connection),
        )
    )
    world, memory = read_world_memory(connection, definitions)
    if world is not None:
        world = read_room(connection, world)
        if world.room is not None and world.room.geometry_version != 2:
            raise ValueError("Room geometry requires an explicit product migration")
    horoscope = read_horoscope(connection)
    validate_book_bindings(horoscope, world)
    return LoadedPetData(
        state,
        read_settings(connection),
        read_adaptive(connection),
        True,
        world,
        memory,
        read_social_history(connection),
        revision,
        horoscope=horoscope,
        stations=read_stations(connection),
    )
