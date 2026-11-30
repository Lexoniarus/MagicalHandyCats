"""World-owned portrait movement and cancellable station choreography."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from typing import Any
from uuid import uuid4

from ..pet.balance import BALANCE
from ..pet.care_result import CareEffect, CareResult
from ..world.contracts import ObjectState
from ..world.portrait import PortraitObstacle, PortraitPoint, PortraitRoom
from ..world.portrait_navigation import floor_route, floor_segment_clear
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
                spatial.depth_for(item.instance_id) - 2,
                item.position.x + max(2, item.footprint.right),
                spatial.depth_for(item.instance_id) + 2,
            )
            for item in snapshot.objects
            if item.state is ObjectState.RESTING and item.position is not None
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
        return identity

    def call(self, x: float, depth: float) -> str:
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
        path = floor_route(self.geometry, prefix[-1], target, self.obstacles())
        if path is None:
            raise ValueError("Dort ist kein freier Laufweg.")
        identity = uuid4().hex
        self.episode = StationEpisode(
            identity, "floor", "floor", "call", {}, self.support_id
        )
        self.route = (*prefix[1:], *path[1:])
        self.generation += 1
        return identity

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
        if self.episode is None:
            return
        self.execute("cancel_play", {})
        self.pending_variant = None
        # An active admitted elevated leg finishes before the checked descent.
        if self.elevation > 0 and self.route:
            self.episode = replace(self.episode, action="cancel", phase="approach")
            self.route = self.route[:1]
            return
        support = self.geometry.support(self.support_id)
        if not set(support.poses) & {"idle", "chilling", "lying", "sleeping"}:
            self._depart(replace(self.episode, action="cancel"))
            return
        self.route = ()
        self.episode = None
        self.pending_variant = None
        self.generation += 1

    def advance(self, seconds: float) -> None:
        duration = max(0.0, min(seconds, 1.0))
        episode = self.episode
        if episode is None or episode.phase == "blocked":
            return
        if self.route:
            budget = duration * 32.0
            while self.route and budget > 0:
                start, target = self.point, self.route[0]
                if (
                    start.elevation == 0
                    and target.elevation == 0
                    and not floor_segment_clear(
                        self.geometry, start, target, self.obstacles()
                    )
                ):
                    self._block("route_blocked")
                    return
                distance = math.sqrt(
                    (target.x - start.x) ** 2
                    + (target.depth - start.depth) ** 2
                    + (target.elevation - start.elevation) ** 2
                )
                fraction = min(1.0, budget / distance) if distance else 1.0
                self.facing = -1 if target.x < start.x else 1
                self._locate(
                    PortraitPoint(
                        start.x + (target.x - start.x) * fraction,
                        start.depth + (target.depth - start.depth) * fraction,
                        start.elevation
                        + (target.elevation - start.elevation) * fraction,
                    )
                )
                budget -= distance
                if fraction < 1:
                    break
                self.route = self.route[1:]
                for support in self.geometry.supports:
                    if support.point == target:
                        self.support_id = support.id
            if self.route:
                return
        episode = self.episode
        assert episode is not None
        if episode.phase == "return":
            self.episode = None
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
            if episode.action == "sleep":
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
        segments = [
            (geometry.support(a).point, geometry.support(b).point)
            for a, b in geometry.edges
        ]
        segments += [
            (support.approach, support.point)
            for support in geometry.supports
            if support.station_id == "bed"
        ]
        for first, second in segments:
            if target not in (first, second):
                continue
            vector = (
                second.x - first.x,
                second.depth - first.depth,
                second.elevation - first.elevation,
            )
            offset = (
                point.x - first.x,
                point.depth - first.depth,
                point.elevation - first.elevation,
            )
            length = sum(value * value for value in vector)
            if not length:
                continue
            fraction = sum(a * b for a, b in zip(vector, offset)) / length
            if (
                -1e-7 <= fraction <= 1 + 1e-7
                and sum((a - fraction * b) ** 2 for a, b in zip(offset, vector))
                <= 1e-10
            ):
                return True
        return False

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
                }
                for support in self.geometry.supports
            ],
        }
