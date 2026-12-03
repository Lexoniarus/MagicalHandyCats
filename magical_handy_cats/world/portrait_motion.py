"""Measured, reversible portrait motion with one backend-owned playback clock.

Jump source pixels retain their 64-pixel pivot and authored vertical bob. The
root follows a directed continuous recipe outside measured furniture volumes.
Legacy corridor checkpoints remain readable only to finish a committed safe leg.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace
from typing import Any

from .portrait import PortraitPoint, PortraitRoom

FRAME_SECONDS = 0.09
PREPARE_SECONDS = FRAME_SECONDS
FLIGHT_SECONDS = 6 * FRAME_SECONDS
LANDING_SECONDS = 4 * FRAME_SECONDS
JUMP_SECONDS = PREPARE_SECONDS + FLIGHT_SECONDS + LANDING_SECONDS
WALK_SPEED = 32.0
# Native Jump.png opaque bounds in each unchanged 64-by-64 source cell.
JUMP_BOUNDS = (
    (6, 22, 57, 57), (6, 17, 57, 52), (6, 12, 57, 47),
    (6, 17, 57, 52), (6, 22, 57, 57), (6, 29, 56, 63),
    (13, 31, 55, 64), (13, 32, 55, 64), (13, 34, 55, 64),
    (13, 32, 55, 64), (11, 29, 56, 62), (7, 25, 57, 59),
)
CAT_SCALE = 0.7
_EPSILON = 1e-7


def _interpolate(first: PortraitPoint, last: PortraitPoint, ratio: float
                 ) -> PortraitPoint:
    return PortraitPoint(
        first.x + (last.x - first.x) * ratio,
        first.depth + (last.depth - first.depth) * ratio,
        max(0.0, first.elevation + (last.elevation - first.elevation) * ratio),
    )


@dataclass(frozen=True, slots=True)
class MotionSample:
    progress: float
    point: PortraitPoint

    def snapshot(self) -> dict[str, float]:
        return {"progress": self.progress, **asdict(self.point)}


def sample_position(samples: tuple[MotionSample, ...], progress: float
                    ) -> PortraitPoint:
    progress = min(1.0, max(0.0, progress))
    for first, last in zip(samples, samples[1:]):
        if progress <= last.progress:
            return _interpolate(first.point, last.point,
                                (progress - first.progress)
                                / (last.progress - first.progress))
    return samples[-1].point


def _corridor_samples(room: PortraitRoom, start: PortraitPoint,
                      target: PortraitPoint) -> tuple[MotionSample, ...]:
    """Leave the shelf horizontally before changing height outside its slabs."""
    tree = [support for support in room.supports
            if support.station_id == "tree" and support.point.elevation > 0]
    waypoints: tuple[MotionSample, ...]
    if any(start == support.point or target == support.point for support in tree):
        corridor = max(s.point.x + s.half_width for s in tree) + 20.2
        waypoints = (
            MotionSample(0, start),
            MotionSample(.25, PortraitPoint(corridor, start.depth, start.elevation)),
            MotionSample(.75, PortraitPoint(corridor, target.depth, target.elevation)),
            MotionSample(1, target),
        )
    else:
        waypoints = (MotionSample(0, start), MotionSample(1, target))
    # Both owners interpolate these exact same samples. Boundaries and all clip
    # frame changes are represented; the frontend never constructs a shortcut.
    divisions = sorted({*(index / 48 for index in range(49)), .25, .75})
    return tuple(MotionSample(value, sample_position(waypoints, value))
                 for value in divisions)


def _jump_samples(room: PortraitRoom, start: PortraitPoint,
                  target: PortraitPoint) -> tuple[MotionSample, ...]:
    """Directed, monotone recipes; existing sprite bob stays in original pixels."""
    source = next((s for s in room.supports if s.point == start), None)
    destination = next((s for s in room.supports if s.point == target), None)
    rising = target.elevation > start.elevation
    support = destination if rising else source
    identity = support.id if support is not None else ""
    heights = {
        ("perch", "tree_top"): 50.0,
        ("stairs", "tree_lower"): 18.0,
        ("stairs", "tree_top"): 24.0,
        ("stairs", "tree_step"): 8.0,
    }
    height = heights.get((room.variant, identity), 8.0)
    # Descent is outward movement with its apex at launch. An exponential
    # horizontal profile clears the original slab before gravity lowers the root.
    departure = {("perch", "tree_top"): 3.0,
                 ("stairs", "tree_lower"): 2.0}.get((room.variant, identity), 0.0)
    samples: list[MotionSample] = []
    for index in range(97):
        progress = index / 96
        horizontal = progress
        if not rising and departure:
            horizontal = ((1 - math.exp(-departure * progress))
                          / (1 - math.exp(-departure)))
        elevation = (
            start.elevation + (target.elevation - start.elevation) * progress
            + 4 * height * progress * (1 - progress)
            if rising else
            start.elevation + (target.elevation - start.elevation) * progress ** 2
        )
        samples.append(MotionSample(progress, PortraitPoint(
            start.x + (target.x - start.x) * horizontal,
            start.depth + (target.depth - start.depth) * horizontal,
            max(0.0, elevation),
        )))
    return tuple(samples)


def hold_pose(room: PortraitRoom, identity: str | None) -> str:
    if identity is None:
        return "idle"
    poses = room.support(identity).poses
    if "idle" in poses:
        return "idle"
    if "chilling" in poses:
        return "chilling"
    if "lying" in poses or "dead_2" in poses:
        return "dead_2"
    return "idle"


@dataclass(frozen=True, slots=True)
class PortraitMotion:
    """An admitted leg, persisted together with the World and station episode."""

    id: str
    kind: str
    source: PortraitPoint
    target: PortraitPoint
    samples: tuple[MotionSample, ...]
    source_support: str | None
    target_support: str | None
    facing: int
    hold_pose: str
    elapsed: float = 0.0
    recovery_mode: str | None = None
    hold_frame: int | None = None
    recipe_version: int = 2
    recipe: str = "support"

    @property
    def total_duration(self) -> float:
        if self.kind == "jump":
            return PREPARE_SECONDS + FLIGHT_SECONDS + self.landing_duration
        return math.dist((self.source.x, self.source.depth, self.source.elevation),
                         (self.target.x, self.target.depth, self.target.elevation)
                         ) / WALK_SPEED

    @property
    def landing_duration(self) -> float:
        return (6 if self.recipe_version == 1 else 4) * FRAME_SECONDS

    @property
    def phase(self) -> tuple[str, float, float, int | None, int | None]:
        if self.kind == "walk":
            return "walk", self.elapsed, self.total_duration, None, None
        if self.elapsed < PREPARE_SECONDS - _EPSILON:
            return "prepare", self.elapsed, PREPARE_SECONDS, None, None
        if self.elapsed < PREPARE_SECONDS + FLIGHT_SECONDS - _EPSILON:
            return ("flight", self.elapsed - PREPARE_SECONDS, FLIGHT_SECONDS, 0, 5)
        return ("landing", self.elapsed - PREPARE_SECONDS - FLIGHT_SECONDS,
                self.landing_duration, 6, 11 if self.recipe_version == 1 else 9)

    @property
    def position(self) -> PortraitPoint:
        phase, elapsed, duration, _first, _last = self.phase
        if phase == "prepare":
            return self.source
        if phase == "landing":
            return self.target
        return sample_position(self.samples, elapsed / duration if duration else 1)

    def facing_at(self, progress: float) -> int:
        if self.recipe_version >= 2:
            return self.facing
        facing = self.facing
        for first, last in zip(self.samples, self.samples[1:]):
            if first.progress > progress + _EPSILON:
                break
            delta = last.point.x - first.point.x
            if abs(delta) > _EPSILON:
                facing = -1 if delta < 0 else 1
        return facing

    def snapshot(self) -> dict[str, Any]:
        phase, elapsed, duration, first, last = self.phase
        progress = min(1.0, max(0.0, elapsed / duration if duration else 1))
        frame = (min(last, first + int((elapsed + _EPSILON) / FRAME_SECONDS))
                 if first is not None and last is not None else None)
        samples = self.samples
        if phase in ("prepare", "landing"):
            point = self.source if phase == "prepare" else self.target
            samples = (MotionSample(0, point), MotionSample(1, point))
        return {
            "version": 1, "id": self.id, "kind": self.kind, "phase": phase,
            "phase_elapsed": max(0, elapsed), "duration": duration,
            "from": asdict(self.source), "to": asdict(self.target),
            "facing": (self.facing if phase == "prepare" else
                       self.facing_at(1 if phase == "landing" else progress)),
            "frame": frame, "progress": progress,
            "source_support": self.source_support,
            "target_support": self.target_support, "hold_pose": self.hold_pose,
            "frame_start": first, "frame_end": last,
            "frame_seconds": FRAME_SECONDS, "pivot": [32, 64],
            "frame_offsets_y": [0] * 12, "contact_frame": 6,
            "samples": [sample.snapshot() for sample in samples],
            "pose_locked": self.recovery_mode in ("escape", "settle"),
            "hold_frame": self.hold_frame, "recovery_mode": self.recovery_mode,
            "timeline": self.timeline(),
            "recipe": self.recipe,
        }

    def timeline(self) -> dict[str, Any]:
        """The entire admitted leg lets a renderer cross worker poll boundaries."""
        phases = ([{
            "name": "walk", "start": 0.0, "duration": self.total_duration,
            "frame_start": None, "frame_end": None,
        }] if self.kind == "walk" else [
            {"name": "prepare", "start": 0.0, "duration": PREPARE_SECONDS,
             "frame_start": None, "frame_end": None},
            {"name": "flight", "start": PREPARE_SECONDS,
             "duration": FLIGHT_SECONDS, "frame_start": 0, "frame_end": 5},
            {"name": "landing", "start": PREPARE_SECONDS + FLIGHT_SECONDS,
             "duration": self.landing_duration, "frame_start": 6,
             "frame_end": 11 if self.recipe_version == 1 else 9},
        ])
        return {
            "version": 2, "elapsed": self.elapsed,
            "total_duration": self.total_duration, "phases": phases,
            "flight_samples": [sample.snapshot() for sample in self.samples],
            "facing": self.facing,
        }

    def export(self) -> dict[str, Any]:
        return {
            "version": self.recipe_version, "id": self.id, "kind": self.kind,
            "source": asdict(self.source), "target": asdict(self.target),
            "samples": [sample.snapshot() for sample in self.samples],
            "source_support": self.source_support,
            "target_support": self.target_support, "facing": self.facing,
            "hold_pose": self.hold_pose, "elapsed": self.elapsed,
            "recovery_mode": self.recovery_mode, "hold_frame": self.hold_frame,
            "recipe": self.recipe,
        }

    @classmethod
    def restore(cls, data: dict[str, Any]) -> PortraitMotion:
        if (data.get("version") not in (1, 2)
                or data.get("kind") not in ("walk", "jump")):
            raise ValueError("Unsupported portrait motion checkpoint")
        samples = tuple(MotionSample(float(row["progress"]), PortraitPoint(
            float(row["x"]), float(row["depth"]), float(row["elevation"]),
        )) for row in data["samples"])
        if (not 2 <= len(samples) <= 128 or samples[0].progress != 0
                or samples[-1].progress != 1
                or any(not math.isfinite(s.progress) for s in samples)
                or any(a.progress >= b.progress
                       for a, b in zip(samples, samples[1:]))):
            raise ValueError("Invalid portrait motion samples")
        motion = cls(str(data["id"]), str(data["kind"]),
                     PortraitPoint(**data["source"]), PortraitPoint(**data["target"]),
                     samples, data["source_support"], data["target_support"],
                     int(data["facing"]), str(data["hold_pose"]),
                     float(data["elapsed"]), data.get("recovery_mode"),
                     data.get("hold_frame"), recipe_version=int(data["version"]),
                     recipe=str(data.get("recipe", "support")))
        if (not math.isfinite(motion.elapsed) or motion.elapsed < 0
                or motion.elapsed > motion.total_duration + _EPSILON
                or not motion.id or motion.facing not in (-1, 1)
                or motion.source == motion.target
                or motion.recipe not in ("support", "box_enter", "box_exit")
                or motion.recovery_mode not in (None, "escape", "settle", "departure")
                or motion.hold_frame != (4 if motion.recovery_mode else None)
                or samples[0].point != motion.source
                or samples[-1].point != motion.target):
            raise ValueError("Invalid portrait motion progress")
        return motion


def plan_motion(room: PortraitRoom, start: PortraitPoint, target: PortraitPoint,
                identity: str, facing: int = 1, *, recipe_version: int = 2,
                ) -> PortraitMotion:
    source_support = next((s.id for s in room.supports if s.point == start), None)
    target_support = next((s.id for s in room.supports if s.point == target), None)
    kind = "jump" if start.elevation or target.elevation else "walk"
    samples = ((_corridor_samples(room, start, target) if recipe_version == 1
                else _jump_samples(room, start, target)) if kind == "jump" else (
        MotionSample(0, start), MotionSample(1, target),
    ))
    if abs(target.x - start.x) > .01:
        facing = -1 if target.x < start.x else 1
    return PortraitMotion(identity, kind, start, target, samples, source_support,
                          target_support, facing, hold_pose(room, source_support),
                          recipe_version=recipe_version)


def jump_clearance_violations(room: PortraitRoom, motion: PortraitMotion
                              ) -> tuple[str, ...]:
    """Conservative swept native-alpha slabs, including native upward bob.

    This proves clearance against measured platform volumes, not artistic visual
    acceptance. Check every piecewise path/frame interval at both ends: each
    body bound and root path is linear within that interval.
    """
    if motion.kind != "jump":
        return ()
    times = sorted({*(sample.progress * FLIGHT_SECONDS for sample in motion.samples),
                    *(i * FRAME_SECONDS for i in range(7))})
    failures: set[str] = set()
    for identity in (motion.source_support, motion.target_support):
        if identity is not None:
            support = room.support(identity)
            if support.clearance < 36.4 - _EPSILON:
                failures.add(f"{identity}:native_jump_clearance")
    platforms = [s for s in room.supports
                 if s.station_id == "tree" and s.point.elevation > 0]
    for first, last in zip(times, times[1:]):
        frame = min(5, int((first + _EPSILON) / FRAME_SECONDS))
        left, top, right, bottom = JUMP_BOUNDS[frame]
        a = sample_position(motion.samples, first / FLIGHT_SECONDS)
        b = sample_position(motion.samples, last / FLIGHT_SECONDS)
        low_x, high_x = ((left - 32) * CAT_SCALE, (right - 32) * CAT_SCALE)
        if motion.facing_at(first / FLIGHT_SECONDS) < 0:
            low_x, high_x = -high_x, -low_x
        body_left, body_right = min(a.x, b.x) + low_x, max(a.x, b.x) + high_x
        body_back = min(a.depth, b.depth) - room.cat_depth_radius
        body_front = max(a.depth, b.depth) + room.cat_depth_radius
        body_low = min(a.elevation, b.elevation) + (64 - bottom) * CAT_SCALE
        body_high = max(a.elevation, b.elevation) + (64 - top) * CAT_SCALE
        for platform in platforms:
            if (body_right <= platform.point.x - platform.half_width
                    or body_left >= platform.point.x + platform.half_width
                    or body_front <= platform.point.depth - platform.half_depth
                    or body_back >= platform.point.depth + platform.half_depth):
                continue
            # Bounding the swept interval conservatively cannot miss a thin
            # slab between samples. Touching the top from above is permitted.
            if body_low < platform.point.elevation - _EPSILON and (
                body_high > platform.point.elevation - 1.4
            ):
                failures.add(platform.id)
        for post in room.posts:
            if (body_right > post.left + _EPSILON
                    and body_left < post.right - _EPSILON
                    and body_front > post.back + _EPSILON
                    and body_back < post.front - _EPSILON
                    and body_low < post.top - _EPSILON
                    and body_high > post.bottom + _EPSILON):
                failures.add(post.id)
    return tuple(sorted(failures))


def motion_is_admitted(room: PortraitRoom, motion: PortraitMotion) -> bool:
    """Versioned checkpoints must match the current immutable movement recipe."""
    if motion.recipe in ("box_enter", "box_exit"):
        expected = plan_box_motion(
            room, motion.source, motion.target, motion.id,
            entering=motion.recipe == "box_enter",
        )
        return (motion.kind == "jump" and motion.samples == expected.samples
                and motion.facing == expected.facing
                and not jump_clearance_violations(room, motion)
                and box_rim_clear(motion))
    if motion.recovery_mode in ("escape", "settle"):
        if (motion.kind != "walk" or motion.hold_pose != "dead_2"
                or motion.hold_frame != 4 or not low_pose_clear(room, motion)):
            return False
        if motion.recovery_mode == "escape":
            source = next((s for s in room.supports
                           if s.point == motion.source and not s.admitted), None)
            return (source is not None
                    and motion.target == escape_point(room, source.id)
                    and motion.samples == (MotionSample(0, motion.source),
                                           MotionSample(1, motion.target)))
        return (legacy_landing(room, motion.source, motion.target)
                and motion.samples == (MotionSample(0, motion.source),
                                       MotionSample(1, motion.target)))
    expected = plan_motion(room, motion.source, motion.target, motion.id, motion.facing,
                           recipe_version=motion.recipe_version)
    if motion.recovery_mode == "departure":
        expected = replace(expected, hold_pose="dead_2")
    if (expected.kind != motion.kind or expected.samples != motion.samples
            or expected.source_support != motion.source_support
            or expected.target_support != motion.target_support
            or expected.hold_pose != motion.hold_pose):
        return False
    if motion.kind == "walk":
        from .portrait_navigation import floor_segment_clear

        return floor_segment_clear(room, motion.source, motion.target)
    if motion.recipe_version >= 2 and motion.recovery_mode is None:
        edge = (motion.source_support, motion.target_support)
        bed = room.support("bed")
        bed_leg = ((motion.source, motion.target) in (
            (bed.approach, bed.point), (bed.point, bed.approach),
        ))
        if edge not in room.edges and not bed_leg:
            return False
    departure = motion.recovery_mode == "departure" and any(
        not support.admitted and motion.source == escape_point(room, support.id)
        for support in room.supports
    )
    if (motion.source_support is None and motion.source.elevation > 0
            and not departure):
        return False
    if motion.target_support is None and motion.target.elevation > 0:
        return False
    if any(identity is not None and not room.support(identity).admitted
           for identity in (motion.source_support, motion.target_support)):
        return False
    from .portrait_navigation import floor_point_clear

    if any(point.elevation == 0 and not floor_point_clear(room, point)
           for point in (motion.source, motion.target)):
        return False
    return not jump_clearance_violations(room, motion)


def plan_box_motion(room: PortraitRoom, start: PortraitPoint, target: PortraitPoint,
                    identity: str, *, entering: bool) -> PortraitMotion:
    """Hop over a source-derived 18.2-unit front rim into/out of its open volume."""
    samples = tuple(MotionSample(index / 96, PortraitPoint(
        start.x + (target.x - start.x) * index / 96,
        start.depth + (target.depth - start.depth) * index / 96,
        88 * (index / 96) * (1 - index / 96),
    )) for index in range(97))
    return PortraitMotion(
        identity, "jump", start, target, samples, None, None,
        -1 if target.x < start.x else 1, "idle",
        recipe="box_enter" if entering else "box_exit",
    )


def box_rim_clear(motion: PortraitMotion) -> bool:
    """A 20-unit front approach clears both its thin rim and opening width.

    This is canonical box geometry derived from the native cardboard silhouette;
    painter order and the full rendered transition remain separate visual checks.
    """
    inside = motion.target if motion.recipe == "box_enter" else motion.source
    outside = motion.source if motion.recipe == "box_enter" else motion.target
    if (inside.elevation or outside.elevation
            or abs(outside.x - inside.x) > .01
            or abs(outside.depth - inside.depth - 20) > .01):
        return False
    front = inside.depth + 8
    for sample in motion.samples:
        if abs(sample.point.depth - front) > 3:
            continue
        frame = min(5, int(sample.progress * 6))
        low = sample.point.elevation + (64 - JUMP_BOUNDS[frame][3]) * CAT_SCALE
        if low < 18.2 - _EPSILON:
            return False
    return True


def escape_point(room: PortraitRoom, support_id: str) -> PortraitPoint:
    support = room.support(support_id)
    corridor = max(s.point.x + s.half_width for s in room.supports
                   if s.station_id == "tree" and s.point.elevation > 0) + 20.2
    return PortraitPoint(corridor, support.point.depth, support.point.elevation)


def legacy_landing(room: PortraitRoom, point: PortraitPoint,
                   target: PortraitPoint) -> bool:
    """Recognize only old authored edges; this never admits a new destination."""
    segments = [(room.support(a).point, room.support(b).point)
                for a, b in (*room.edges, *room.legacy_edges)]
    segments += [(s.approach, s.point) for s in room.supports if s.station_id == "bed"]
    for first, last in segments:
        if target not in (first, last):
            continue
        vector = (last.x - first.x, last.depth - first.depth,
                  last.elevation - first.elevation)
        offset = (point.x - first.x, point.depth - first.depth,
                  point.elevation - first.elevation)
        length = sum(value * value for value in vector)
        if not length:
            continue
        fraction = sum(a * b for a, b in zip(vector, offset)) / length
        if (-_EPSILON <= fraction <= 1 + _EPSILON
                and sum((a - fraction * b) ** 2 for a, b in zip(offset, vector))
                <= 1e-10):
            return True
    return False


def low_pose_clear(room: PortraitRoom, motion: PortraitMotion) -> bool:
    """Swept Dead2 frame4: bbox(8,34,56,58), fixed pivot(32,58)."""
    # A union over each straight segment is conservative, including thin slabs.
    for first, last in zip(motion.samples, motion.samples[1:]):
        a, b = first.point, last.point
        left, right = min(a.x, b.x) - 16.8, max(a.x, b.x) + 16.8
        back, front = min(a.depth, b.depth) - 3, max(a.depth, b.depth) + 3
        low, high = min(a.elevation, b.elevation), max(a.elevation, b.elevation) + 16.8
        for support in room.supports:
            if support.station_id != "tree" or support.point.elevation == 0:
                continue
            if (right <= support.point.x - support.half_width
                    or left >= support.point.x + support.half_width
                    or front <= support.point.depth - support.half_depth
                    or back >= support.point.depth + support.half_depth):
                continue
            if low < support.point.elevation - _EPSILON and (
                high > support.point.elevation - 1.4
            ):
                return False
    return True


def plan_legacy_hold_motion(room: PortraitRoom, start: PortraitPoint,
                            target: PortraitPoint, identity: str,
                            mode: str) -> PortraitMotion:
    """One-time escape/settle of an existing occupant, never an entry path."""
    source_support = next((s.id for s in room.supports if s.point == start), None)
    target_support = next((s.id for s in room.supports if s.point == target), None)
    return PortraitMotion(
        identity, "walk", start, target,
        (MotionSample(0, start), MotionSample(1, target)),
        source_support, target_support, 1, "dead_2", recovery_mode=mode, hold_frame=4,
    )
