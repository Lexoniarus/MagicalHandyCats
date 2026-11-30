"""Canonical reachability and travel evidence for closed-time finite intake."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..application.session import LoadedPetData, SavedPetReader
from ..pet.mind.object_memory import ObjectMemory
from ..pet.state import PetState
from ..world.contracts import ObjectState
from ..world.portrait import PortraitPoint, PortraitRoom
from ..world.room import RoomPoint
from ..world.state import WorldState
from .portrait_recovery import recover_portrait_custody
from .portrait_session import PortraitSession


class OfflinePortraitAccess:
    def __init__(
        self, saved: dict[str, Any], saved_items: dict[str, Any] | None = None
    ) -> None:
        self.saved = saved
        self.saved_items = saved_items if saved_items is not None else {}

    def prepare_loaded(self, loaded: LoadedPetData) -> LoadedPetData:
        """Cancel actual interrupted custody before elapsed stock reconciliation."""
        snapshot = loaded.world
        if (
            snapshot is None
            or snapshot.room is None
            or not any(
                item.state in (ObjectState.USER_HELD, ObjectState.PET_HELD)
                for item in snapshot.objects
            )
        ):
            return loaded
        world = WorldState(snapshot.surface, snapshot.definitions)
        world.restore_snapshot(snapshot)
        memory = ObjectMemory(loaded.object_memory, now=0)
        point = PortraitPoint(
            snapshot.room.pet.x,
            snapshot.room.pet.depth,
            float(self.saved.get("elevation", 0)),
        )
        recover_portrait_custody(
            world,
            loaded.state,
            memory,
            saved=self.saved_items,
            point=point,
            geometry=PortraitRoom.load(str(self.saved.get("variant", "perch"))),
            now=0,
        )
        gesture = self.saved_items.get("gesture")
        if isinstance(gesture, dict) and gesture.get("id"):
            finished = list(self.saved_items.get("finished_gestures", []))
            self.saved_items["finished_gestures"] = [*finished, gesture["id"]][-256:]
        self.saved_items["gesture"] = None
        return replace(
            loaded, world=world.snapshot(), object_memory=memory.export(now=0)
        )

    def _route(
        self, world: WorldState | None, station: str
    ) -> tuple[PortraitPoint, ...]:
        if world is None or world.snapshot().room is None:
            return ()
        geometry = PortraitRoom.load(str(self.saved.get("variant", "perch")))
        snapshot = world.snapshot() if world else None
        spatial = snapshot.room if snapshot else None
        position = spatial.pet if spatial else RoomPoint(84, 50)
        start = PortraitPoint(
            position.x, position.depth, float(self.saved.get("elevation", 0))
        )
        route = geometry.navigate(
            start,
            PortraitSession.station_support(station),
            dynamic_obstacles=PortraitSession.dynamic_obstacles(world),
        )
        if route is None and start.elevation > 0:
            remaining = self.saved.get("route", [])
            if remaining:
                contact = PortraitPoint(**remaining[0])
                if not PortraitSession.admitted_landing(geometry, start, contact):
                    return ()
                onward = geometry.navigate(
                    contact,
                    PortraitSession.station_support(station),
                    dynamic_obstacles=PortraitSession.dynamic_obstacles(world),
                )
                if onward:
                    return (start, *onward.points)
        return route.points if route else ()

    def accessible(
        self, _state: PetState, world: WorldState | None, station: str
    ) -> bool:
        return bool(self._route(world, station))

    def travel(self, _state: PetState, world: WorldState | None, station: str) -> float:
        path = self._route(world, station)
        return (
            sum(
                math.sqrt(
                    (b.x - a.x) ** 2
                    + (b.depth - a.depth) ** 2
                    + (b.elevation - a.elevation) ** 2
                )
                for a, b in zip(path, path[1:])
            )
            / 32
        )

    def arrive(self, _state: PetState, world: WorldState | None, station: str) -> None:
        path = self._route(world, station)
        if world is None or not path:
            raise ValueError(
                "Offline consumption requires a reachable canonical station"
            )
        point = path[-1]
        spatial = world.snapshot().room
        if spatial is None:
            raise ValueError("Offline intake has no canonical room")
        world.locate_in_room(replace(spatial, pet=RoomPoint(point.x, point.depth)))
        self.saved.update(
            elevation=point.elevation,
            support_id=PortraitSession.station_support(station),
            route=[],
            episode=None,
        )


class PreparedPortraitReader:
    """Composition adapter; the existing restorer still owns all elapsed time."""

    def __init__(self, reader: SavedPetReader, access: OfflinePortraitAccess) -> None:
        self.reader, self.access = reader, access

    def load_session(self, *, now: float | None = None) -> LoadedPetData:
        return self.access.prepare_loaded(self.reader.load_session(now=now))
