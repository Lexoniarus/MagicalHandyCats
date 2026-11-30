"""Coordinate one elapsed-time plan with the existing pet and World owners."""

from __future__ import annotations

import math
from dataclasses import replace

from ..pet.balance import BALANCE
from ..pet.consumption import ConsumptionOrigin
from ..pet.lifecycle import plan_pet_time
from ..pet.mind.object_decisions import decide_object_use
from ..pet.mind.object_knowledge import ObjectKnowledge
from ..pet.mind.object_memory import ObjectMemory
from ..pet.sleep import SleepContext, sleep_care_complete, sleep_setting
from ..pet.state import PetState
from ..world.contracts import ObjectState
from ..world.state import WorldState
from .active_time import SessionInputs
from .cat_behavior import CatBehavior
from .cat_stations import CatStationCoordinator
from .object_consumption import ObjectConsumption


class SessionTimeProgression:
    """Apply elapsed time once; live World actions keep their existing owners."""

    def __init__(
        self,
        world: WorldState,
        memory: ObjectMemory,
        *,
        stations: CatStationCoordinator | None = None,
        behavior: CatBehavior | None = None,
    ) -> None:
        self.world, self.memory = world, memory
        self.stations = stations
        self.behavior = behavior

    def advance(
        self,
        state: PetState,
        inputs: SessionInputs,
        elapsed: float,
        *,
        reconstruct: bool = False,
    ) -> None:
        checkpoint = state.capture_checkpoint()
        physical, cognitive = self.world.snapshot(), self.memory.snapshot()
        station_checkpoint = self.stations.snapshot() if self.stations else None
        behavior_checkpoint = self.behavior.export() if self.behavior else None
        try:
            ObjectConsumption.reconcile_handovers(state, self.world)
            self._apply_interval(state, inputs, elapsed, reconstruct=reconstruct)
        except Exception:
            state.restore_checkpoint(checkpoint)
            self.world.restore_snapshot(physical)
            self.memory.restore_snapshot(cognitive)
            if self.stations is not None and station_checkpoint is not None:
                self.stations.restore(station_checkpoint)
            if self.behavior is not None and behavior_checkpoint is not None:
                restored = CatBehavior.restore(behavior_checkpoint, state.lived_seconds)
                self.behavior.__dict__.update(restored.__dict__)
            raise

    def _apply_interval(
        self,
        state: PetState,
        inputs: SessionInputs,
        elapsed: float,
        *,
        reconstruct: bool,
    ) -> None:
        plan = plan_pet_time(
            state.updated_at,
            inputs.wall_time,
            auto_routine=True,
            elapsed_seconds=elapsed,
            effort=inputs.effort,
            elapsed_start=state.lived_seconds,
            food_activity=inputs.food_activity,
        )
        if plan is None:
            return
        context = inputs.sleep_context or SleepContext.permissions(
            inputs.allow_bedtime,
            inputs.allow_nap,
            inputs.interrupt_nap,
        )
        for step in plan:
            observed = not reconstruct and step.observed
            held = self._holding_item()
            self._update_care(
                state,
                wall=step.wall_start,
                observed=observed,
                can_finish=not held and not (observed and context.blocked),
            )
            cursor = step.elapsed_start
            while cursor < step.elapsed_end:
                if reconstruct and self.stations is not None:
                    self.stations.consume_due(offline=True)
                    seconds = self.stations.next_boundary(
                        step.elapsed_end - cursor,
                        activity=step.food_activity,
                    )
                else:
                    seconds = step.elapsed_end - cursor
                if context.cat_naps:
                    seconds = min(seconds, self._cat_boundary(state, context, seconds))
                end = min(step.elapsed_end, cursor + seconds)
                if end <= cursor:
                    end = math.nextafter(cursor, step.elapsed_end)
                wall_start = step.wall_start + cursor - step.elapsed_start
                wall_end = (
                    step.wall_end
                    if end == step.elapsed_end
                    else step.wall_start + end - step.elapsed_start
                )
                was_sleeping = state.sleeping
                state.advance_time_step(
                    replace(
                        step,
                        observed=observed,
                        wall_start=wall_start,
                        wall_end=wall_end,
                        elapsed_start=cursor,
                        elapsed_end=end,
                    ),
                    auto_routine=inputs.auto_routine,
                    sleep_context=(
                        context.earlier(max(0, inputs.wall_time - wall_end))
                        if observed
                        else replace(
                            context.unobserved(),
                            blocked=held or (not reconstruct and context.blocked),
                        )
                    ),
                )
                if self.behavior is not None:
                    self.behavior.readiness(state)
                if (
                    reconstruct
                    and not was_sleeping
                    and state.sleeping
                    and self.stations
                ):
                    self.stations.settle_for_sleep()
                cursor = end
            if reconstruct and self.stations is not None:
                self.stations.consume_due(offline=True)
        state.finish_time_advance(
            inputs.wall_time,
            lived_seconds=plan.elapsed_end,
            auto_routine=inputs.auto_routine,
            sleep_context=context.unobserved() if reconstruct else context,
        )
        if self.behavior is not None:
            self.behavior.readiness(state)
        self._update_care(
            state,
            wall=inputs.wall_time,
            observed=not reconstruct,
            can_finish=not (not reconstruct and context.blocked),
        )

    @staticmethod
    def _cat_boundary(state: PetState, context: SleepContext, limit: float) -> float:
        boundaries = [limit]
        elapsed = state.lived_seconds
        if state.sleeping:
            boundaries.append(
                sleep_setting("nap_seconds") - state.sleep_episode.slept_seconds
            )
            rate = BALANCE.number("needs", "sleeping_energy_gain_per_hour")
            if rate > 0:
                boundaries.append(
                    (sleep_setting("wake_energy") - state.energy) / rate * 3600
                )
        elif not context.blocked:
            boundaries.extend([
                context.last_input_elapsed + sleep_setting("quiet_seconds") - elapsed,
                state.sleep_episode.protect_until - elapsed,
            ])
            rate = BALANCE.number("needs", "awake_energy_loss_per_hour")
            if rate > 0:
                boundaries.extend(
                    (state.energy - sleep_setting(key)) / rate * 3600
                    for key in ("nap_energy", "exhaustion_energy")
                )
        return min(value for value in boundaries if value > 1e-7)

    def _holding_item(self) -> bool:
        return any(
            item.state == ObjectState.PET_HELD for item in self.world.snapshot().objects
        )

    def finish_sleep_care(self, state: PetState) -> bool:
        """Finish only after the live custody owner has safely released its item."""
        if not state.sleep_episode.care_break or self._holding_item():
            return False
        stock = ObjectConsumption.remembered_stock(self.world, self.memory)
        state.end_sleep_care(
            failed=state.satiety < sleep_setting("food_target"),
            sources=tuple(entry.token for entry in stock)[:4096],
        )
        return True

    def _update_care(
        self,
        state: PetState,
        *,
        wall: float,
        observed: bool,
        can_finish: bool,
    ) -> None:
        episode = state.sleep_episode
        stock = ObjectConsumption.remembered_stock(self.world, self.memory)
        if not episode.kind:
            if not observed and not state.sleeping:
                self._reconstruct_awake_intake(state, stock, wall)
            return
        if state.lived_seconds < episode.protect_until:
            return
        if not episode.care_break:
            sources = ObjectConsumption.remembered_sources(self.memory)
            if episode.food_failed and not any(
                entry.token not in episode.failed_food_sources for entry in stock
            ):
                return
            if state.satiety > sleep_setting("food_trigger"):
                return
            if not sources and (
                state.satiety > 0 or episode.food_failed or not observed
            ):
                return
            state.begin_sleep_care(search=True)
            episode = state.sleep_episode
        if sleep_care_complete(
            episode,
            satiety=state.satiety,
            elapsed=state.lived_seconds,
        ):
            if can_finish:
                self.finish_sleep_care(state)
            return
        if observed or state.lived_seconds < episode.intake_until:
            return
        self._consume_known_portion(state, stock, wall)

    def _reconstruct_awake_intake(
        self,
        state: PetState,
        food: tuple[ObjectKnowledge, ...],
        wall: float,
    ) -> None:
        if self._consume_known_portion(state, food, wall):
            return
        if state.energy > sleep_setting("exhaustion_energy"):
            self._consume_known_portion(
                state,
                ObjectConsumption.remembered_stock(
                    self.world,
                    self.memory,
                    kind="drink",
                ),
                wall,
            )

    def _consume_known_portion(
        self,
        state: PetState,
        stock: tuple[ObjectKnowledge, ...],
        wall: float,
    ) -> bool:
        for known in stock:
            if not decide_object_use(known, state).consume:
                continue
            assert known.instance_id is not None
            prepared = ObjectConsumption.apply_portion(
                state,
                self.world,
                self.memory,
                known.instance_id,
                known.token,
                ConsumptionOrigin.AUTONOMOUS,
                now=wall,
                collect=True,
            )
            if prepared is not None:
                return True
        return False
