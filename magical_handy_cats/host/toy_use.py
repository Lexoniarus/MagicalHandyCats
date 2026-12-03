"""One physical mouse episode across chasing, handover, solo play and return."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from uuid import uuid4

from ..application.cat_stations import CatStationCoordinator
from ..pet.balance import BALANCE
from ..pet.mind.object_memory import ObjectMemory
from ..pet.mind.object_use import ObjectUseOutcome
from ..pet.state import PetState
from ..world.contracts import ObjectFootprint, ObjectState
from ..world.portrait import PortraitPoint
from ..world.portrait_navigation import floor_point_clear, floor_route
from ..world.room import RoomPoint
from ..world.state import WorldState
from .portrait_session import PortraitSession

MOUSE_HOME = PortraitPoint(23.4, 125.2)


class ToyUseExecutor:
    """Use canonical custody and the existing station play-budget owner.

    Pointer input moves the toy only. Routes are replaced at safe floor points,
    never by moving the actor root from a pointer event. Visible-unit receipts
    share the station policy and cannot grant nutrition or repeat a unit.
    """

    def __init__(
        self,
        world: WorldState,
        state: PetState,
        spatial: PortraitSession,
        stations: CatStationCoordinator,
        *,
        saved: dict[str, Any] | None = None,
        memory: ObjectMemory,
        now: Callable[[], float],
    ) -> None:
        self.world, self.state, self.spatial, self.stations = (
            world,
            state,
            spatial,
            stations,
        )
        self.phase = "idle"
        self.react: Callable[[str], bool] = lambda _purpose: False
        self.body_busy: Callable[[], bool] = lambda: False
        self.memory, self.now = memory, now
        self._active_seconds = 0.0
        self._retarget_at = 0.0
        self._control_at = state.lived_seconds
        self._finished: Callable[[bool], None] | None = None
        self._held_by_player = False
        self._pending_return = bool((saved or {}).get("pending_return", False))
        self._last_result: dict[str, Any] | None = None
        self._last_point = spatial.point
        self._anticipation_shown = False
        self._safe_point = MOUSE_HOME
        mice = [
            item
            for item in world.snapshot().objects
            if item.definition_id == "toy_mouse"
            and item.state not in (ObjectState.REMOVED, ObjectState.CONSUMED)
        ]
        if len(mice) > 1:
            raise ValueError("A room must not contain duplicate physical mice")
        if mice:
            self.instance_id = mice[0].instance_id
        else:
            mouse = world.place_resting(
                "toy_mouse", MOUSE_HOME.x, ObjectFootprint(3, 3)
            )
            self.instance_id = mouse.instance_id
            self._depth(MOUSE_HOME.depth)
        existing = stations.snapshot().play
        if existing is not None and existing.activity == "mouse_play":
            stations.cancel_play()  # No pointer or offline play is replayed.
            self._pending_return = True
        self._restore_normalized(saved or {})

    def _restore_normalized(self, saved: dict[str, Any]) -> None:
        if not saved:
            return
        if saved.get("version") != 1 or saved.get("instance_id") != self.instance_id:
            raise ValueError("Invalid persisted toy identity")
        item = self.world.get(self.instance_id)
        expected = saved.get("normalized_revision")
        if type(expected) is not int or expected != item.revision:
            raise ValueError("Toy normalization revision does not match World")
        point = saved.get("safe_point")
        if not isinstance(point, dict):
            raise ValueError("Interrupted toy has no checked placement reference")
        self._safe_point = PortraitPoint(float(point["x"]), float(point["depth"]))
        if saved.get("prior_custody") not in (
            ObjectState.USER_HELD,
            ObjectState.PET_HELD,
        ):
            return
        candidates = (
            self._safe_point,
            MOUSE_HOME,
            *(
                support.point
                for support in self.spatial.geometry.supports
                if support.point.elevation == 0
            ),
        )
        target = next(
            (
                candidate
                for candidate in candidates
                if floor_point_clear(
                    self.spatial.geometry, candidate, self.spatial.obstacles()
                )
            ),
            None,
        )
        if target is None:
            raise ValueError("No checked floor placement for the interrupted mouse")
        # Durable World rows intentionally normalize held objects. Reconcile this
        # same instance before any public projection; never reconstruct a pointer.
        if item.state != ObjectState.RESTING:
            raise ValueError("Interrupted toy was not normalized by the World codec")
        self.world.move_in_room(
            self.instance_id,
            RoomPoint(target.x, target.depth),
            0,
            expected_revision=item.revision,
        )
        self._safe_point = target
        self._pending_return = True
        known = self.memory.learned_instance(self.instance_id)
        if known is not None:
            self.memory.note_placement(
                known.token, x=target.x, height=0, now=self.now(), deferred=False
            )
            self.memory.observe_depth(known.token, target.depth)

    def _depth(self, depth: float) -> None:
        room = self.world.snapshot().room
        assert room is not None
        depths = dict(room.object_depths)
        depths[self.instance_id] = depth
        self.world.locate_in_room(replace(room, object_depths=tuple(depths.items())))

    def is_mouse(self, instance: str) -> bool:
        return instance == self.instance_id

    @property
    def active(self) -> bool:
        return self.phase in (
            "chase",
            "paw",
            "seek",
            "investigate",
            "handover",
            "autoplay",
            "return",
        )

    @property
    def pending_return(self) -> bool:
        return self._pending_return

    def start_resting(self) -> str:
        if self.active or not self._begin_budget(joint=False):
            raise ValueError("Pochi braucht erst eine kleine Spielpause.")
        play = self.stations.snapshot().play
        assert play is not None
        self.phase = "seek"
        self._pending_return = True
        return play.episode_id

    def _begin_budget(self, *, joint: bool) -> bool:
        play = self.stations.snapshot().play
        if play is not None:
            return play.activity == "mouse_play" and self.phase in (
                "chase",
                "paw",
                "handover",
                "investigate",
            )
        try:
            episode = self.stations.start_play(
                "mouse_play", joint=joint, episode_id=f"toy-{uuid4().hex}"
            )
        except ValueError:
            return False
        self.stations.mark_play_contact(episode.episode_id)
        self._active_seconds = 0.0
        self._anticipation_shown = False
        return True

    def drag_started(self) -> None:
        item = self.world.get(self.instance_id)
        room = self.world.snapshot().room
        if item.position is not None and room is not None:
            self._safe_point = PortraitPoint(
                item.position.x, room.depth_for(self.instance_id)
            )
        self._held_by_player = True
        self._pending_return = False
        self._control_at = self.state.lived_seconds
        if self._begin_budget(joint=True):
            self.phase = "chase"
            self.react("notice_moving_toy")

    def drag_moved(self) -> None:
        self._control_at = self.state.lived_seconds

    def drag_finished(self, *, offered: bool) -> None:
        self._held_by_player = False
        self._control_at = self.state.lived_seconds
        if offered:
            self.phase = "handover"
        if not offered:
            self._pending_return = True
            self._end_play()

    def placed_by_user(self) -> None:
        """Explicit placement revokes the old chase and automatic-return authority."""
        self._held_by_player = False
        self._pending_return = False
        self._end_play()

    def placed_safely(self) -> None:
        """Necessary care releases custody while retaining the same mouse's return."""
        self._held_by_player = False
        self._pending_return = True
        self._end_play()

    def begin_held_use(self, instance: str, finished: Callable[[bool], None]) -> bool:
        if not self.is_mouse(instance) or not self._begin_budget(joint=False):
            return False
        # A mixed unit is not wholly joint. Personal contact is awarded only for
        # a unit entirely spent playing together, not for handing over a toy.
        play = self.stations.snapshot().play
        assert play is not None
        self.stations.restore(
            replace(self.stations.snapshot(), play=replace(play, joint=False))
        )
        self._finished = finished
        self._held_by_player = False
        self.phase = "autoplay"
        self._pending_return = True
        return True

    def _end_play(self, *, completed: bool = False) -> None:
        self.stations.cancel_play()
        self._active_seconds = 0.0
        self.phase = "idle"
        finished, self._finished = self._finished, None
        if finished is not None:
            finished(completed)

    def suspend(self) -> None:
        self._held_by_player = False
        self._pending_return = self._pending_return or self.active
        self._end_play()

    def advance(
        self, seconds: float, *, available: bool, return_allowed: bool = True
    ) -> None:
        urgent = (
            min(self.state.satiety, self.state.hydration) <= 20
            or self.state.energy <= 25
        )
        if not available or self.state.sleeping or urgent:
            if self.phase in (
                "chase",
                "paw",
                "seek",
                "investigate",
                "handover",
                "autoplay",
            ):
                self._end_play()
            return
        if self.body_busy():
            return
        if self.phase == "seek":
            item = self.world.get(self.instance_id)
            room = self.world.snapshot().room
            if (
                item.state != ObjectState.RESTING
                or item.position is None
                or room is None
            ):
                self._end_play()
                return
            target = PortraitPoint(item.position.x, room.depth_for(self.instance_id))
            if (
                math.hypot(
                    target.x - self.spatial.point.x,
                    target.depth - self.spatial.point.depth,
                )
                <= 13
                and self.spatial.idle_ready
            ):
                self.phase = "investigate"
            else:
                self._retarget(target)
                self._last_point = self.spatial.point
                return
        if self.phase in ("chase", "paw"):
            if self.state.lived_seconds - self._control_at > 15:
                self._end_play()
                return
            item = self.world.get(self.instance_id)
            room = self.world.snapshot().room
            if item.position is None or room is None or not self._held_by_player:
                self._end_play()
                return
            target = PortraitPoint(item.position.x, room.depth_for(self.instance_id))
            distance = math.hypot(
                target.x - self.spatial.point.x, target.depth - self.spatial.point.depth
            )
            previous = self.phase
            self.phase = "paw" if distance <= 13 else "chase"
            if previous == "chase" and self.phase == "paw":
                self._anticipation_shown = self.react("play_anticipation")
            elif previous == "paw" and self.phase == "chase":
                self.react("play_brake" if distance > 30 else "missed_toy_catch")
            if self.phase == "paw" and not self._anticipation_shown:
                self._anticipation_shown = self.react("play_anticipation")
            if self.body_busy():
                return
            if self.phase == "paw":
                self.spatial.facing = -1 if target.x < self.spatial.point.x else 1
            if not self.body_busy() and (
                distance <= 13 or self.spatial.point != self._last_point
            ):
                self._active_seconds += seconds
            if self.phase == "chase":
                self._retarget(target)
        elif self.phase == "autoplay":
            if not self.body_busy():
                self._active_seconds += seconds
        elif self._pending_return and self.phase in ("idle", "return"):
            if not return_allowed:
                return
            self.phase = "return"
            self._return_home()
        self._last_point = self.spatial.point

    def _retarget(self, target: PortraitPoint) -> None:
        if self.state.lived_seconds < self._retarget_at or self.spatial.elevation:
            return
        episode = self.spatial.episode
        if episode is not None and episode.action != "call":
            return
        self._retarget_at = self.state.lived_seconds + 0.35
        for dx, dy in ((-11, 0), (11, 0), (0, -9), (0, 9)):
            candidate = PortraitPoint(target.x + dx, target.depth + dy)
            if (
                floor_route(
                    self.spatial.geometry,
                    self.spatial.point,
                    candidate,
                    self.spatial.obstacles(),
                )
                is None
            ):
                continue
            if (
                self.spatial.route
                and math.hypot(
                    self.spatial.route[-1].x - candidate.x,
                    self.spatial.route[-1].depth - candidate.depth,
                )
                < 4
            ):
                return
            self.spatial.redirect_floor(candidate.x, candidate.depth)
            return

    def complete_unit(self, episode_id: str, unit: int) -> dict[str, Any]:
        play = self.stations.snapshot().play
        if (
            play is None
            or play.episode_id != episode_id
            or self.phase not in ("chase", "paw", "autoplay")
            or self._active_seconds + 1e-7
            < BALANCE.number("stations", "play_unit_seconds")
        ):
            raise ValueError("Diese sichtbare Spielphase ist noch nicht abgeschlossen.")
        result = self.stations.complete_play_unit(episode_id, unit, visible=True)
        self._active_seconds = 0.0
        self._last_result = {
            "outcome": ObjectUseOutcome.PLAYED,
            "instance_id": self.instance_id,
            "episode_id": episode_id,
            "unit": unit,
            "fun_gained": result.fun_gained,
            "complete": result.complete,
        }
        if result.complete:
            self._pending_return = not self._held_by_player
            self._end_play(completed=True)
            self.react("completed_play")
            known = self.memory.learned_instance(self.instance_id)
            if known is not None:
                # The shared intention owner understands play as its own outcome.
                self.memory.mark_assessed(known.token)
        return dict(self._last_result)

    def _return_home(self) -> None:
        item = self.world.get(self.instance_id)
        if item.state == ObjectState.USER_HELD:
            return
        if self.spatial.elevation or self.spatial.episode is not None:
            return
        room = self.world.snapshot().room
        assert room is not None
        if item.state == ObjectState.RESTING and item.position is not None:
            target = PortraitPoint(item.position.x, room.depth_for(self.instance_id))
            if (
                math.hypot(
                    target.x - self.spatial.point.x,
                    target.depth - self.spatial.point.depth,
                )
                > 14
            ):
                self._retarget(target)
                return
            self.world.collect_resting(
                self.instance_id, expected_revision=item.revision
            )
            item = self.world.get(self.instance_id)
        if item.state != ObjectState.PET_HELD:
            return
        if (
            math.hypot(
                self.spatial.point.x - MOUSE_HOME.x,
                self.spatial.point.depth - MOUSE_HOME.depth,
            )
            > 11
        ):
            self.phase = "return"
            self.spatial.call(MOUSE_HOME.x + 10, MOUSE_HOME.depth - 3)
            return
        self.world.put_down(
            self.instance_id, MOUSE_HOME.x, expected_revision=item.revision
        )
        self._depth(MOUSE_HOME.depth)
        known = self.memory.learned_instance(self.instance_id)
        if known is not None:
            self.memory.note_placement(
                known.token, x=MOUSE_HOME.x, height=0, now=self.now(), deferred=True
            )
            self.memory.observe_depth(known.token, MOUSE_HOME.depth)
        self._pending_return = False
        self.phase = "idle"

    def presentation(self) -> dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "phase": self.phase,
            "home": {"x": MOUSE_HOME.x, "depth": MOUSE_HOME.depth},
            "joint": self._held_by_player,
            "elapsed": self._active_seconds,
        }

    def physical_presentation(self) -> dict[str, Any] | None:
        play = self.stations.snapshot().play
        if play is None or self.phase not in ("chase", "paw", "autoplay"):
            return None
        unit = play.completed_units + 1
        return {
            "id": f"{play.episode_id}:{unit}",
            "episode_id": play.episode_id,
            "unit": unit,
            "duration": BALANCE.number("stations", "play_unit_seconds"),
            "maximum_units": BALANCE.integer("stations", "play_maximum_units"),
            "elapsed": self._active_seconds,
            "kind": "toy",
        }

    def export(self) -> dict[str, Any]:
        item = self.world.get(self.instance_id)
        return {
            "version": 1,
            "instance_id": self.instance_id,
            "pending_return": self._pending_return or self.active,
            "prior_custody": item.state,
            "normalized_revision": item.revision
            + int(item.state != ObjectState.RESTING),
            "safe_point": {"x": self._safe_point.x, "depth": self._safe_point.depth},
        }
