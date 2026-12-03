"""World-owned portrait movement and cancellable station choreography."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from typing import Any
from uuid import uuid4

from ..pet.balance import BALANCE
from ..pet.care_result import CareEffect, CareResult
from ..world.contracts import ObjectState
from ..world.portrait import PortraitObstacle, PortraitPoint, PortraitRoom
from ..world.portrait_motion import (
    PortraitMotion,
    escape_point,
    legacy_landing,
    motion_is_admitted,
    plan_box_motion,
    plan_legacy_hold_motion,
    plan_motion,
)
from ..world.portrait_navigation import (
    floor_point_clear,
    floor_route,
    floor_segment_clear,
)
from ..world.room import RoomPoint, RoomSpatialState
from ..world.state import WorldState


@dataclass(frozen=True, slots=True)
class StationEpisode:
    id: str
    station: str
    support: str
    action: str
    args: dict[str, Any]
    origin: str
    phase: str = "approach"
    elapsed: float = 0.0
    units: int = 0
    accepted: bool = True


class PortraitSession:
    """Move the canonical World location; rendering cannot claim arrival."""

    def __init__(
        self,
        world: WorldState,
        execute: Callable[[str, dict[str, Any]], Any],
        saved: dict[str, Any] | None = None,
    ) -> None:
        data = saved or {}
        if "motion_version" in data and data["motion_version"] != 1:
            raise ValueError("Unsupported portrait checkpoint version")
        self.world, self.execute = world, execute
        self.variant = str(data.get("variant", "perch"))
        self.geometry = PortraitRoom.load(self.variant)
        self.elevation = float(data.get("elevation", 0))
        self.support_id = str(data.get("support_id", "floor"))
        self.geometry.support(self.support_id)
        self.facing = int(data.get("facing", 1))
        self.generation = int(data.get("generation", 1))
        self.pending_variant: str | None = data.get("pending_variant")
        self.episode: StationEpisode | None = None
        self.route = tuple(PortraitPoint(**row) for row in data.get("route", []))
        self.motion: PortraitMotion | None = None
        self._presentation_generation: str | None = None
        self._presentation_visible = True
        self._motion_ready = False
        self._motion_presented = False
        self._motion_bypass = False
        self.motion_serial = int(data.get("motion_serial", 0))
        self.migration: dict[str, Any] | None = data.get("migration")
        raw_motion = data.get("motion")
        if raw_motion:
            self.motion = PortraitMotion.restore(raw_motion)
        raw_episode = data.get("episode")
        if raw_episode:
            self.episode = StationEpisode(**raw_episode)
        spatial = world.snapshot().room
        if spatial is None:
            point = self.geometry.support("floor").point
            self.world.locate_in_room(
                RoomSpatialState(
                    RoomPoint(point.x, point.depth),
                    layout_id=f"cat-portrait-{self.variant}",
                )
            )
        if len(self.route) > 512:
            raise ValueError("Invalid saved portrait route")
        if data and "motion_version" not in data and not raw_motion:
            self._prepare_legacy_recovery()
            if self.route and self.motion is None and self.episode is not None:
                self._begin_leg()
        self._validate_checkpoint()
        if self.motion is not None:
            if (
                not self.route
                or self.motion.target != self.route[0]
                or not motion_is_admitted(self.geometry, self.motion)
            ):
                raise ValueError("Saved motion is not an admitted portrait leg")
            if self.motion.recipe.startswith("box_"):
                self._validate_box_motion(self.motion)
            # World and motion are one atomic checkpoint; a disagreement must
            # never be repaired by silently teleporting the saved character.
            actual, expected = self.point, self.motion.position
            if any(
                abs(a - b) > 1e-6
                for a, b in zip(
                    (actual.x, actual.depth, actual.elevation),
                    (expected.x, expected.depth, expected.elevation),
                )
            ):
                raise ValueError("World and portrait motion checkpoint disagree")

    def _validate_checkpoint(self) -> None:
        episode = self.episode
        if episode is None and (self.route or self.motion is not None):
            raise ValueError("Portrait motion has no owning station episode")
        if self.route and self.motion is None:
            raise ValueError("Portrait route has no current motion checkpoint")
        if episode is not None:
            if episode.phase not in (
                "approach",
                "active",
                "reaction",
                "return",
                "blocked",
            ):
                raise ValueError("Unsupported station episode phase")
            if self.route and episode.phase not in ("approach", "return"):
                raise ValueError("Station phase cannot own an active route")
            if (
                episode.phase == "approach"
                and self.route
                and episode.action not in ("cancel", "call")
                and self.route[-1] != self.geometry.support(episode.support).point
            ):
                raise ValueError("Station approach ends at the wrong contact")
            if episode.phase in ("active", "reaction") and (
                self.support_id != episode.support
                or self.point != self.geometry.support(episode.support).point
            ):
                raise ValueError("Active station has no matching confirmed contact")
        if self.motion is not None and self.motion.recovery_mode is not None:
            expected = {
                "escape": "legacy_escape",
                "settle": "legacy_settle",
                "departure": "legacy_departure",
            }.get(self.motion.recovery_mode)
            if not self.migration or self.migration.get("phase") != expected:
                raise ValueError("Recovery motion has no matching migration owner")
        if self.recovery_required:
            if (
                episode is None
                or episode.phase != "blocked"
                or self.motion
                or self.route
            ):
                raise ValueError("Position recovery must preserve a blocked checkpoint")
            return
        if self.motion is None:
            support = self.geometry.support(self.support_id)
            if self.elevation > 0 and (
                support.point != self.point or not support.admitted
            ):
                raise ValueError("Stationary elevated cat has no admitted support")
            if self.elevation == 0 and not floor_point_clear(self.geometry, self.point):
                raise ValueError("Stationary cat is outside the admitted floor")

    @property
    def idle_ready(self) -> bool:
        return self.episode is None and not self.route and self.motion is None

    @property
    def resting_support(self) -> str | None:
        if self.route or self.motion is not None:
            return None
        support = self.geometry.support(self.support_id)
        if (support.point == self.point or self.elevation == 0) and (
            set(support.poses) & {"idle", "chilling", "lying", "dead_2", "sleeping"}
        ):
            return support.id
        return None

    def motion_snapshot(self) -> dict[str, Any] | None:
        if self.motion is None:
            return None
        motion = self.motion
        gated = self._presentation_generation is not None and not self._motion_bypass
        return {
            **motion.snapshot(),
            "episode_id": self.episode.id if self.episode else "",
            "generation": self._presentation_generation or "headless",
            "contact_object": (
                self.episode.args.get("contact_object") if self.episode else None
            ),
            "lifecycle": "planned"
            if gated and not self._motion_ready
            else "awaiting_settle"
            if gated and motion.elapsed >= motion.total_duration
            else "running",
        }

    def configure_presentation(self, generation: str) -> None:
        """A new foreground cannot replay an old visible-action intention."""
        if self._presentation_generation == generation:
            return
        self._presentation_generation = generation
        if self.motion is not None:
            self._motion_bypass = True
            self.cancel()

    def presentation_visibility(self, visible: bool) -> None:
        self._presentation_visible = visible
        if not visible and self.motion is not None:
            self._motion_bypass = True
            self.cancel()

    def receive_motion(
        self, kind: str, motion_id: str, episode_id: str, generation: str
    ) -> bool:
        motion, episode = self.motion, self.episode
        if (
            motion is None
            or episode is None
            or motion.id != motion_id
            or episode.id != episode_id
            or generation != self._presentation_generation
            or not self._presentation_visible
            or self._motion_bypass
        ):
            return False
        if kind == "motion_ready":
            self._motion_ready = True
            return True
        if not self._motion_ready or motion.elapsed < motion.total_duration - 1e-8:
            return False
        self._motion_presented = True
        return True

    def reserved_floor_points(self) -> tuple[PortraitPoint, ...]:
        """Protect actual contact and an already committed airborne landing."""
        points = [self.point] if self.elevation == 0 else []
        if (
            self.motion is not None
            and self.motion.kind == "jump"
            and self.motion.target.elevation == 0
            and self.motion.target not in points
        ):
            points.append(self.motion.target)
        return tuple(points)

    @property
    def recovery_required(self) -> bool:
        return bool(self.migration and self.migration["phase"] == "recovery_required")

    def recover_legacy(self) -> None:
        """An explicit user recovery only; never reset resources or rewards."""
        if not self.recovery_required:
            raise ValueError("Für diesen Spielstand ist keine Ortsrettung nötig.")
        candidates = [
            self.geometry.support("floor").point,
            *(
                PortraitPoint(x, depth)
                for x in (35, 85, 145)
                for depth in (30, 95, 105)
            ),
        ]
        target = next(
            (
                point
                for point in candidates
                if floor_point_clear(
                    self.geometry,
                    point,
                    self.obstacles(),
                )
            ),
            None,
        )
        if target is None:
            raise ValueError("Bitte zuerst eine freie Bodenfläche schaffen.")
        self._locate(target)
        self.support_id = "floor"
        self.motion, self.route, self.episode = None, (), None
        self.pending_variant = None
        self.migration = {"version": 1, "phase": "recovered"}
        self.generation += 1

    def _prepare_legacy_recovery(self) -> None:
        """Grandfather escape only; no removed niche becomes a new destination."""
        if self.elevation == 0:
            return
        current = next(
            (s for s in self.geometry.supports if s.point == self.point), None
        )
        if current is not None and current.admitted and not self.route:
            return
        previous = {
            "previous_route": [asdict(point) for point in self.route],
            "previous_episode": asdict(self.episode) if self.episode else None,
        }
        points: list[PortraitPoint] = []
        phase = "legacy_escape"
        contact = self.point
        if current is None:
            if not self.route or not legacy_landing(
                self.geometry,
                self.point,
                self.route[0],
            ):
                self._require_recovery(previous)
                return
            contact = self.route[0]
            points.append(contact)
            phase = "legacy_settle"
        occupant = next((s for s in self.geometry.supports if s.point == contact), None)
        if occupant is None:
            self._require_recovery(previous)
            return
        if not occupant.admitted:
            exterior = escape_point(self.geometry, occupant.id)
            ground = PortraitPoint(exterior.x, exterior.depth)
            path = floor_route(
                self.geometry,
                ground,
                self.geometry.support("floor").point,
                self.obstacles(),
            )
            if path is None:
                self._require_recovery(previous)
                return
            points.extend((exterior, *path))
        else:
            onward = self.geometry.return_to_floor(
                contact,
                dynamic_obstacles=self.obstacles(),
            )
            if onward is None:
                self._require_recovery(previous)
                return
            points.extend(onward.points[1:])
        self.migration = {"version": 1, "phase": phase, **previous}
        self.episode = StationEpisode(
            uuid4().hex, "migration", "floor", "cancel", {}, "floor"
        )
        self.route = tuple(points)
        self.pending_variant = None
        self._begin_leg()
        if self.episode is not None and self.episode.phase == "blocked":
            self._require_recovery(previous)

    def _require_recovery(self, previous: dict[str, Any]) -> None:
        self.migration = {
            **previous,
            "version": 1,
            "phase": "recovery_required",
            "reason": "unproved_legacy_motion",
        }
        self.motion, self.route = None, ()
        self.pending_variant = None
        self.episode = StationEpisode(
            uuid4().hex,
            "migration",
            "floor",
            "cancel",
            {},
            self.support_id,
            phase="blocked",
            accepted=False,
        )

    @property
    def point(self) -> PortraitPoint:
        room = self.world.snapshot().room
        assert room is not None
        return PortraitPoint(room.pet.x, room.pet.depth, self.elevation)

    def _locate(self, point: PortraitPoint) -> None:
        spatial = self.world.snapshot().room
        assert spatial is not None
        self.elevation = point.elevation
        if point.elevation == 0:
            self.support_id = next(
                (
                    support.id
                    for support in self.geometry.supports
                    if support.point == point
                ),
                "floor",
            )
        self.world.locate_in_room(
            replace(
                spatial,
                pet=RoomPoint(point.x, point.depth),
                layout_id=f"cat-portrait-{self.variant}",
                layout_revision=self.generation,
            )
        )

    def obstacles(self) -> tuple[PortraitObstacle, ...]:
        return self.dynamic_obstacles(self.world)

    @staticmethod
    def dynamic_obstacles(world: WorldState) -> tuple[PortraitObstacle, ...]:
        snapshot = world.snapshot()
        spatial = snapshot.room
        if spatial is None:
            return ()
        return tuple(
            PortraitObstacle(
                item.instance_id,
                item.position.x - max(2, item.footprint.left),
                spatial.depth_for(item.instance_id)
                - (8 if item.definition_id == "cat_box" else 2),
                item.position.x + max(2, item.footprint.right),
                spatial.depth_for(item.instance_id)
                + (8 if item.definition_id == "cat_box" else 2),
            )
            for item in snapshot.objects
            if item.state is ObjectState.RESTING
            and item.position is not None
            and item.definition_id != "toy_mouse"
        )

    @staticmethod
    def station_support(station: str) -> str:
        return {
            "food_bowl": "food",
            "water_bowl": "water",
            "rest_bed": "bed",
            "play_mouse": "toy",
            "mouse": "toy",
            "play_tree": "tree_play",
            "tree": "tree_play",
            "toy": "toy",
            "care_contact": "brush",
        }.get(station, station)

    def accessible(self, station: str) -> bool:
        if self.recovery_required:
            return False
        try:
            return (
                self.geometry.navigate(
                    self.point,
                    self.station_support(station),
                    dynamic_obstacles=self.obstacles(),
                )
                is not None
            )
        except ValueError:
            return False

    def start(
        self,
        station: str,
        action: str,
        args: dict[str, Any],
        *,
        support: str | None = None,
    ) -> str:
        if self.episode is not None or self.route:
            raise ValueError("Bitte zuerst die aktuelle Aktion beenden oder abbrechen.")
        target = support or self.station_support(station)
        target_support = self.geometry.support(target)
        if action == "chill" and not set(target_support.poses) & {
            "idle",
            "chilling",
            "lying",
            "dead_2",
        }:
            raise ValueError("Auf diesem Platz kann die Katze nicht sicher ruhen.")
        if action in ("sleep", "auto_sleep") and not target_support.fits("sleeping"):
            raise ValueError("Dieser Platz ist kein sicherer Schlafplatz.")
        path = self.geometry.navigate(
            self.point,
            target,
            dynamic_obstacles=self.obstacles(),
        )
        if path is None:
            raise ValueError("Dieser Platz ist gerade nicht sicher erreichbar.")
        identity = uuid4().hex
        self.episode = StationEpisode(
            identity,
            station,
            target,
            action,
            dict(args),
            self.support_id,
        )
        self.route = path.points[1:]
        self.generation += 1
        self._begin_leg()
        return identity

    def call(self, x: float, depth: float, *, contact_object: str | None = None) -> str:
        if self.episode is not None or self.route:
            raise ValueError("Bitte die laufende Bewegung zuerst abbrechen.")
        target = PortraitPoint(x, depth)
        if self.elevation:
            descent = self.geometry.return_to_floor(
                self.point,
                dynamic_obstacles=self.obstacles(),
            )
            if descent is None:
                raise ValueError("Kein sicherer Abstieg verfügbar.")
            prefix = descent.points
        else:
            prefix = (self.point,)
        obstacles = self.obstacles()
        if contact_object is not None:
            item = self.world.get(contact_object)
            room = self.world.snapshot().room
            if (
                item.definition_id != "cat_box"
                or item.state != ObjectState.RESTING
                or item.position is None
                or room is None
                or abs(item.position.x - target.x) > 25
                or abs(room.depth_for(contact_object) - target.depth) > 25
            ):
                raise ValueError("Dieser Karton ist nicht als Kontakt verfügbar.")
            obstacles = tuple(o for o in obstacles if o.id != contact_object)
        path = floor_route(self.geometry, prefix[-1], target, obstacles)
        if path is None:
            raise ValueError("Dort ist kein freier Laufweg.")
        identity = uuid4().hex
        self.episode = StationEpisode(
            identity,
            "floor",
            "floor",
            "call",
            {"contact_object": contact_object} if contact_object else {},
            self.support_id,
        )
        self.route = (*prefix[1:], *path[1:])
        self.generation += 1
        self._begin_leg()
        return identity

    def _validate_box_motion(self, motion: PortraitMotion) -> None:
        if self.episode is None:
            raise ValueError("Box motion requires an owning episode")
        identity = self.episode.args.get("contact_object")
        item = self.world.get(str(identity))
        room = self.world.snapshot().room
        inside = motion.target if motion.recipe == "box_enter" else motion.source
        if (
            item.definition_id != "cat_box"
            or item.state != ObjectState.RESTING
            or item.position is None
            or room is None
            or abs(item.position.x - inside.x) > 0.01
            or abs(room.depth_for(item.instance_id) - inside.depth) > 0.01
        ):
            raise ValueError("Box motion no longer matches the same physical box")

    def box_hop(self, instance: str, *, entering: bool) -> str:
        if not self.idle_ready or self.elevation:
            raise ValueError("Der Karton braucht zuerst einen sicheren Stand.")
        item = self.world.get(instance)
        room = self.world.snapshot().room
        if item.position is None or room is None or item.definition_id != "cat_box":
            raise ValueError("Dieser Karton ist nicht verfügbar.")
        inside = PortraitPoint(item.position.x, room.depth_for(instance))
        outside = PortraitPoint(inside.x, inside.depth + 20)
        source, target = (outside, inside) if entering else (inside, outside)
        if self.point != source:
            raise ValueError("Die Katze steht nicht am geprüften Kartonkontakt.")
        obstacles = tuple(o for o in self.obstacles() if o.id != instance)
        if not floor_point_clear(self.geometry, outside, obstacles):
            raise ValueError("Vor dem Karton ist keine freie Landefläche.")
        identity = uuid4().hex
        motion = plan_box_motion(
            self.geometry, source, target, identity, entering=entering
        )
        if not motion_is_admitted(self.geometry, motion):
            raise ValueError("Dieser Kartonsprung ist nicht sicher zugelassen.")
        self.episode = StationEpisode(
            identity, "floor", "floor", "call", {"contact_object": instance}, "floor"
        )
        self.route, self.motion = (target,), motion
        self._motion_ready = self._motion_presented = False
        self._motion_bypass = not self._presentation_visible
        self.generation += 1
        return identity

    def redirect_floor(self, x: float, depth: float) -> str:
        """Retarget supported pursuit without canceling its existing play budget."""
        if self.elevation or (
            self.episode is not None and self.episode.action != "call"
        ):
            raise ValueError("Die Katze braucht zuerst einen sicheren Stand.")
        if self.motion is not None and self.motion.kind != "walk":
            raise ValueError("Ein Sprung kann nicht im Flug umgelenkt werden.")
        target = PortraitPoint(x, depth)
        if floor_route(self.geometry, self.point, target, self.obstacles()) is None:
            raise ValueError("Dort ist kein freier Laufweg.")
        self.episode = None
        self.route, self.motion = (), None
        return self.call(x, depth)

    def change_variant(self, variant: str) -> None:
        PortraitRoom.load(variant)
        if variant == self.variant:
            return
        if self.episode is not None or self.route:
            raise ValueError("Bitte den laufenden Ablauf zuerst beenden.")
        if self.elevation > 0:
            self.start("floor", "variant", {"variant": variant})
            self.pending_variant = variant
        else:
            self._replace_variant(variant)

    def _replace_variant(self, variant: str) -> None:
        candidate = PortraitRoom.load(variant)
        path = floor_route(
            candidate, self.point, candidate.support("floor").point, self.obstacles()
        )
        if path is None:
            raise ValueError("Die Möbelvariante würde den aktuellen Platz blockieren.")
        self.geometry, self.variant = candidate, variant
        self.pending_variant = None
        self.generation += 1
        self._locate(self.point)

    def cancel(self) -> None:
        if self.recovery_required:
            return
        if self.migration is not None and self.migration["phase"] in (
            "legacy_escape",
            "legacy_settle",
            "legacy_departure",
        ):
            return  # Recovery already has no pending gameplay effect to abort.
        if self.episode is None:
            return
        self.execute("cancel_play", {})
        self.pending_variant = None
        # An active admitted elevated leg finishes before the checked descent.
        if self.motion is not None and self.motion.kind == "jump":
            if self.motion.recipe.startswith("box_"):
                # The box coordinator owns the subsequent checked exit.
                self.route = self.route[:1]
                return
            self.episode = replace(self.episode, action="cancel", phase="approach")
            self.route = self.route[:1]
            return
        support = self.geometry.support(self.support_id)
        if not set(support.poses) & {"idle", "chilling", "lying", "sleeping"}:
            self._depart(replace(self.episode, action="cancel"))
            return
        self.route = ()
        self.motion = None
        self.episode = None
        self.pending_variant = None
        self.generation += 1

    def advance(self, seconds: float) -> None:
        duration = max(0.0, min(seconds, 1.0))
        episode = self.episode
        if episode is None or episode.phase == "blocked":
            return
        if self.route and not self._advance_route(duration):
            return
        episode = self.episode
        assert episode is not None
        if episode.phase == "return":
            self.episode = None
            if self.migration is not None and self.migration["phase"] in (
                "legacy_escape",
                "legacy_settle",
                "legacy_departure",
            ):
                self.migration = {"version": 1, "phase": "complete"}
            return
        if episode.action == "cancel":
            self._depart(episode)
            return
        if episode.phase == "approach":
            self.support_id = episode.support
            if episode.action == "variant":
                self.episode = None
                try:
                    self._replace_variant(str(episode.args["variant"]))
                except ValueError:
                    self.episode = episode
                    self._block("variant_blocked")
                return
            if episode.action in ("call", "chill"):
                self.episode = None
                return
            args = {**episode.args, "episode_id": episode.id}
            result = self.execute(episode.action, args)
            accepted = self._accepted(result)
            self.episode = replace(
                episode, phase="active", elapsed=0, accepted=accepted
            )
            if episode.action == "physical_play" and not accepted:
                self._depart(self.episode)
            return
        elapsed = episode.elapsed + duration
        if (
            episode.action == "groom"
            and episode.accepted
            and episode.phase == "active"
            and elapsed >= 1.2
        ):
            self.episode = replace(episode, phase="reaction", elapsed=0)
            return
        if episode.action == "physical_play":
            # Only an actually visible presentation may report a completed unit.
            self.episode = replace(episode, elapsed=elapsed)
            return
        if elapsed >= 1.2:
            if episode.action in ("sleep", "auto_sleep"):
                self.episode = None
            else:
                self._depart(episode)
            return
        self.episode = replace(episode, elapsed=elapsed)

    def _depart(self, episode: StationEpisode) -> None:
        path = self.geometry.navigate(
            self.point,
            episode.origin,
            dynamic_obstacles=self.obstacles(),
        ) or self.geometry.return_to_floor(
            self.point, dynamic_obstacles=self.obstacles()
        )
        if path is None:
            self.episode = episode
            self._block("return_blocked")
            return
        self.route = path.points[1:]
        self.episode = replace(episode, phase="return")
        self._begin_leg()

    def _begin_leg(self) -> None:
        while self.route and self.route[0] == self.point:
            self.route = self.route[1:]
        if not self.route:
            self.motion = None
            return
        self.motion_serial += 1
        motion = plan_motion(
            self.geometry,
            self.point,
            self.route[0],
            f"{self.generation}:{self.motion_serial}",
            self.facing,
        )
        if self.migration and self.migration["phase"] in (
            "legacy_escape",
            "legacy_settle",
            "legacy_departure",
        ):
            if self.migration["phase"] == "legacy_settle":
                motion = plan_legacy_hold_motion(
                    self.geometry,
                    self.point,
                    self.route[0],
                    motion.id,
                    "settle",
                )
            elif self.point.elevation > 0:
                support = next(
                    (s for s in self.geometry.supports if s.point == self.point), None
                )
                if support is not None and not support.admitted:
                    motion = plan_legacy_hold_motion(
                        self.geometry,
                        self.point,
                        self.route[0],
                        motion.id,
                        "escape",
                    )
                elif support is None:
                    motion = replace(
                        motion,
                        recovery_mode="departure",
                        hold_pose="dead_2",
                        hold_frame=4,
                    )
        if not motion_is_admitted(self.geometry, motion):
            if self.migration is not None and self.migration["phase"] in (
                "legacy_escape",
                "legacy_settle",
                "legacy_departure",
            ):
                self._require_recovery(self.migration)
                return
            self._block("unsafe_transition")
            return
        self.motion = motion
        self._motion_ready = self._motion_presented = False
        self._motion_bypass = not self._presentation_visible
        self.facing = motion.facing

    def _advance_route(self, duration: float) -> bool:
        remaining = duration
        while self.route:
            if self.motion is None:
                self._begin_leg()
            motion = self.motion
            if motion is None:
                return False
            if motion.recipe.startswith("box_"):
                self._validate_box_motion(motion)
            gated = (
                self._presentation_generation is not None and not self._motion_bypass
            )
            if gated and not self._motion_ready:
                return False
            obstacles = self.obstacles()
            if self.episode is not None:
                contact = self.episode.args.get("contact_object")
                if contact is not None:
                    obstacles = tuple(o for o in obstacles if o.id != contact)
            if (
                motion.kind == "walk"
                and motion.recovery_mode is None
                and not floor_segment_clear(
                    self.geometry,
                    self.point,
                    motion.target,
                    obstacles,
                )
            ):
                self._block("route_blocked")
                return False
            spent = min(remaining, max(0, motion.total_duration - motion.elapsed))
            self.motion = replace(motion, elapsed=motion.elapsed + spent)
            self.facing = int(self.motion.snapshot()["facing"])
            self._locate(self.motion.position)
            remaining -= spent
            if self.motion.elapsed < motion.total_duration - 1e-8:
                return False
            if gated and not self._motion_presented:
                return False
            # Arrival includes all six landing frames, never just a rendered
            # contact frame. The station effect is evaluated only afterwards.
            self._locate(motion.target)
            if motion.target_support is not None:
                self.support_id = motion.target_support
            if self.migration is not None:
                if motion.recovery_mode == "settle":
                    self.migration = {**self.migration, "phase": "legacy_escape"}
                elif motion.recovery_mode == "escape":
                    self.migration = {**self.migration, "phase": "legacy_departure"}
            self.route = self.route[1:]
            self.motion = None
            if motion.recipe_version == 1 and self.route and self.migration is None:
                self._replan_legacy_tail(self.route[-1])
            self._begin_leg()
            if remaining <= 1e-8:
                break
        return not self.route

    def _replan_legacy_tail(self, target: PortraitPoint) -> None:
        """Finish the saved leg once, then replace old unsupported stacked links."""
        episode = self.episode
        if episode is None:
            raise ValueError("An interrupted route needs its owning episode")
        if episode.action == "call" and target.elevation == 0:
            descent = self.geometry.return_to_floor(
                self.point, dynamic_obstacles=self.obstacles()
            )
            if descent is None:
                self._block("legacy_return_blocked")
                return
            floor = floor_route(
                self.geometry, descent.points[-1], target, self.obstacles()
            )
            if floor is None:
                self._block("legacy_return_blocked")
                return
            self.route = (*descent.points[1:], *floor[1:])
            return
        destination = episode.origin if episode.phase == "return" else episode.support
        path = self.geometry.navigate(
            self.point, destination, dynamic_obstacles=self.obstacles()
        )
        if path is None:
            self._block("legacy_return_blocked")
            return
        self.route = path.points[1:]

    def physical_presentation(self) -> dict[str, Any] | None:
        episode = self.episode
        if (
            episode is None
            or self.route
            or episode.phase != "active"
            or episode.action != "physical_play"
            or not episode.accepted
        ):
            return None
        unit = episode.units + 1
        return {
            "id": f"{episode.id}:{unit}",
            "episode_id": episode.id,
            "unit": unit,
            "duration": BALANCE.number("stations", "play_unit_seconds"),
            "maximum_units": BALANCE.integer("stations", "play_maximum_units"),
            "elapsed": episode.elapsed,
        }

    def complete_play_unit(self, episode_id: str, unit: int) -> Any:
        episode = self.episode
        if (
            episode is None
            or episode.id != episode_id
            or episode.action != "physical_play"
            or episode.phase != "active"
            or self.route
            or unit != episode.units + 1
            or episode.elapsed < BALANCE.number("stations", "play_unit_seconds")
        ):
            raise ValueError("Diese sichtbare Spielphase ist noch nicht abgeschlossen.")
        result = self.execute("play_unit", {"episode_id": episode.id, "unit": unit})
        episode = replace(episode, units=unit, elapsed=0)
        if unit >= BALANCE.integer("stations", "play_maximum_units"):
            self._depart(episode)
        else:
            self.episode = episode
        return result

    @staticmethod
    def admitted_landing(
        geometry: PortraitRoom, point: PortraitPoint, target: PortraitPoint
    ) -> bool:
        """A saved airborne leg may finish only on its existing approved edge."""
        return legacy_landing(geometry, point, target)

    @staticmethod
    def _accepted(result: Any) -> bool:
        actual = getattr(result, "result", result)
        if isinstance(actual, CareResult):
            return (
                actual.food_consumed
                or actual.affection_accepted
                or actual.effect
                in (
                    CareEffect.WATER_CONSUMED,
                    CareEffect.GROOMED,
                    CareEffect.SLEEP_STARTED,
                    CareEffect.SLEEP_ENDED,
                    CareEffect.CONVERSATION,
                )
            )
        if isinstance(actual, dict) and "accepted" in actual:
            return actual["accepted"] is True
        return actual is not False

    def _block(self, reason: str) -> None:
        self.route = ()
        self.motion = None
        self.pending_variant = None
        self.execute("cancel_play", {})
        if self.episode is not None:
            self.episode = replace(
                self.episode,
                phase="blocked",
                accepted=False,
                args={**self.episode.args, "blocked_reason": reason},
            )
        self.generation += 1

    def export(self) -> dict[str, Any]:
        return {
            "variant": self.variant,
            "elevation": self.elevation,
            "support_id": self.support_id,
            "facing": self.facing,
            "generation": self.generation,
            "pending_variant": self.pending_variant,
            "route": [asdict(point) for point in self.route],
            "motion_serial": self.motion_serial,
            "motion": self.motion.export() if self.motion else None,
            "motion_version": 1,
            "migration": deepcopy(self.migration),
            "episode": asdict(self.episode) if self.episode else None,
        }

    def snapshot(self) -> dict[str, Any]:
        episode = self.episode
        return {
            "x": self.point.x,
            "depth": self.point.depth,
            "elevation": self.elevation,
            "support_id": self.support_id,
            "variant": self.variant,
            "moving": bool(self.route),
            "route": [asdict(point) for point in self.route],
            "station": episode.station if episode else None,
            "activity": episode.action if episode else None,
            "phase": episode.phase if episode else None,
            "accepted": episode.accepted if episode else False,
            "blocked_reason": episode.args.get("blocked_reason") if episode else None,
            "episode_id": episode.id if episode else None,
            "geometry_revision": self.generation,
            "facing": self.facing,
            "motion": self.motion_snapshot(),
            "migration": deepcopy(self.migration),
            "supports": [
                {
                    "id": support.id,
                    "label": {
                        "floor": "Boden",
                        "bed": "Bett",
                        "food": "Futternapf",
                        "water": "Wassernapf",
                        "toy": "Spielmaus",
                        "brush": "Bürstenplatz",
                        "tree_entry": "Vor dem Kratzbaum",
                        "tree_base": "Untere Ebene",
                        "tree_lower": "Untere Liegefläche",
                        "tree_middle": "Mittlere Liegefläche",
                        "tree_top": "Oberer Chillplatz",
                        "tree_step": "Treppe",
                    }.get(support.id, "Liegefläche"),
                    "station_id": support.station_id,
                    "allowed_poses": list(support.poses),
                    "available": self.accessible(support.id),
                    "unavailable_reason": support.unavailable_reason,
                }
                for support in self.geometry.supports
            ],
        }
