"""Single station-supply owner; all actual need effects belong to PetState."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from typing import cast

from ..pet.balance import BALANCE
from ..pet.care_result import CareResult
from ..pet.consumption import ConsumptionOrigin
from ..pet.food import FoodActivity, advance_food
from ..pet.food_catalog import DEFAULT_CATALOG
from ..pet.state import PetState
from ..pet.station_models import (
    BowlKind,
    FoodPortion,
    OfflineApproach,
    PhysicalActivity,
    PhysicalPlayEpisode,
    PhysicalPlayResult,
    StationSnapshot,
)


class CatStationCoordinator:
    """Own finite supplies; serialize/checkpoint with the same pet transaction.

    The composition root supplies canonical reachability, never a client claim.
    Foreground consumption is called only after the spatial owner admits arrival.
    Restoration uses the same eligibility with autonomous origin, without
    fabricating a rendered inspection or personal visit.
    """

    def __init__(
        self,
        state: PetState,
        snapshot: StationSnapshot | None = None,
        *,
        accessible: Callable[[str], bool] = lambda _station: True,
        travel_seconds: Callable[[str], float] = lambda _station: 0.0,
        arrive: Callable[[str], None] = lambda _station: None,
    ) -> None:
        self.state = state
        self._accessible = accessible
        self._travel_seconds = travel_seconds
        self._arrive = arrive
        self._snapshot = snapshot or StationSnapshot()
        if snapshot is None:
            self.stock_food("dry_food", BALANCE.integer("stations", "capacity"))
            self.refill_water()

    def set_accessible(
        self,
        accessible: Callable[[str], bool],
        *,
        travel_seconds: Callable[[str], float] | None = None,
        arrive: Callable[[str], None] | None = None,
    ) -> None:
        self._accessible = accessible
        if travel_seconds is not None:
            self._travel_seconds = travel_seconds
        if arrive is not None:
            self._arrive = arrive

    def snapshot(self) -> StationSnapshot:
        return self._snapshot

    def settle_for_sleep(self) -> None:
        """Offline adapter confirms a reachable rest contact before sleep."""
        if self._accessible("rest_bed"):
            self._arrive("rest_bed")

    def restore(self, snapshot: StationSnapshot) -> None:
        self._snapshot = snapshot

    def stock_food(self, food_id: str, count: int = 1) -> StationSnapshot:
        if food_id not in DEFAULT_CATALOG.menu_order:
            raise ValueError("Only selectable Cat food may stock the bowl")
        capacity = BALANCE.integer("stations", "capacity")
        if type(count) is not int or not 1 <= count <= capacity - len(
            self._snapshot.food
        ):
            raise ValueError("Food bowl capacity exceeded")
        serial = self._snapshot.next_portion_id
        portions = tuple(
            FoodPortion(f"bowl-food:{serial + offset}", food_id)
            for offset in range(count)
        )
        self._snapshot = replace(
            self._snapshot,
            food=self._snapshot.food + portions,
            next_portion_id=serial + count,
        )
        return self._snapshot

    def refill_water(self) -> StationSnapshot:
        count = max(
            0, BALANCE.integer("stations", "capacity") - len(self._snapshot.water)
        )
        serial = self._snapshot.next_portion_id
        self._snapshot = replace(
            self._snapshot,
            water=self._snapshot.water
            + tuple(f"bowl-water:{serial + offset}" for offset in range(count)),
            next_portion_id=serial + count,
        )
        return self._snapshot

    def consume_bowl(
        self, kind: BowlKind, *, personal: bool = False, offline: bool = False
    ) -> CareResult | None:
        if kind not in ("food", "water"):
            raise ValueError("Unknown bowl")
        station_id = "food_bowl" if kind == "food" else "water_bowl"
        if not self._accessible(station_id) or self.state.sleeping:
            return None
        if kind == "food":
            if not self._snapshot.food:
                return None
            portion = self._snapshot.food[0]
            item_id, identity = portion.food_id, portion.portion_id
        else:
            if not self._snapshot.water:
                return None
            item_id, identity = "water", self._snapshot.water[0]
        prepared = self.state.prepare_item_consumption(
            item_id,
            ConsumptionOrigin.HANDOVER if personal else ConsumptionOrigin.AUTONOMOUS,
            now=self.state.updated_at,
            object_id=identity,
        )
        if prepared is None:
            return None
        # Preparation is pure; one owner commits both finite stock and Pet values.
        self.state.restore_checkpoint(prepared.checkpoint)
        self._snapshot = replace(
            self._snapshot,
            food=self._snapshot.food[1:] if kind == "food" else self._snapshot.food,
            water=self._snapshot.water[1:] if kind == "water" else self._snapshot.water,
            offline_food=self._snapshot.offline_food + int(offline and kind == "food"),
            offline_water=self._snapshot.offline_water
            + int(offline and kind == "water"),
        )
        return prepared.result

    def consume_due(self, *, offline: bool) -> None:
        if not offline:
            return
        if self.state.sleeping:
            self._snapshot = replace(self._snapshot, approach=None)
            return
        approach = self._snapshot.approach
        if approach is not None:
            station = "water_bowl" if approach.kind == "water" else "food_bowl"
            if not self._accessible(station):
                self._snapshot = replace(self._snapshot, approach=None)
                return
            if self.state.lived_seconds + 1e-7 < approach.arrive_at:
                return
            self._arrive(station)
            self.consume_bowl(approach.kind, offline=True)
            self._snapshot = replace(self._snapshot, approach=None)
        for kind, station, due, available in (
            (
                "water",
                "water_bowl",
                bool(self._snapshot.water)
                and self.state.hydration
                <= BALANCE.number("stations", "seek_hydration") + 1e-7,
                self.state.water_intake_available_at,
            ),
            (
                "food",
                "food_bowl",
                bool(self._snapshot.food)
                and self.state.satiety
                <= BALANCE.number("object_behavior", "seek_food_satiety") + 1e-7,
                self.state.food_intake_available_at,
            ),
        ):
            if (
                not due
                or not self._accessible(station)
                or self.state.lived_seconds + 1e-7 < available
            ):
                continue
            travel = self._travel_seconds(station)
            if not math.isfinite(travel) or travel < 0:
                continue
            if travel <= 1e-7:
                self._arrive(station)
                self.consume_bowl(cast(BowlKind, kind), offline=True)
            else:
                self._snapshot = replace(
                    self._snapshot,
                    approach=OfflineApproach(
                        cast(BowlKind, kind), self.state.lived_seconds + travel
                    ),
                )
                return

    def next_boundary(
        self, seconds: float, *, activity: FoodActivity | None = None
    ) -> float:
        """Find actual seek/cooldown crossings within an existing time-plan step."""
        if self.state.sleeping or seconds <= 0:
            return seconds
        result = seconds
        elapsed = self.state.lived_seconds
        if self._snapshot.approach is not None:
            return min(seconds, max(1e-5, self._snapshot.approach.arrive_at - elapsed))
        if self._snapshot.water and self._accessible("water_bowl"):
            until = max(
                0.0,
                (self.state.hydration - BALANCE.number("stations", "seek_hydration"))
                / BALANCE.number("needs", "awake_hydration_loss_per_hour")
                * 3600,
                self.state.water_intake_available_at - elapsed,
            )
            if until > 1e-7:
                result = min(result, until)
        if self._snapshot.food and self._accessible("food_bowl"):
            cooldown = max(0.0, self.state.food_intake_available_at - elapsed)
            threshold = BALANCE.number("object_behavior", "seek_food_satiety")
            endpoint = advance_food(
                self.state.food,
                self.state.satiety,
                seconds / 3600,
                sleeping=False,
                activity=activity,
            ).satiety
            if self.state.satiety <= threshold:
                if cooldown > 1e-7:
                    result = min(result, cooldown)
            elif endpoint <= threshold:
                low, high = 0.0, seconds
                for _ in range(40):
                    middle = (low + high) / 2
                    value = advance_food(
                        self.state.food,
                        self.state.satiety,
                        middle / 3600,
                        sleeping=False,
                        activity=activity,
                    ).satiety
                    if value > threshold:
                        low = middle
                    else:
                        high = middle
                result = min(result, max(high, cooldown))
        return min(seconds, max(1e-5, result))

    def clear_summary(self) -> None:
        self._snapshot = replace(self._snapshot, offline_food=0, offline_water=0)

    def start_play(
        self, activity: PhysicalActivity, *, joint: bool, episode_id: str
    ) -> PhysicalPlayEpisode:
        if (
            activity not in ("mouse_play", "scratch_post")
            or not isinstance(episode_id, str)
            or not 1 <= len(episode_id) <= 128
            or type(joint) is not bool
        ):
            raise ValueError("Unknown physical play activity or identity")
        if (
            self._snapshot.play is not None
            or self.state.sleeping
            or self.state.energy < BALANCE.number("stations", "play_minimum_energy")
            or self.state.lived_seconds < self._snapshot.play_available_at
            or not self._accessible(
                "play_mouse" if activity == "mouse_play" else "play_tree"
            )
        ):
            raise ValueError("Physical play is unavailable")
        episode = PhysicalPlayEpisode(
            episode_id, activity, joint, "approach", self.state.lived_seconds
        )
        self._snapshot = replace(self._snapshot, play=episode)
        return episode

    def mark_play_contact(self, episode_id: str) -> None:
        episode = self._snapshot.play
        if episode is None or episode.episode_id != episode_id:
            raise ValueError("Obsolete physical play episode")
        if episode.phase == "approach":
            self._snapshot = replace(
                self._snapshot,
                play=replace(
                    episode, phase="active", unit_started=self.state.lived_seconds
                ),
            )

    def complete_play_unit(
        self, episode_id: str, unit: int, *, visible: bool
    ) -> PhysicalPlayResult:
        episode = self._snapshot.play
        if (
            episode is None
            or episode.episode_id != episode_id
            or type(unit) is not int
            or unit != episode.completed_units + 1
            or episode.phase != "active"
            or not visible
            or self.state.sleeping
            or not math.isfinite(self.state.lived_seconds)
            or self.state.lived_seconds - episode.unit_started
            < BALANCE.number("stations", "play_unit_seconds")
        ):
            raise ValueError("Physical play unit has not visibly completed")
        gain = self.state.record_physical_play(
            episode.activity,
            f"physical:{episode_id}:{unit}",
            joint=episode.joint,
            previous_units=episode.completed_units,
            awarded_fun=episode.awarded_fun,
        )
        complete = unit >= BALANCE.integer("stations", "play_maximum_units")
        self._snapshot = replace(
            self._snapshot,
            play=None
            if complete
            else replace(
                episode,
                completed_units=unit,
                awarded_fun=episode.awarded_fun + gain,
                unit_started=self.state.lived_seconds,
            ),
            play_available_at=self.state.lived_seconds
            + BALANCE.number("stations", "play_cooldown_seconds"),
        )
        return PhysicalPlayResult(episode_id, unit, gain, complete)

    def cancel_play(self) -> None:
        self._snapshot = replace(self._snapshot, play=None)

    def autoplay_candidate(
        self, previous: str = "scratch_post"
    ) -> PhysicalActivity | None:
        if (
            self.state.fun >= BALANCE.number("stations", "play_seek_fun")
            or self.state.sleeping
            or self._snapshot.play is not None
            or self.state.energy < BALANCE.number("stations", "play_minimum_energy")
            or self.state.lived_seconds < self._snapshot.play_available_at
        ):
            return None
        choices = [("mouse_play", "play_mouse"), ("scratch_post", "play_tree")]
        if previous == "mouse_play":
            choices.reverse()
        for activity, station in choices:
            if self._accessible(station):
                return cast(PhysicalActivity, activity)
        return None
