"""Settle interrupted physical custody before offline progression can inspect stock."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..application.object_consumption import ObjectConsumption
from ..pet.mind.object_memory import ObjectMemory
from ..pet.state import PetState
from ..world.contracts import ObjectState
from ..world.portrait import PortraitObstacle, PortraitPoint, PortraitRoom
from ..world.portrait_navigation import floor_point_clear
from ..world.state import WorldState


def recover_portrait_custody(
    world: WorldState, state: PetState, memory: ObjectMemory, *,
    saved: dict[str, Any], point: PortraitPoint, geometry: PortraitRoom, now: float,
) -> None:
    """Cancel pointer/held choreography without recognition, intake or contact credit.

    This owner operation is safe both before closed-time progression and again
    when the live portrait adapter is constructed. It never advances a clock.
    """
    if not math.isfinite(now):
        raise ValueError("Custody recovery requires finite observation time")
    physical, cognitive, pet = (world.snapshot(), memory.snapshot(),
                                 state.capture_checkpoint())
    try:
        # A user-held portion really was withdrawn before the process stopped.
        ObjectConsumption.reconcile_handovers(state, world)
        raw_gesture = saved.get("gesture")
        gesture: dict[str, Any] = raw_gesture if isinstance(raw_gesture, dict) else {}
        for item in world.snapshot().objects:
            if item.state not in (ObjectState.USER_HELD, ObjectState.PET_HELD):
                continue
            spatial = world.snapshot().room
            if spatial is None:
                raise ValueError("Portrait custody recovery requires room depth")
            if item.state == ObjectState.USER_HELD:
                matching = gesture.get("instance_id") == item.instance_id
                origin = PortraitPoint(
                    float(gesture["origin_x"]) if matching else (
                        item.position.x if item.position is not None else point.x),
                    float(gesture["origin_depth"]) if matching
                    else spatial.depth_for(item.instance_id),
                )
            else:
                origin = PortraitPoint(point.x, point.depth)
            blockers = tuple(PortraitObstacle(
                other.instance_id, other.position.x - max(2, other.footprint.left),
                spatial.depth_for(other.instance_id) - 2,
                other.position.x + max(2, other.footprint.right),
                spatial.depth_for(other.instance_id) + 2,
            ) for other in world.snapshot().objects
                if other.instance_id != item.instance_id
                and other.state == ObjectState.RESTING and other.position is not None)
            candidates = [origin, *(support.point for support in geometry.supports
                                    if support.point.elevation == 0)]
            target = next((candidate for candidate in candidates
                           if floor_point_clear(geometry, candidate, blockers)), None)
            if target is None:
                # A completely obstructed room is an explicit recoverable error,
                # not permission to overlap a bowl or silently discard the portion.
                raise ValueError("No safe floor contact for interrupted custody")
            if item.state == ObjectState.USER_HELD:
                world.return_user_held(item.instance_id, target.x,
                                       expected_revision=item.revision)
            else:
                world.put_down(item.instance_id, target.x,
                               expected_revision=item.revision)
            depths = dict(spatial.object_depths)
            depths[item.instance_id] = target.depth
            world.locate_in_room(replace(spatial, object_depths=tuple(depths.items())))
            if item.state == ObjectState.PET_HELD:
                known = next((record for record in memory.snapshot()
                              if record.instance_id == item.instance_id), None)
                if known is not None:
                    memory.note_placement(known.token, x=target.x, height=0,
                                          now=now, deferred=False)
                    memory.observe_depth(known.token, target.depth)
                # Preserve genuine pending gifts; only already evaluated markers
                # are retired on completed placement, matching CatItems ownership.
                ObjectConsumption.settle_handover_placement(state, world,
                                                            item.instance_id)
        ObjectConsumption.reconcile_handovers(state, world)
    except Exception:
        world.restore_snapshot(physical)
        memory.restore_snapshot(cognitive)
        state.restore_checkpoint(pet)
        raise
