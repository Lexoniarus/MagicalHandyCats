"""Portrait adapter for retained object perception, action and custody owners."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from typing import Any, Literal
from uuid import uuid4

from ..application.active_time import SessionInputs
from ..application.object_awareness import (
    ObjectAwareness,
    held_type_conflicts_with_memory,
)
from ..application.object_behavior import (
    Approach,
    BehaviorFacts,
    ObjectBehaviorCoordinator,
    SearchMotion,
)
from ..application.object_consumption import ConsumptionOutcome
from ..application.object_feedback import FeedbackReceipt, ObjectFeedback
from ..application.object_interaction import ObjectInteractionCoordinator
from ..application.object_interaction_state import SearchPosition
from ..pet.animation.character import PlaybackEvent
from ..pet.balance import BALANCE
from ..pet.consumption import ConsumptionOrigin
from ..pet.mind.object_attention import ObjectAttention
from ..pet.mind.object_decisions import ObjectUseContext, ObjectUseDecision
from ..pet.mind.object_knowledge import ObjectKnowledge
from ..pet.mind.object_memory import ObjectMemory
from ..pet.mind.object_perception import ItemPresentation
from ..pet.mind.object_use import ObjectUseOutcome
from ..pet.moodlet_types import MoodletId
from ..pet.state import PetState
from ..world.contracts import (
    ObjectFootprint,
    ObjectState,
    WorldObjectSnapshot,
)
from ..world.portrait import PortraitPoint
from ..world.portrait_navigation import floor_point_clear, floor_route
from ..world.room import RoomPoint
from ..world.state import WorldState
from .items import CatItems
from .portrait_recovery import recover_portrait_custody
from .portrait_session import PortraitSession
from .toy_use import ToyUseExecutor


@dataclass(frozen=True, slots=True)
class ItemGesture:
    id: str
    instance_id: str
    origin_x: float
    origin_depth: float


class PortraitObjectGeometry:
    """Depth-qualified sensory geometry; never grants identity or nutrition."""

    def __init__(self, world: WorldState, spatial: PortraitSession) -> None:
        self.world, self.spatial = world, spatial

    def sees_instance(self, instance: str, attention: ObjectAttention) -> bool:
        if attention.mode == "unavailable":
            return False
        item = self.world.get(instance)
        if item.state == ObjectState.PET_HELD:
            return True
        if item.position is None:
            return False
        room = self.world.snapshot().room
        assert room is not None
        return math.hypot(
            item.position.x - self.spatial.point.x,
            room.depth_for(instance) - self.spatial.point.depth,
        ) <= 90 and attention.sees(item.position.x, item.position.height)

    def sees_place(self, known: ObjectKnowledge, attention: ObjectAttention) -> bool:
        return (
            attention.mode != "unavailable"
            and math.hypot(
                known.x - self.spatial.point.x, known.depth - self.spatial.point.depth
            )
            <= 90
            and attention.sees(known.x, known.height)
        )

    def same_place(self, instance: str, known: ObjectKnowledge) -> bool:
        item = self.world.get(instance)
        room = self.world.snapshot().room
        return (
            item.position is not None
            and room is not None
            and known.at_place(
                x=item.position.x,
                height=item.position.height,
                resting=item.state == ObjectState.RESTING,
                depth=room.depth_for(instance),
            )
        )

    def distance_to_place(self, known: ObjectKnowledge) -> float:
        return math.hypot(
            known.x - self.spatial.point.x, known.depth - self.spatial.point.depth
        )


class PortraitItems:
    """Compose canonical object owners without polling truth into memory.

    Timed pickup/put-down are host-owned compositions with existing poses, not
    claims that Pochi artwork supplies authored attach/detach markers. Inspection
    additionally needs a current identified display receipt and real dwell.
    """

    def __init__(
        self,
        world: WorldState,
        cat_items: CatItems,
        state: PetState,
        memory: ObjectMemory,
        spatial: PortraitSession,
        *,
        inputs: Callable[[], SessionInputs],
        saved: dict[str, Any] | None = None,
        busy: Callable[[], bool] = lambda: False,
        toy: ToyUseExecutor | None = None,
    ) -> None:
        self.world, self.items, self.state = world, cat_items, state
        self.spatial, self.memory = spatial, memory
        self.inputs, self.busy = inputs, busy
        self.toy = toy
        self.awareness = ObjectAwareness()
        self.awareness.memory = memory  # Same persisted owner used by CatItems.
        self.awareness.spatial = PortraitObjectGeometry(world, spatial)
        self.awareness.inspection_allowed = self._inspection_allowed
        self._now = inputs().monotonic_time
        self._sequence = int((saved or {}).get("sequence", 0))
        self._nonce = uuid4().hex
        self._gesture: ItemGesture | None = None
        self._finished_gestures = set((saved or {}).get("finished_gestures", []))
        stale = (saved or {}).get("gesture")
        if isinstance(stale, dict) and isinstance(stale.get("id"), str):
            self._finished_gestures.add(stale["id"])
        self._feedback: ObjectFeedback | None = None
        self._feedback_since = 0.0
        self._feedback_serial = 0
        self._feedback_id = ""
        self._inspection: dict[str, Any] | None = None
        self._inspection_accepted = False
        self._action: tuple[int, str, float] | None = None
        self._selected: str | None = None
        self._walking: tuple[float, float] | None = None
        self._personal_handover = False
        self._withholding_receipts: set[str] = set()
        self._last_consumption: ConsumptionOutcome | None = None
        self._consumption_id: str | None = None
        self.interaction = ObjectInteractionCoordinator(
            world,
            play=self._play,
            stop=self._stop,
            select_item=self._select,
            consume=self._consume,
            resolve_instance=self.awareness.instance_for_record,
            record_for_instance=self.awareness.record_for_instance,
            can_acquire=self._can_acquire,
            ground_x=self._ground_x,
            hand_type_conflicts=self._type_conflicts,
            completed=self._completed,
            memory=memory,
            decide=self._decide,
            feedback=self._show_feedback,
            cancel_feedback=self._cancel_feedback,
            now=self._time,
            inspection_seconds=BALANCE.number("object_behavior", "recognize_seconds"),
            experience=state.experience_interaction,
            withholding_active=self._withholding_active,
            withholding=self._withholding,
            acknowledge_handover=self._acknowledge_handover,
            begin_handover=self._begin_handover,
            finish_handover=self._finish_handover,
        )
        self.behavior = ObjectBehaviorCoordinator(
            state, self.awareness, self.interaction, world
        )
        self._recover_custody(saved or {})
        if toy is not None:
            self.interaction.play_toy = toy.begin_held_use
            self.interaction.cancel_toy = toy.suspend
            self.interaction.toy_completed = self._toy_completed

    def _toy_completed(self, record: str) -> None:
        self.awareness.intentions.completed_use(
            record, self._time(), ObjectUseOutcome.PLAYED
        )

    def _recover_custody(self, saved: dict[str, Any]) -> None:
        recover_portrait_custody(
            self.world,
            self.state,
            self.memory,
            saved=saved,
            point=self.spatial.point,
            geometry=self.spatial.geometry,
            now=self._time(),
        )

    def _time(self) -> float:
        return self._now

    def _facts(self) -> BehaviorFacts:
        return BehaviorFacts(
            game_open=self.busy(),
            character_action_busy=self.spatial.elevation > 0,
            carrying=any(
                i.state == ObjectState.PET_HELD for i in self.world.snapshot().objects
            ),
        )

    def _attention(self) -> ObjectAttention:
        if self.state.sleeping or self.busy() or self.spatial.elevation > 0:
            return ObjectAttention("unavailable", None)
        known = self.memory.get(self.interaction.focus_record or "")
        point = self.spatial.point
        if known is not None:
            return ObjectAttention(
                "object",
                ((known.x - point.x) / 44.8, known.height / 44.8),
                (point.x, 0),
                44.8,
                focused_place=True,
            )
        side = self.behavior.orientation_side or self.spatial.facing
        return ObjectAttention("survey", (side, 0), (point.x, 0), 44.8)

    def _validate_place(
        self, x: float, depth: float, *, exclude: str | None = None
    ) -> None:
        dynamic = tuple(
            obstacle for obstacle in self.spatial.obstacles() if obstacle.id != exclude
        )
        geometry = self.spatial.geometry
        box = exclude is not None and self.world.get(exclude).definition_id == "cat_box"
        if box:
            geometry = replace(geometry, cat_radius=19, cat_depth_radius=8)
        if not floor_point_clear(geometry, PortraitPoint(x, depth), dynamic):
            raise ValueError("Dort ist keine freie Stellfläche.")
        # Existing layouts remain untouched. Only a newly proposed placement
        # must avoid the real cat footprint and its committed floor landing.
        for point in self.spatial.reserved_floor_points():
            if abs(point.x - x) <= geometry.cat_radius + (
                self.spatial.geometry.cat_radius if box else 3
            ) and abs(point.depth - depth) <= geometry.cat_depth_radius + (
                self.spatial.geometry.cat_depth_radius if box else 2
            ):
                raise ValueError("Diesen Platz braucht die Katze gerade zum Landen.")

    def can_place(self, x: float, depth: float, *, exclude: str | None = None) -> bool:
        """Query the same admission rule used by all actual placement commits."""
        try:
            self._validate_place(x, depth, exclude=exclude)
        except ValueError:
            return False
        return True

    def _depth(self, instance: str, depth: float) -> None:
        room = self.world.snapshot().room
        assert room is not None
        depths = dict(room.object_depths)
        depths[instance] = depth
        self.world.locate_in_room(replace(room, object_depths=tuple(depths.items())))

    def place(self, definition: str, x: float, depth: float) -> WorldObjectSnapshot:
        if definition == "toy_mouse":
            raise ValueError("Die Spielmaus ist bereits im Raum.")
        self._validate_place(x, depth)
        item = self.world.place_resting(definition, x, ObjectFootprint(3, 3))
        self._depth(item.instance_id, depth)
        self.behavior.refresh_after_placement()
        return item

    def move(
        self, instance: str, revision: int, x: float, depth: float
    ) -> WorldObjectSnapshot:
        self._require_unoccupied_box(instance)
        self._validate_place(x, depth, exclude=instance)
        item = self.world.move_in_room(
            instance, RoomPoint(x, depth), 0, expected_revision=revision
        )
        if self.toy is not None and self.toy.is_mouse(instance):
            self.toy.placed_by_user()
        self.behavior.refresh_after_placement()
        return item

    def put_down(
        self,
        instance: str,
        revision: int,
        x: float,
        depth: float,
        *,
        origin: Literal["player", "safety"] = "player",
    ) -> None:
        """Explicit spatial placement shares the existing transactional owner."""
        self._validate_place(x, depth, exclude=instance)
        record = self.awareness.record_for_instance(instance)
        self.items.put_down(instance, x, revision, depth=depth, memory_id=record)
        if self.interaction.instance_id == instance:
            self.interaction.suspend()
        if self.toy is not None and self.toy.is_mouse(instance):
            if origin == "player":
                self.toy.placed_by_user()
            else:
                self.toy.placed_safely()
        self.behavior.refresh_after_placement()

    def drag_start(
        self,
        instance: str,
        revision: int,
        gesture_id: str,
        x: float,
        depth: float,
    ) -> WorldObjectSnapshot:
        self._require_unoccupied_box(instance)
        if (
            self._gesture is not None
            or not gesture_id
            or len(gesture_id) > 120
            or gesture_id in self._finished_gestures
        ):
            raise ValueError("Ungültige oder bereits beendete Ziehbewegung.")
        point = PortraitPoint(x, depth)
        if not 3 <= point.x <= 177 or not 0 <= point.depth <= 132:
            raise ValueError("Gegenstand außerhalb des Raums.")
        item = self.world.get(instance)
        if item.position is None:
            raise ValueError("Dieser Gegenstand ist gerade nicht verfügbar.")
        room = self.world.snapshot().room
        assert room is not None
        origin = ItemGesture(
            gesture_id, instance, item.position.x, room.depth_for(instance)
        )
        record = self.awareness.record_for_instance(instance)
        attention = self._attention()
        taken = self.world.take_resting(instance, expected_revision=revision)
        self._gesture = origin
        if self.toy is not None and self.toy.is_mouse(instance):
            self.interaction.suspend()
            self.toy.drag_started()
            return self.drag_move(
                gesture_id, x, depth, expected_revision=taken.revision
            )
        if record is not None and self.awareness.follow_taken(
            instance,
            record,
            now=self._time(),
            attention=attention,
            committed=self.interaction.focus_record,
        ):
            self.interaction.target_taken(record)
        return self.drag_move(gesture_id, x, depth, expected_revision=taken.revision)

    def _require_gesture(self, identity: str) -> ItemGesture:
        if self._gesture is None or self._gesture.id != identity:
            raise ValueError("Diese Ziehbewegung ist nicht mehr aktuell.")
        return self._gesture

    def _require_unoccupied_box(self, instance: str) -> None:
        item = self.world.get(instance)
        if item.definition_id != "cat_box":
            return
        room = self.world.snapshot().room
        episode = self.spatial.episode
        if episode is not None and episode.args.get("contact_object") == instance:
            raise ValueError("Pochi benutzt diesen Karton gerade.")
        if (
            item.position is not None
            and room is not None
            and abs(item.position.x - self.spatial.point.x) < 1
            and abs(room.depth_for(instance) - self.spatial.point.depth) < 1
        ):
            raise ValueError("Bitte Pochi zuerst aus dem Karton lassen.")

    def drag_move(
        self,
        gesture_id: str,
        x: float,
        depth: float,
        *,
        expected_revision: int | None = None,
    ) -> WorldObjectSnapshot:
        gesture = self._require_gesture(gesture_id)
        point = PortraitPoint(x, depth)
        if not 3 <= point.x <= 177 or not 0 <= point.depth <= 132:
            raise ValueError("Gegenstand außerhalb des Raums.")
        item = self.world.get(gesture.instance_id)
        if self.toy is not None and self.toy.is_mouse(item.instance_id):
            self.toy.drag_moved()
        return self.world.move_in_room(
            item.instance_id,
            RoomPoint(x, depth),
            0,
            expected_revision=item.revision
            if expected_revision is None
            else expected_revision,
        )

    def _finish_gesture(self, gesture: ItemGesture) -> None:
        self._finished_gestures.add(gesture.id)
        if len(self._finished_gestures) > 4096:
            raise ValueError("Too many completed pointer gestures in one session")
        self._gesture = None

    def drag_drop(
        self, gesture_id: str, x: float, depth: float, *, offer: bool = False
    ) -> bool:
        gesture = self._require_gesture(gesture_id)
        if not offer:
            self._validate_place(x, depth, exclude=gesture.instance_id)
        item = self.drag_move(gesture_id, x, depth)
        accepted = offer and self.offer(item.instance_id, item.revision)
        if not accepted:
            self._validate_place(x, depth, exclude=gesture.instance_id)
            item = self.world.release(item.instance_id, expected_revision=item.revision)
            self.world.land(item.instance_id, expected_revision=item.revision)
        self._finish_gesture(gesture)
        if self.toy is not None and self.toy.is_mouse(item.instance_id):
            self.toy.drag_finished(offered=accepted)
        self.behavior.refresh_after_placement()
        return accepted

    def drag_cancel(self, gesture_id: str) -> None:
        gesture = self._require_gesture(gesture_id)
        candidates = [
            PortraitPoint(gesture.origin_x, gesture.origin_depth),
            *(
                support.point
                for support in self.spatial.geometry.supports
                if support.point.elevation == 0
            ),
        ]
        target = next(
            (
                point
                for point in candidates
                if self.can_place(point.x, point.depth, exclude=gesture.instance_id)
            ),
            None,
        )
        if target is None:
            raise ValueError("Es gibt gerade keinen sicheren Platz zum Ablegen.")
        item = self.world.get(gesture.instance_id)
        self.world.return_user_held(
            item.instance_id, target.x, expected_revision=item.revision
        )
        self._depth(item.instance_id, target.depth)
        self._finish_gesture(gesture)
        if self.toy is not None and self.toy.is_mouse(item.instance_id):
            self.toy.drag_finished(offered=False)

    def offer(self, instance: str, revision: int) -> bool:
        item = self.world.get(instance)
        if item.revision != revision:
            raise ValueError("Der Gegenstand wurde inzwischen verändert.")
        if item.state == ObjectState.RESTING:
            return self._offer_from_menu(item)
        if item.state != ObjectState.USER_HELD:
            return False
        if self.toy is not None and self.toy.is_mouse(instance):
            room = self.world.snapshot().room
            if (
                item.position is None
                or room is None
                or self.busy()
                or math.hypot(
                    item.position.x - self.spatial.point.x,
                    room.depth_for(instance) - self.spatial.point.depth,
                )
                > 14
            ):
                return False
            self.awareness.witness_personal_offer(
                self.world.snapshot(), instance, now=self._time()
            )
            self._personal_handover = True
            try:
                return self.interaction.offer_on_release(instance)
            finally:
                self._personal_handover = False
        return self.interaction.offer_on_release(instance)

    def _offer_from_menu(self, item: WorldObjectSnapshot) -> bool:
        if (
            self.state.sleeping
            or self.busy()
            or self.spatial.elevation > 0
            or self.spatial.episode is not None
            or self.interaction.active
            or self._gesture is not None
        ):
            return False
        physical, cognitive = self.world.snapshot(), self.memory.snapshot()
        try:
            held = self.world.take_resting(
                item.instance_id, expected_revision=item.revision
            )
            point = self.spatial.point
            x = min(177.0, max(3.0, point.x + 6))
            self.world.move_in_room(
                item.instance_id,
                RoomPoint(x, point.depth),
                16,
                expected_revision=held.revision,
            )
            self.awareness.witness_personal_offer(
                self.world.snapshot(), item.instance_id, now=self._time()
            )
            self._personal_handover = True
            accepted = self.interaction.offer_on_release(item.instance_id)
            if not accepted:
                self.world.restore_snapshot(physical)
                self.memory.restore_snapshot(cognitive)
            return accepted
        except Exception:
            self.world.restore_snapshot(physical)
            self.memory.restore_snapshot(cognitive)
            raise
        finally:
            self._personal_handover = False

    def _presentation_pose(self) -> tuple[str, ItemPresentation] | None:
        if self._gesture is None:
            return None
        item = self.world.get(self._gesture.instance_id)
        if item.position is None:
            return None
        room = self.world.snapshot().room
        assert room is not None
        point = self.spatial.point
        return item.instance_id, ItemPresentation(
            self._gesture.id,
            (item.position.x - point.x) / 44.8,
            (room.depth_for(item.instance_id) - point.depth) / 44.8,
        )

    def _can_acquire(self, instance: str) -> bool:
        item = self.world.get(instance)
        room = self.world.snapshot().room
        if item.position is None or room is None:
            return False
        distance = math.hypot(
            item.position.x - self.spatial.point.x,
            room.depth_for(instance) - self.spatial.point.depth,
        )
        return self.behavior.can_acquire(
            instance,
            object_state=item.state,
            reachable=distance <= 14,
            offer_ready=self.behavior.assess_offer(instance, facts=self._facts())
            is not None,
            now=self._time(),
            facts=self._facts(),
            personal_handover=self._personal_handover,
        )

    def _ground_x(self, _instance: str) -> float:
        return self.spatial.point.x

    def _type_conflicts(self, record: str, instance: str) -> bool:
        return held_type_conflicts_with_memory(
            self.memory.get(record), instance, self.world.snapshot()
        )

    def _decide(self, token: str, context: ObjectUseContext) -> ObjectUseDecision:
        return self.behavior.decide(token, context)

    def _begin_handover(self, instance: str, record: str) -> None:
        if self.toy is not None and self.toy.is_mouse(instance):
            return
        self.items.consumption.begin_handover(
            self.world, instance, self.inputs(), memory_id=record
        )

    def _acknowledge_handover(self, instance: str, record: str) -> None:
        if self.toy is not None and self.toy.is_mouse(instance):
            return
        self.items.consumption.acknowledge_handover(
            self.world,
            instance,
            self.inputs(),
            memory_id=record,
        )

    def _finish_handover(self, instance: str) -> None:
        self.items.consumption.finish_handover(self.world, instance)

    def _consume(
        self, action: str, instance: str, record: str, origin: ConsumptionOrigin
    ) -> bool:
        identity = f"{self._nonce}:{action}"
        outcome = self.items.consumption.commit(
            self.world,
            identity,
            instance,
            origin,
            self.inputs(),
            memory_id=record,
        )
        self._last_consumption, self._consumption_id = outcome, identity
        return outcome.accepted

    @property
    def last_consumption(self) -> ConsumptionOutcome | None:
        return self._last_consumption

    @property
    def consumption_id(self) -> str | None:
        """A host can present the confirmed outcome once, independently of ticks."""
        return self._consumption_id

    def _withholding_active(self) -> bool:
        return any(
            item.definition_id == MoodletId.WITHHELD
            for item in self.state.moodlets.active
        )

    def _withholding(self, key: str, loss: float) -> None:
        if key not in self._withholding_receipts:
            self.state.apply_object_withholding(loss)
            self._withholding_receipts.add(key)

    def _completed(self, record: str, consumed: bool) -> None:
        if self.awareness.intentions.goal is not None:
            self.awareness.intentions.complete(record, self._time(), consumed=consumed)
        self._inspection = None
        self._inspection_accepted = False

    def _select(self, definition: str | None) -> None:
        self._selected = definition

    def _play(self, clip: str) -> int:
        self._sequence += 1
        duration = {"pick_up": 0.5, "eat": 1.2, "put_down": 0.4}.get(clip, 0)
        self._action = self._sequence, clip, self._time() + duration
        return self._sequence

    def _stop(self) -> None:
        self._action = None

    def _show_feedback(self, cue: ObjectFeedback) -> None:
        self._feedback = cue
        self._feedback_serial += 1
        self._feedback_id = f"{self._nonce}:feedback:{self._feedback_serial}"
        self._feedback_since = self._time()

    def _cancel_feedback(self) -> None:
        self._feedback = None
        self._feedback_id = ""

    def acknowledge_feedback(self, identity: str) -> bool:
        cue = self._feedback
        if (
            cue is None
            or identity != self._feedback_id
            or self._time() - self._feedback_since < 0.6
        ):
            return False
        self.interaction.receive_feedback(FeedbackReceipt(cue.key, True))
        self._feedback = None
        self.interaction.update()
        return True

    def _inspection_allowed(self, record: str) -> bool:
        return (
            self._inspection_accepted
            and self._inspection is not None
            and record == self._inspection["record_id"]
        )

    def complete_inspection(self, identity: str) -> bool:
        inspection = self._inspection
        if (
            inspection is None
            or identity != inspection["id"]
            or self.interaction.phase != "inspect"
            or self.interaction.instance_id != inspection["instance_id"]
            or self._time() - inspection["started_at"] < inspection["duration"]
        ):
            return False
        item = self.world.get(inspection["instance_id"])
        if (
            item.state != ObjectState.PET_HELD
            or item.revision != inspection["revision"]
        ):
            return False
        self._inspection_accepted = True
        return True

    def _sync_inspection(self) -> None:
        if self.interaction.phase != "inspect":
            self._inspection = None
            self._inspection_accepted = False
            return
        instance = self.interaction.instance_id
        if instance is None:
            return
        if self._inspection is None:
            self._sequence += 1
            self._inspection = {
                "id": f"{self._nonce}:inspection:{self._sequence}",
                "instance_id": instance,
                "record_id": self.interaction.memory_id,
                "revision": self.world.get(instance).revision,
                "started_at": self._time(),
                "duration": BALANCE.number(
                    "object_behavior",
                    "recognize_seconds",
                ),
            }

    def advance(self, seconds: float) -> None:
        if not math.isfinite(seconds) or not 0 <= seconds <= 1:
            raise ValueError("Object updates require bounded active seconds")
        self._now += seconds
        if self.toy is not None:
            self.toy.advance(
                seconds,
                available=not self.busy(),
                return_allowed=not self.interaction.active,
            )
            if self.toy.phase in ("chase", "paw", "seek", "return") or (
                self.toy.phase == "autoplay" and self.interaction.phase != "play"
            ):
                return
        action = self._action
        if (
            action is not None
            and action[2] <= self._time()
            and action[1]
            in (
                "pick_up",
                "eat",
                "put_down",
            )
        ):
            self._action = None
            events = (
                ("attach_object",)
                if action[1] == "pick_up"
                else (("detach_object",) if action[1] == "put_down" else ())
            )
            self.interaction.receive(
                PlaybackEvent(action[0], action[1], 0, events, finished=True)
            )
        self._sync_inspection()
        observation = self.behavior.observe(
            self.world.snapshot(),
            now=self._time(),
            x=self.spatial.point.x,
            width=44.8,
            presentation=self._presentation_pose(),
            facts=self._facts(),
            attention=self._attention(),
        )
        motion = self.behavior.advance(
            observation.goal,
            blocked=observation.blocked,
            search_position=SearchPosition(10, 170, self.spatial.point.x),
        )
        if isinstance(motion, Approach):
            known = self.memory.get(motion.target.token)
            if known is not None:
                self._approach(known.x, known.depth, acquire=True)
        elif isinstance(motion, SearchMotion):
            # This unobstructed rear aisle keeps even the frontmost floor row
            # inside the 90-unit sensory radius during the horizontal pass.
            self._approach(motion.center, 40, acquire=False)
        self.interaction.update()
        self._sync_inspection()

    def _approach(self, x: float, depth: float, *, acquire: bool) -> None:
        point = self.spatial.point
        if self.spatial.episode is not None:
            return
        if acquire and math.hypot(x - point.x, depth - point.depth) <= 14:
            self._walking = None
            self.interaction.arrive()
            return
        candidates = (
            [
                PortraitPoint(x + offset_x, depth + offset_depth)
                for offset_x, offset_depth in (
                    (-11, 0),
                    (11, 0),
                    (0, -9),
                    (0, 9),
                )
            ]
            if acquire
            else [PortraitPoint(x, depth)]
        )
        for target in candidates:
            if (
                floor_route(
                    self.spatial.geometry, point, target, self.spatial.obstacles()
                )
                is not None
            ):
                self.spatial.call(target.x, target.depth)
                self._walking = target.x, target.depth
                return
        self.behavior.unreachable(now=self._time())

    def presentation(self) -> dict[str, Any]:
        self._sync_inspection()
        return {
            "phase": self.interaction.phase,
            "instance_id": self.interaction.instance_id,
            "selected_definition": self._selected,
            "gesture_id": self._gesture.id if self._gesture else None,
            "inspection": dict(self._inspection) if self._inspection else None,
            "feedback": {
                "id": self._feedback_id,
                "event": self._feedback.event,
                "identity": self._feedback.identity,
                "elapsed": self._time() - self._feedback_since,
                "duration": 0.6,
            }
            if self._feedback
            else None,
            "action": self._action[1] if self._action else None,
            "elapsed": self._time(),
        }

    def suspend(self) -> None:
        if self._gesture is not None:
            self.drag_cancel(self._gesture.id)
        self.interaction.suspend()
        if self.toy is not None:
            self.toy.suspend()
        self._inspection = None
        self._inspection_accepted = False

    def export(self) -> dict[str, Any]:
        return {
            "sequence": self._sequence,
            "gesture": asdict(self._gesture) if self._gesture else None,
            "finished_gestures": sorted(self._finished_gestures),
        }
