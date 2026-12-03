"""Semantic item handover/inspection ports for a future cat presentation adapter."""

from __future__ import annotations

from collections.abc import Callable

from ..application.active_time import ActiveSessionClock, SessionInputs, TimeProgression
from ..application.object_consumption import ConsumptionOutcome, ObjectConsumption
from ..pet.consumption import ConsumptionOrigin
from ..pet.mind import PetMind
from ..pet.mind.adaptive import AdaptiveRoutine
from ..pet.mind.object_decisions import ObjectUseContext, decide_object_use
from ..pet.mind.object_memory import ObjectMemory
from ..pet.mind.object_perception import ConsumableKind, ObjectObservation
from ..pet.state import PetState
from ..world.contracts import ObjectInteraction, ObjectState
from ..world.room import RoomPoint
from ..world.state import WorldState


class CatItems:
    """Use original recognition, handover and joint consumption owners.

    Placement never reveals identity to the cat. A presentation adapter must
    report completed inspection separately; no nonexistent Pochi marker or
    guessed animation duration is used to authorize it.
    """

    def __init__(
        self,
        world: WorldState,
        state: PetState,
        memory: ObjectMemory,
        mind: PetMind,
        adaptive: AdaptiveRoutine,
        *,
        clock: ActiveSessionClock,
        progression: TimeProgression,
        inputs: Callable[[], SessionInputs],
    ) -> None:
        self._world, self._state, self._memory = world, state, memory
        self._inputs = inputs
        self._records: dict[str, str] = {}
        self.consumption = ObjectConsumption(
            state,
            mind,
            adaptive,
            clock=clock,
            progression=progression,
            memory=memory,
        )

    def offer(self, instance_id: str, revision: int) -> bool:
        item = self._world.get(instance_id)
        if self._state.sleeping:
            return False
        if item.position is None:
            return False
        x, height = item.position.x, item.position.height
        if item.state == ObjectState.USER_HELD:
            self._world.accept_handover_on_release(
                instance_id,
                expected_revision=revision,
            )
        else:
            self._world.collect_resting(instance_id, expected_revision=revision)
        record = self._memory.observe_find(
            ObjectObservation(
                instance_id, None, None, x, height, False, self._inputs().monotonic_time
            ),
            now=self._inputs().monotonic_time,
            record=None,
            claimed=frozenset(),
            maximum_distance=0,
            instance_id=instance_id,
        )
        self._memory.note_acquired(record, now=self._inputs().monotonic_time)
        self._records[instance_id] = record
        definition = next(d for d in self._world.snapshot().definitions
                          if d.definition_id == item.definition_id)
        if ObjectInteraction.PLAY not in definition.interactions:
            self.consumption.begin_handover(
                self._world, instance_id, self._inputs(), memory_id=record,
            )
        return True

    def inspected(self, instance_id: str) -> None:
        item = self._world.get(instance_id)
        record = self._records.get(instance_id)
        if item.state != ObjectState.PET_HELD or record is None:
            raise ValueError("Only an active held item can complete inspection")
        definition = next(
            d
            for d in self._world.snapshot().definitions
            if d.definition_id == item.definition_id
        )
        known = self._memory.get(record)
        assert known is not None
        kind: ConsumableKind = (
            "toy"
            if ObjectInteraction.PLAY in definition.interactions
            else "book"
            if ObjectInteraction.READ in definition.interactions
            else "drink"
            if ObjectInteraction.DRINK in definition.interactions
            else "food"
        )
        self._memory.observe_find(
            ObjectObservation(
                record,
                definition.food_id or definition.definition_id,
                kind,
                known.x,
                known.height,
                False,
                self._inputs().monotonic_time,
            ),
            now=self._inputs().monotonic_time,
            record=record,
            claimed=frozenset(),
            maximum_distance=0,
            preserve_record=True,
            instance_id=instance_id,
        )
        if kind != "toy":
            self.consumption.acknowledge_handover(
                self._world, instance_id, self._inputs(), memory_id=record,
            )

    def consume(self, instance_id: str, interaction_id: str) -> ConsumptionOutcome:
        record = self._records.get(instance_id)
        known = self._memory.get(record) if record is not None else None
        if record is None:
            return ConsumptionOutcome(False)
        # ObjectConsumption also verifies real custody and matching identity.
        if not decide_object_use(known, self._state, ObjectUseContext.OFFER).consume:
            return ConsumptionOutcome(False)
        return self.consumption.commit(
            self._world,
            interaction_id,
            instance_id,
            ConsumptionOrigin.HANDOVER,
            self._inputs(),
            memory_id=record,
        )

    def put_down(
        self, instance_id: str, x: float, revision: int, *,
        depth: float | None = None, memory_id: str | None = None,
    ) -> None:
        physical, cognitive, pet = (self._world.snapshot(), self._memory.snapshot(),
                                     self._state.capture_checkpoint())
        records = dict(self._records)
        try:
            item = self._world.put_down(instance_id, x, expected_revision=revision)
            if depth is not None:
                item = self._world.move_in_room(instance_id, RoomPoint(x, depth), 0,
                                                 expected_revision=item.revision)
            record = self._records.pop(instance_id, None) or memory_id
            if record is not None and item.position is not None:
                self._memory.note_placement(
                    record, x=item.position.x, height=0,
                    now=self._inputs().monotonic_time, deferred=False,
                )
                if depth is not None:
                    self._memory.observe_depth(record, depth)
            self.consumption.finish_handover(self._world, instance_id)
        except Exception:
            self._world.restore_snapshot(physical)
            self._memory.restore_snapshot(cognitive)
            self._state.restore_checkpoint(pet)
            self._records = records
            raise
