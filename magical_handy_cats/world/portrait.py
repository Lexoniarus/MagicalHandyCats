"""Fixed portrait support geometry; distinct from radial-room navigation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class PortraitPoint:
    x: float
    depth: float
    elevation: float = 0.0

    def __post_init__(self) -> None:
        if any(not math.isfinite(v) for v in (self.x, self.depth, self.elevation)):
            raise ValueError("Portrait coordinates must be finite")
        if self.elevation < 0:
            raise ValueError("Elevation must not be negative")


@dataclass(frozen=True, slots=True)
class PortraitObstacle:
    id: str
    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        values = (self.left, self.top, self.right, self.bottom)
        if (not self.id or any(not math.isfinite(v) for v in values)
                or self.left >= self.right or self.top >= self.bottom):
            raise ValueError("Invalid portrait obstacle")

    def inflated(self, x_radius: float, depth_radius: float) -> PortraitObstacle:
        return PortraitObstacle(
            self.id, self.left - x_radius, self.top - depth_radius,
            self.right + x_radius, self.bottom + depth_radius,
        )

    def contains(self, point: PortraitPoint, *, strict: bool = False) -> bool:
        if strict:
            return (self.left < point.x < self.right
                    and self.top < point.depth < self.bottom)
        return (self.left <= point.x <= self.right
                and self.top <= point.depth <= self.bottom)


@dataclass(frozen=True, slots=True)
class PortraitSupport:
    id: str
    station_id: str
    point: PortraitPoint
    half_width: float
    half_depth: float
    clearance: float
    poses: tuple[str, ...]
    approach: PortraitPoint
    occlusion: str = "depth"
    admitted: bool = True
    unavailable_reason: str | None = None

    def fits(self, pose: str) -> bool:
        return pose in self.poses


@dataclass(frozen=True, slots=True)
class PortraitRoute:
    points: tuple[PortraitPoint, ...]
    destination_support: str


@dataclass(frozen=True, slots=True)
class PortraitVolume:
    id: str
    left: float
    right: float
    back: float
    front: float
    bottom: float
    top: float


@dataclass(frozen=True, slots=True)
class PortraitRoom:
    """Immutable measured layout; callers retain ownership of movement/time."""

    variant: str
    supports: tuple[PortraitSupport, ...]
    obstacles: tuple[PortraitObstacle, ...]
    edges: tuple[tuple[str, str], ...]
    legacy_edges: tuple[tuple[str, str], ...] = ()
    posts: tuple[PortraitVolume, ...] = ()
    width: float = 180.0
    depth: float = 132.0
    floor_top: float = 188.0
    cat_radius: float = 8.0
    cat_depth_radius: float = 3.0

    @classmethod
    def load(cls, variant: str = "perch") -> PortraitRoom:
        path = Path(__file__).resolve().parents[1] / "data/portrait_room.json"
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if variant not in data["variants"]:
            raise ValueError("Unknown portrait furniture variant")
        selected = data["variants"][variant]
        rows = data["supports"] + selected["supports"]
        supports = tuple(PortraitSupport(
            row["id"], row["station"], PortraitPoint(*row["point"]),
            row["halfWidth"], row["halfDepth"], row["clearance"],
            tuple(row["poses"]), PortraitPoint(*row["approach"]),
            row.get("occlusion", "depth"),
            row.get("admitted", True), row.get("unavailableReason"),
        ) for row in rows)
        obstacles = tuple(PortraitObstacle(row[0], *row[1:]) for row in (
            data["obstacles"] + selected["obstacles"]
        ))
        edges = tuple((row[0], row[1]) for row in selected["edges"])
        legacy_edges = tuple((row[0], row[1])
                             for row in selected.get("legacyEdges", []))
        posts = tuple(PortraitVolume(row[0], *row[1:])
                      for row in selected.get("posts", []))
        room = cls(variant, supports, obstacles, edges, legacy_edges, posts)
        if len({s.id for s in supports}) != len(supports):
            raise ValueError("Duplicate portrait support")
        for first, second in edges:
            room.support(first)
            room.support(second)
        return room

    def project(self, point: PortraitPoint) -> tuple[float, float]:
        return point.x, self.floor_top + point.depth - point.elevation

    def support(self, identity: str) -> PortraitSupport:
        for support in self.supports:
            if support.id == identity:
                return support
        raise ValueError(f"Unknown portrait support: {identity}")

    def navigate(
        self, start: PortraitPoint, destination_support: str, *,
        dynamic_obstacles: tuple[PortraitObstacle, ...] = (),
    ) -> PortraitRoute | None:
        from .portrait_navigation import navigate_portrait

        return navigate_portrait(self, start, destination_support, dynamic_obstacles)

    def return_to_floor(
        self, start: PortraitPoint, *,
        dynamic_obstacles: tuple[PortraitObstacle, ...] = (),
    ) -> PortraitRoute | None:
        return self.navigate(start, "floor", dynamic_obstacles=dynamic_obstacles)

    def safe_interruption(
        self, point: PortraitPoint, last_support_id: str, *,
        dynamic_obstacles: tuple[PortraitObstacle, ...] = (),
    ) -> PortraitPoint:
        """An airborne cancellation settles at a reachable known support.

        The owner must finish the active leg to this contact rather than teleport
        the renderer. Variant switches should occur only after returning to floor.
        """
        from .portrait_navigation import floor_point_clear

        if point.elevation == 0 and floor_point_clear(
            self, point, dynamic_obstacles,
        ):
            return point
        support = self.support(last_support_id)
        if support.point.elevation > 0:
            return support.point
        if floor_point_clear(self, support.point, dynamic_obstacles):
            return support.point
        for candidate in self.supports:
            if candidate.point.elevation == 0 and floor_point_clear(
                self, candidate.point, dynamic_obstacles,
            ):
                return candidate.point
        raise ValueError("No safe interruption support is available")
