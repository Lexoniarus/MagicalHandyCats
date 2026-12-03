"""Bounded, support-qualified everyday poses and one real cardboard box."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any
from uuid import uuid4

from ..application.cat_context import CatContext, RoomContext
from ..character.playback_profiles import playback_profiles
from ..world.contracts import ObjectFootprint, ObjectState
from ..world.portrait import PortraitPoint
from ..world.portrait_navigation import floor_point_clear
from .portrait_session import PortraitSession


@dataclass(frozen=True, slots=True)
class BodyEpisode:
    id: str
    purpose: str
    profiles: tuple[str, ...]
    beat: int = 0
    elapsed: float = 0.0


class CatActivityCoordinator:
    """Publish finite semantic episodes; optional acting never owns pet effects."""

    def __init__(
        self,
        cat: CatContext,
        room: RoomContext,
        spatial: PortraitSession,
        *,
        saved: dict[str, Any] | None = None,
    ) -> None:
        self.cat, self.room, self.spatial = cat, room, spatial
        data = saved or {}
        self.next_rest = float(data.get("next_rest", cat.state.lived_seconds + 35))
        self.next_box = float(data.get("next_box", cat.state.lived_seconds + 70))
        self.episode: BodyEpisode | None = None
        self.box_phase = "idle"
        self.profiles = playback_profiles()
        boxes = [
            item
            for item in room.world.snapshot().objects
            if item.definition_id == "cat_box"
            and item.state not in (ObjectState.REMOVED, ObjectState.CONSUMED)
        ]
        if len(boxes) > 1:
            raise ValueError("A room must not contain duplicate cardboard boxes")
        if boxes:
            self.box_id = boxes[0].instance_id
        else:
            box = room.world.place_resting("cat_box", 78, ObjectFootprint(19, 19))
            self.box_id = box.instance_id
            spatial_state = room.world.snapshot().room
            assert spatial_state is not None
            depths = dict(spatial_state.object_depths)
            depths[self.box_id] = 28
            room.world.locate_in_room(
                replace(spatial_state, object_depths=tuple(depths.items()))
            )
        if data.get("box_phase") not in (None, "idle") and self._at_box_contact():
            self.box_phase = "occupied"
            self.episode = BodyEpisode(uuid4().hex, "box_exit", ("box_hide",))
        if spatial.motion is not None and spatial.motion.recipe == "box_enter":
            self.box_phase = "cancel_entry"
            self.episode = None
        elif spatial.motion is not None and spatial.motion.recipe == "box_exit":
            self.box_phase = "exit_hop"
            self.episode = None

    def _at_box_contact(self) -> bool:
        item = self.room.world.get(self.box_id)
        room = self.room.world.snapshot().room
        return (
            item.position is not None
            and room is not None
            and abs(item.position.x - self.spatial.point.x) < 0.01
            and abs(room.depth_for(self.box_id) - self.spatial.point.depth) < 0.01
        )

    @property
    def active(self) -> bool:
        return self.episode is not None or self.box_phase != "idle"

    def _floor_pose_fits(self) -> bool:
        point = self.spatial.point
        if point.elevation or not self.spatial.idle_ready:
            return False
        # Full floor acting envelope, wider than the walking foot radius.
        obstacles = (*self.spatial.geometry.obstacles, *self.spatial.obstacles())
        return (
            20 <= point.x <= 160
            and 10 <= point.depth <= 122
            and not any(
                o.inflated(20, 9).contains(point, strict=True) for o in obstacles
            )
        )

    def trigger(self, purpose: str, *profiles: str) -> bool:
        if self.active or not profiles or not self._floor_pose_fits():
            return False
        if any(profile not in self.profiles for profile in profiles):
            raise ValueError("Unknown body playback profile")
        self.episode = BodyEpisode(uuid4().hex, purpose, tuple(profiles))
        return True

    def interrupt(self) -> None:
        if self.box_phase == "occupied":
            if self.episode is None or self.episode.purpose != "box_exit":
                self.episode = BodyEpisode(uuid4().hex, "box_exit", ("box_hide",))
        elif self.box_phase in ("approach", "approach_floor"):
            if (
                self.spatial.motion is not None
                and self.spatial.motion.recipe == "box_enter"
            ):
                self.box_phase = "cancel_entry"
            else:
                self.spatial.cancel()
                self.box_phase = "idle"
        else:
            self.episode = None

    def enter_box(self) -> bool:
        if self.active or not self.spatial.idle_ready or self.spatial.elevation:
            return False
        box = self.room.world.get(self.box_id)
        room = self.room.world.snapshot().room
        if box.state != ObjectState.RESTING or box.position is None or room is None:
            return False
        target = PortraitPoint(box.position.x, room.depth_for(self.box_id) + 20)
        dynamic = tuple(o for o in self.spatial.obstacles() if o.id != self.box_id)
        if not floor_point_clear(self.spatial.geometry, target, dynamic):
            return False
        try:
            self.spatial.call(target.x, target.depth)
        except ValueError:
            return False
        self.box_phase = "approach_floor"
        return True

    def advance(
        self, seconds: float, *, available: bool, idle_allowed: bool = True
    ) -> None:
        urgent = (
            min(self.cat.state.satiety, self.cat.state.hydration) <= 20
            or self.cat.state.energy <= 25
        )
        if not available or urgent or self.cat.state.sleeping:
            self.interrupt()
        if self.box_phase == "approach_floor" and self.spatial.idle_ready:
            try:
                self.spatial.box_hop(self.box_id, entering=True)
            except ValueError:
                self.box_phase = "idle"
                return
            self.box_phase = "approach"
        if self.box_phase == "cancel_entry" and self.spatial.idle_ready:
            self.box_phase = "exit"
        if self.box_phase == "exit_hop" and self.spatial.idle_ready:
            self.box_phase = "idle"
        if self.box_phase == "approach" and self.spatial.idle_ready:
            if not self._at_box_contact():
                self.box_phase = "idle"
                return
            self.box_phase = "occupied"
            self.episode = BodyEpisode(
                uuid4().hex,
                "box_play",
                ("box_reveal", "box_1", "box_2", "box_3", "box_hide"),
            )
        remaining = seconds
        while (episode := self.episode) is not None:
            profile = self.profiles[episode.profiles[episode.beat]]
            spent = min(remaining, max(0.0, profile.duration - episode.elapsed))
            elapsed = episode.elapsed + spent
            remaining -= spent
            if elapsed + 1e-8 >= profile.duration:
                if episode.beat + 1 < len(episode.profiles):
                    self.episode = replace(episode, beat=episode.beat + 1, elapsed=0)
                else:
                    self.episode = None
                    if self.box_phase == "occupied":
                        self.box_phase = "exit"
            else:
                self.episode = replace(episode, elapsed=elapsed)
            if remaining <= 1e-8:
                return
        if self.box_phase == "exit":
            self._exit_box()
            return
        if not available or not idle_allowed or urgent or not self.spatial.idle_ready:
            return
        elapsed = self.cat.state.lived_seconds
        if elapsed >= self.next_box:
            self.next_box = elapsed + self.cat.mind.rng.uniform(100, 160)
            self.enter_box()
        elif elapsed >= self.next_rest:
            # A walk to the box needs a valid route, not enough room to perform
            # a wide floor pose at the departure point beside the bed.
            if not self._floor_pose_fits():
                return
            self.next_rest = elapsed + self.cat.mind.rng.uniform(45, 80)
            if self.cat.state.affection < 65 and self.cat.state.energy > 45:
                self.trigger("belly_invitation", "dead", "tickle")
            elif self.cat.state.energy < 70:
                self.trigger("awake_low_rest", "dead_2", "rest_hold", "rest_recovery")
            elif self.cat.state.fun > 60:
                self.trigger("playful_flop", "dead_1", "flop_recovery")

    def _exit_box(self) -> None:
        if not self.spatial.idle_ready:
            return
        try:
            self.spatial.box_hop(self.box_id, entering=False)
        except ValueError:
            return  # Keep a pending safe exit when its landing becomes occupied.
        self.box_phase = "exit_hop"

    def presentation(self) -> dict[str, Any]:
        episode = self.episode
        profile = (
            self.profiles[episode.profiles[episode.beat]]
            if episode is not None
            else None
        )
        return {
            "profile": profile.id if profile is not None else None,
            "profile_elapsed": episode.elapsed if episode is not None else 0,
            "profile_id": f"{episode.id}:{episode.beat}"
            if episode is not None
            else None,
            "clip": profile.clip if profile is not None else None,
            "box": {
                "instance_id": self.box_id,
                "occupied": self.box_phase == "occupied",
                "transitioning": self.box_phase
                in ("approach", "cancel_entry", "exit_hop"),
            },
        }

    def export(self) -> dict[str, Any]:
        return {
            "version": 1,
            "next_rest": self.next_rest,
            "next_box": self.next_box,
            "box_phase": self.box_phase,
        }
