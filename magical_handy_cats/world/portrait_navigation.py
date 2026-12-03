"""Visibility-graph floor routing and explicit reversible support transitions."""

from __future__ import annotations

import heapq
import math
from collections import deque

from .portrait import (
    PortraitObstacle,
    PortraitPoint,
    PortraitRoom,
    PortraitRoute,
)

_EPSILON = 0.01


def _obstacles(
    room: PortraitRoom, dynamic: tuple[PortraitObstacle, ...],
) -> tuple[PortraitObstacle, ...]:
    return tuple(obstacle.inflated(room.cat_radius, room.cat_depth_radius)
                 for obstacle in (*room.obstacles, *dynamic))


def floor_point_clear(
    room: PortraitRoom, point: PortraitPoint,
    dynamic: tuple[PortraitObstacle, ...] = (),
) -> bool:
    return (
        point.elevation == 0
        and room.cat_radius <= point.x <= room.width - room.cat_radius
        and max(room.cat_depth_radius,
                22 - point.x + room.cat_radius + room.cat_depth_radius,
                point.x + room.cat_radius - 158 + room.cat_depth_radius)
        <= point.depth <= room.depth - room.cat_depth_radius
        and not any(box.contains(point) for box in _obstacles(room, dynamic))
    )


def _hits(start: PortraitPoint, end: PortraitPoint, box: PortraitObstacle) -> bool:
    enter, leave = 0.0, 1.0
    for origin, target, low, high in (
        (start.x, end.x, box.left, box.right),
        (start.depth, end.depth, box.top, box.bottom),
    ):
        delta = target - origin
        if abs(delta) < 1e-10:
            if not low <= origin <= high:
                return False
            continue
        first, last = sorted(((low - origin) / delta, (high - origin) / delta))
        enter, leave = max(enter, first), min(leave, last)
        if enter > leave:
            return False
    return True


def floor_segment_clear(
    room: PortraitRoom, start: PortraitPoint, end: PortraitPoint,
    dynamic: tuple[PortraitObstacle, ...] = (),
) -> bool:
    return (floor_point_clear(room, start, dynamic)
            and floor_point_clear(room, end, dynamic)
            and not any(_hits(start, end, box) for box in _obstacles(room, dynamic)))


def floor_route(
    room: PortraitRoom, start: PortraitPoint, end: PortraitPoint,
    dynamic: tuple[PortraitObstacle, ...] = (),
) -> tuple[PortraitPoint, ...] | None:
    """Shortest polygonal route around footprint-inflated furniture and items."""
    if not floor_point_clear(room, start, dynamic) or not floor_point_clear(
        room, end, dynamic,
    ):
        return None
    if floor_segment_clear(room, start, end, dynamic):
        return start, end
    nodes = [start, end]
    # The rear wall has two diagonal corners. These are the vertices of its
    # footprint-eroded convex floor, not the rectangular image canvas.
    radius, depth_radius = room.cat_radius, room.cat_depth_radius
    for x, depth in (
        (radius + _EPSILON, 22 + depth_radius + _EPSILON),
        (22 + radius + _EPSILON, depth_radius + _EPSILON),
        (158 - radius - _EPSILON, depth_radius + _EPSILON),
        (room.width - radius - _EPSILON, 22 + depth_radius + _EPSILON),
        (room.width - radius - _EPSILON, room.depth - depth_radius - _EPSILON),
        (radius + _EPSILON, room.depth - depth_radius - _EPSILON),
    ):
        point = PortraitPoint(x, depth)
        if floor_point_clear(room, point, dynamic):
            nodes.append(point)
    for box in _obstacles(room, dynamic):
        for x in (box.left - _EPSILON, box.right + _EPSILON):
            for depth in (box.top - _EPSILON, box.bottom + _EPSILON):
                point = PortraitPoint(x, depth)
                if floor_point_clear(room, point, dynamic):
                    nodes.append(point)
    distances = {0: 0.0}
    previous: dict[int, int] = {}
    queue = [(0.0, 0)]
    while queue:
        distance, index = heapq.heappop(queue)
        if distance > distances[index]:
            continue
        if index == 1:
            indices = [1]
            while indices[-1] != 0:
                indices.append(previous[indices[-1]])
            return tuple(nodes[i] for i in reversed(indices))
        for other, point in enumerate(nodes):
            if other == index or not floor_segment_clear(
                room, nodes[index], point, dynamic,
            ):
                continue
            cost = distance + math.hypot(
                nodes[index].x - point.x, nodes[index].depth - point.depth,
            )
            if cost < distances.get(other, math.inf):
                distances[other] = cost
                previous[other] = index
                heapq.heappush(queue, (cost, other))
    return None


def _support_path(room: PortraitRoom, first: str, last: str) -> list[str] | None:
    queue = deque([[first]])
    visited = {first}
    while queue:
        path = queue.popleft()
        if path[-1] == last:
            return path
        for a, b in room.edges:
            neighbor = b if a == path[-1] else None
            if (neighbor is not None and neighbor not in visited
                    and room.support(neighbor).admitted):
                visited.add(neighbor)
                queue.append([*path, neighbor])
    return None


def navigate_portrait(
    room: PortraitRoom, start: PortraitPoint, destination: str,
    dynamic: tuple[PortraitObstacle, ...],
) -> PortraitRoute | None:
    target = room.support(destination)
    if not target.admitted:
        return None
    if start == target.point:
        return PortraitRoute((start,), destination)
    points = [start]
    floor_start = start
    if start.elevation > 0:
        current = next((s for s in room.supports if s.point == start), None)
        if current is None:
            return None  # Midair positions are not valid route origins.
        if target.point.elevation > 0:
            direct = _support_path(room, current.id, target.id)
            if direct is not None:
                return PortraitRoute(tuple(room.support(identity).point
                                           for identity in direct), destination)
        exit_support = next((support.id for support in room.supports
                             if support.point == current.approach
                             and support.point.elevation == 0), "tree_hub")
        descent = _support_path(room, current.id, exit_support)
        if descent is None:
            if current.station_id == "bed":
                points.append(current.approach)
            else:
                return None
        else:
            points.extend(room.support(identity).point for identity in descent[1:])
        floor_start = points[-1]
    entry = target.approach if target.point.elevation > 0 else target.point
    route = floor_route(room, floor_start, entry, dynamic)
    if route is None:
        return None
    points.extend(route[1:])
    if target.point.elevation > 0:
        entry_support = next((support.id for support in room.supports
                              if support.point == target.approach
                              and support.point.elevation == 0), "tree_hub")
        ascent = _support_path(room, entry_support, target.id)
        if ascent is None:
            if target.station_id != "bed":
                return None
            points.append(target.point)
        else:
            points.extend(room.support(identity).point for identity in ascent[1:])
    return PortraitRoute(tuple(points), destination)
