"""Mutable pet aggregate; rules commit effects without text or save formats."""

from __future__ import annotations

import random
import time
from copy import deepcopy
from dataclasses import replace
from typing import Any

from ..games.contracts import GameResult, GameResultDetails
from .balance import BALANCE
from .care_actions import (
    CareTransition,
    plan_care_action,
    resolve_care_time,
)
from .care_evidence import (
    CareActivity,
    CareExperience,
)
from .care_experiences import (
    allocate_experience_receipt,
    award_comeback,
    award_everyday_experience,
    complete_play_session,
    record_experience,
    record_personal_food,
    record_wish_experience,
)
from .care_result import CareEffect, CareResult
from .consumption import ConsumptionOrigin
from .cursor_experiences import apply_cursor_experience
from .food import (
    FoodActivity,
    FoodId,
    FoodState,
)
from .food_catalog import DEFAULT_CATALOG
from .food_wishes import (
    account_food_wish,
    begin_food_handover,
    food_wish_permission,
    recognize_food_handover,
    withdraw_food_handovers,
)
from .friendship import (
    apply_negative_event,
    begin_continuous_friendship,
    record_accepted_contact,
)
from .friendship_history import FriendshipHistory, FriendshipProgress
from .fun import GameExperience, calculate_game_session_fun
from .interaction_events import (
    CursorExperience,
    FoodConsumed,
    HelpfulInteraction,
    InteractionEvent,
    SocialCompletion,
)
from .interaction_rules import InteractionConsequences, apply_interaction_event
from .lifecycle import (
    SimulationStep,
    calculate_daily_routine,
    plan_pet_time,
)
from .moodlet_catalog import MOODLET_CATALOG
from .moodlets import (
    MoodletAttribution,
    MoodletCauseKind,
    MoodletId,
    MoodletOutcome,
    MoodletState,
    reinforce_moodlet,
)
from .needs import NeedLevels
from .progression import calculate_pet_progression
from .routine import TimeContext, context_at, due_meal
from .sleep import SleepContext, SleepEpisode, calculate_manual_sleep_transition
from .state_values import PetValues, PreparedItemConsumption
from .status_hints import StatusHint, choose_status_hint
from .value_rules import clamp_need_value
from .wish_catalog import WISH_CATALOG
from .wish_fulfillment import (
    fulfill_activity_wish,
    progress_game_wish,
)
from .wish_selection import replenish_wishes
from .wishes import (
    WishArea,
    WishContext,
    WishId,
    WishResolution,
    WishState,
    WishTargetKind,
    acknowledge_wish_expression,
    dismiss_wish,
    expire_wishes,
    set_wish_pinned,
)


class PetState:
    """Sole mutable aggregate, owning one immutable PetValues record."""

    __slots__ = ("_values", "__dict__")

    def __init__(
        self,
        satiety: float = BALANCE.number("initial", "satiety"),
        mood: float = BALANCE.number("initial", "mood"),
        energy: float = BALANCE.number("initial", "energy"),
        social: float = BALANCE.number("initial", "social"),
        affection: float = BALANCE.number("initial", "affection"),
        friendship: float = BALANCE.number("initial", "friendship"),
        friendship_day: str = "",
        friendship_gained_today: float = 0.0,
        care_types_today: list[str] | None = None,
        care_last_rewards: dict[str, float] | None = None,
        sleeping: bool = False,
        updated_at: float | None = None,
        meals_date: str = "",
        meals_today: list[str] | None = None,
        sleep_origin: str = "",
        auto_sleep_night: str = "",
        nap_until: float = 0.0,
        auto_nap_day: str = "",
        food: FoodState | None = None,
        fun: float = BALANCE.number("initial", "fun"),
        lived_seconds: float = 0.0,
        relationship: FriendshipHistory | None = None,
        sleep_episode: SleepEpisode | None = None,
        moodlets: MoodletState | None = None,
        wishes: WishState | None = None,
        hygiene: float = BALANCE.number("initial", "hygiene"),
        hydration: float = BALANCE.number("initial", "hydration"),
        hydration_since: float | None = 0.0,
        food_intake_available_at: float = 0.0,
        water_intake_available_at: float = 0.0,
    ) -> None:
        self._values = PetValues(
            satiety=satiety,
            mood=mood,
            energy=energy,
            social=social,
            hygiene=clamp_need_value(hygiene, BALANCE.number("initial", "hygiene")),
            hydration=clamp_need_value(
                hydration, BALANCE.number("initial", "hydration")
            ),
            hydration_since=hydration_since,
            food_intake_available_at=food_intake_available_at,
            water_intake_available_at=water_intake_available_at,
            affection=affection,
            friendship=friendship,
            friendship_day=friendship_day,
            friendship_gained_today=friendship_gained_today,
            care_types_today=tuple(care_types_today or ()),
            care_last_rewards=tuple((care_last_rewards or {}).items()),
            sleeping=sleeping,
            updated_at=time.time() if updated_at is None else updated_at,
            meals_date=meals_date,
            meals_today=tuple(meals_today or ()),
            sleep_origin=sleep_origin,
            auto_sleep_night=auto_sleep_night,
            nap_until=nap_until,
            auto_nap_day=auto_nap_day,
            food=FoodState() if food is None else food,
            fun=fun,
            lived_seconds=lived_seconds,
            sleep_episode=sleep_episode or SleepEpisode(),
            moodlets=(
                MoodletState(baseline=lived_seconds) if moodlets is None else moodlets
            ),
            wishes=WishState() if wishes is None else wishes,
            relationship=(
                FriendshipHistory(
                    baseline=lived_seconds, continuous_since=lived_seconds
                )
                if relationship is None
                else relationship
            ),
        )

    def __repr__(self) -> str:
        return f"PetState({self._values!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PetState):
            return NotImplemented
        return self._values == other._values

    def __deepcopy__(self, memo: dict[int, object]) -> PetState:
        copied = PetState()
        copied.restore_checkpoint(deepcopy(self._values, memo))
        memo[id(self)] = copied
        return copied

    def _change(self, **values: Any) -> None:
        """One aggregate-owned replacement, never a public field setter."""
        self._values = replace(self._values, **values)

    @property
    def care_types_today(self) -> list[str]:
        """Compatibility read: a detached list cannot mutate the aggregate."""
        return list(self._values.care_types_today)

    @property
    def care_last_rewards(self) -> dict[str, float]:
        """Compatibility read: return a detached mapping."""
        return dict(self._values.care_last_rewards)

    @property
    def meals_today(self) -> list[str]:
        """Compatibility read: a detached list cannot mutate the aggregate."""
        return list(self._values.meals_today)

    @property
    def needs(self) -> NeedLevels:
        """Detached seven-need read; mood and relationship remain separate."""
        return NeedLevels(
            self.satiety,
            self.energy,
            self.fun,
            self.social,
            self.affection,
            self.hygiene,
            self.hydration,
        )

    @property
    def satiety(self) -> float:
        return self._values.satiety

    @property
    def mood(self) -> float:
        return self._values.mood

    @property
    def energy(self) -> float:
        return self._values.energy

    @property
    def social(self) -> float:
        return self._values.social

    @property
    def hygiene(self) -> float:
        return self._values.hygiene

    @property
    def hydration(self) -> float:
        return self._values.hydration

    @property
    def hydration_since(self) -> float | None:
        return self._values.hydration_since

    @property
    def food_intake_available_at(self) -> float:
        return self._values.food_intake_available_at

    @property
    def water_intake_available_at(self) -> float:
        return self._values.water_intake_available_at

    def introduce_hydration(self, now: float) -> None:
        """Start a migrated need now, without attributing legacy neglect."""
        if self.hydration_since is None:
            self._change(hydration=75.0, hydration_since=now)

    @property
    def affection(self) -> float:
        return self._values.affection

    @property
    def friendship(self) -> float:
        return self._values.friendship

    @property
    def friendship_day(self) -> str:
        return self._values.friendship_day

    @property
    def friendship_gained_today(self) -> float:
        return self._values.friendship_gained_today

    @property
    def sleep_episode(self) -> SleepEpisode:
        return self._values.sleep_episode

    @property
    def sleeping(self) -> bool:
        return self._values.sleeping

    @property
    def updated_at(self) -> float:
        return self._values.updated_at

    @property
    def lived_seconds(self) -> float:
        """Durable elapsed axis for future histories, independent of wall jumps."""
        return self._values.lived_seconds

    @property
    def meals_date(self) -> str:
        return self._values.meals_date

    @property
    def sleep_origin(self) -> str:
        return self._values.sleep_origin

    @property
    def auto_sleep_night(self) -> str:
        return self._values.auto_sleep_night

    @property
    def nap_until(self) -> float:
        return self._values.nap_until

    @property
    def auto_nap_day(self) -> str:
        return self._values.auto_nap_day

    @property
    def food(self) -> FoodState:
        return self._values.food

    @property
    def fun(self) -> float:
        return self._values.fun

    @property
    def friendship_history(self) -> FriendshipHistory:
        return self._values.relationship

    @property
    def moodlets(self) -> MoodletState:
        """Immutable episode values, owned by the complete pet checkpoint."""
        return self._values.moodlets

    @property
    def wishes(self) -> WishState:
        """Immutable inner wishes; reading them neither expresses nor fulfills them."""
        return self._values.wishes

    @property
    def friendship_level(self) -> int:
        """Display level (1..10), derived from the durable 0..100 bond."""
        return min(10, 1 + int(self.friendship // 10))

    def _roll_meals(self, context: TimeContext) -> None:
        if self.meals_date != context.day_key:
            self._change(meals_date=context.day_key, meals_today=())

    def _set_needs(self, values: NeedLevels) -> None:
        """Commit validated need values together inside the pet aggregate."""
        self._change(
            satiety=values.satiety,
            energy=values.energy,
            fun=values.fun,
            social=values.social,
            affection=values.affection,
            hygiene=values.hygiene,
            hydration=values.hydration,
        )

    def update_daily_routine(
        self,
        context: TimeContext,
        *,
        allow_bedtime: bool = True,
        allow_nap: bool = False,
        interrupt_nap: bool = False,
        effort: float | None = None,
        sleep_context: SleepContext | None = None,
        automatic: bool = True,
    ) -> None:
        """Apply an evaluated sleep transition without exposing private hooks."""
        self._roll_meals(context)
        transition = calculate_daily_routine(
            self,
            context,
            allow_bedtime=allow_bedtime,
            allow_nap=allow_nap,
            interrupt_nap=interrupt_nap,
            effort=effort,
            sleep_context=sleep_context,
            automatic=automatic,
        )
        self._change(
            sleeping=transition.sleeping,
            sleep_origin=transition.sleep_origin,
            nap_until=transition.nap_until,
            auto_sleep_night=transition.auto_sleep_night,
            auto_nap_day=transition.auto_nap_day,
            sleep_episode=transition.episode,
        )

    def _advance_progression(
        self,
        end_elapsed: float,
        effort: float | None = None,
        food_activity: FoodActivity | None = None,
        *,
        observed: bool = True,
    ) -> None:
        """Commit the pure policy's immutable result as one aggregate update."""
        progress = calculate_pet_progression(
            self,
            end_elapsed,
            effort,
            food_activity=food_activity,
            observed=observed,
            relationship=FriendshipProgress(
                self.friendship,
                self.friendship_history,
                self.lived_seconds,
            ),
        )
        assert progress.relationship is not None
        relationship = progress.relationship
        if relationship.elapsed != progress.elapsed:
            raise ValueError("Relationship does not match the progression endpoint")
        needs = progress.needs
        self._change(
            satiety=needs.satiety,
            mood=progress.mood,
            energy=needs.energy,
            social=needs.social,
            affection=needs.affection,
            hygiene=needs.hygiene,
            hydration=needs.hydration,
            food=progress.food,
            fun=needs.fun,
            moodlets=progress.moodlets,
            friendship=relationship.points,
            relationship=relationship.history,
            lived_seconds=progress.elapsed,
            wishes=expire_wishes(self.wishes, elapsed=progress.elapsed),
            sleep_episode=(
                replace(
                    self.sleep_episode,
                    slept_seconds=(
                        self.sleep_episode.slept_seconds
                        + (progress.elapsed - self.lived_seconds)
                    ),
                )
                if self.sleeping
                else self.sleep_episode
            ),
        )

    def evaluate_wishes(self, context: WishContext, *, rng: random.Random) -> None:
        """Replenish current live desires; time reconstruction never calls this."""
        evidence = self.moodlets.care_evidence
        last_play = (
            next(
                (
                    e
                    for e in reversed(evidence.experiences)
                    if e.activity == CareActivity.PLAY
                ),
                None,
            )
            if evidence
            else None
        )
        self._change(
            wishes=replenish_wishes(
                self.wishes,
                elapsed=self.lived_seconds,
                sleeping=self.sleeping,
                needs=self.needs,
                context=replace(context, recent_play=last_play),
                definitions=WISH_CATALOG.definitions,
                rng=rng,
            )
        )

    def note_wish_expression(self, instance_id: int) -> None:
        """Record actual presentation without granting care or relationship credit."""
        self._change(
            wishes=acknowledge_wish_expression(
                self.wishes,
                instance_id,
                elapsed=self.lived_seconds,
            )
        )

    def set_wish_pinned(self, instance_id: int, pinned: bool) -> None:
        """Protect an existing wish; no care, speech or gameplay event is implied."""
        self._change(
            wishes=set_wish_pinned(
                self.wishes,
                instance_id,
                pinned,
                elapsed=self.lived_seconds,
            )
        )

    def dismiss_wish(self, instance_id: int) -> None:
        """Retire a wish neutrally without erasing any existing impression."""
        self._change(
            wishes=dismiss_wish(
                self.wishes,
                instance_id,
                elapsed=self.lived_seconds,
            )
        )

    def _apply_wish_resolution(
        self,
        resolution: WishResolution,
        *,
        personal: bool,
    ) -> None:
        """Commit retirement and its lasting impression without an instant bonus."""
        if (
            resolution.cause is not None
            and resolution.cause.wish is not None
            and WISH_CATALOG.definitions[
                WishId(resolution.cause.wish.definition_id)
            ].area
            == WishArea.FOOD
        ):
            resolution = replace(
                resolution,
                state=account_food_wish(
                    resolution.state,
                    resolution.cause.wish.instance_id,
                ),
            )
        if resolution.fulfilled is None:
            moodlets = self.moodlets
            if (
                resolution.cause is not None
                and resolution.cause.kind == MoodletCauseKind.WISH_FAILED
            ):
                food_failed = (
                    resolution.cause.wish is not None
                    and resolution.cause.wish.definition_id == WishId.AVOID_FOOD.value
                )
                cause = (
                    replace(resolution.cause, attribution=MoodletAttribution.USER)
                    if food_failed
                    else resolution.cause
                )
                moodlets = reinforce_moodlet(
                    moodlets,
                    MoodletId.FOOD_WISH_DISREGARDED
                    if food_failed
                    else MoodletId.DISAPPOINTED,
                    elapsed=self.lived_seconds,
                    definitions=MOODLET_CATALOG.definitions,
                    cause=cause,
                    attribution=cause.attribution,
                )
            self._change(wishes=resolution.state, moodlets=moodlets)
            if personal:
                self._change(moodlets=record_wish_experience(self.moodlets, resolution))
            return
        definition = resolution.fulfilled
        attribution = (
            MoodletAttribution.USER if personal else MoodletAttribution.AUTONOMOUS
        )
        moodlets = reinforce_moodlet(
            self.moodlets,
            definition.fulfillment_moodlet,
            elapsed=self.lived_seconds,
            definitions=MOODLET_CATALOG.definitions,
            level=definition.fulfillment_level,
            attribution=attribution,
            cause=(
                replace(resolution.cause, attribution=attribution)
                if resolution.cause is not None
                else None
            ),
        )
        self._change(wishes=resolution.state, moodlets=moodlets)
        if personal and resolution.cause is not None:
            self._change(moodlets=record_wish_experience(self.moodlets, resolution))

    def complete_social_experience(
        self,
        completion: SocialCompletion,
        *,
        arrangement_ready: bool = False,
    ) -> None:
        if (
            completion.started_at is not None
            and completion.started_at > self.lived_seconds
        ):
            return
        before = self.moodlets
        receipt = (
            f"social:{completion.sequence_id}"
            if completion.sequence_id is not None
            else None
        )
        if receipt is not None and not self._record_care_experience(
            CareExperience(
                receipt,
                self.lived_seconds,
                CareActivity.SOCIAL,
                MoodletOutcome.COMPLETED,
                WishArea.SOCIAL,
                WishTargetKind.SOCIAL,
                completion.category,
                pleasant=True,
            )
        ):
            return
        self.experience_interaction(
            HelpfulInteraction(
                completion.kind,
                arrangement_ready,
            )
        )
        if completion.wish_instance_id is not None:
            self._apply_wish_resolution(
                fulfill_activity_wish(
                    self.wishes,
                    WishArea.SOCIAL,
                    completion.category,
                    elapsed=self.lived_seconds,
                    definitions=WISH_CATALOG.definitions,
                    instance_id=completion.wish_instance_id,
                    event_id=receipt,
                    started_at=completion.started_at,
                    social_content=completion.content,
                ),
                personal=True,
            )
        if receipt is not None:
            evidence = self.moodlets.care_evidence
            assert evidence is not None
            event = next(e for e in evidence.experiences if e.receipt_id == receipt)
            self._change(
                moodlets=award_everyday_experience(
                    before,
                    self.moodlets,
                    event,
                    social_content=completion.content,
                )
            )

    def record_completed_game_round(
        self,
        *,
        game_id: str,
        round_id: str,
        outcome: GameResult,
    ) -> bool:
        """Retain one actual round fact for wish eligibility, even without a wish.

        This is not a session score, positive encounter or emotional reward.
        Later care qualification enriches the same owned evidence store.
        """
        return self._record_care_experience(
            CareExperience(
                f"play:{game_id}:{round_id}",
                self.lived_seconds,
                CareActivity.PLAY,
                MoodletOutcome(outcome),
                WishArea.GAMES,
                WishTargetKind.GAME,
                game_id,
            )
        )

    def _record_care_experience(self, event: CareExperience) -> bool:
        """Use the existing bounded evidence store for unique actual completions."""
        moodlets, recorded = record_experience(self.moodlets, event)
        self._change(moodlets=moodlets)
        return recorded

    def finish_game_round_experience(
        self,
        *,
        game_id: str,
        round_id: str,
        game_details: GameResultDetails | None = None,
    ) -> None:
        self._change(
            moodlets=award_comeback(
                self.moodlets,
                f"play:{game_id}:{round_id}",
                game_details=game_details,
            )
        )

    def complete_play_session(
        self,
        *,
        game_id: str,
        session_id: str,
        round_id: str,
        game_details: GameResultDetails | None = None,
    ) -> None:
        self._change(
            moodlets=complete_play_session(
                self.moodlets,
                game_id=game_id,
                session_id=session_id,
                last_receipt=f"play:{game_id}:{round_id}",
                elapsed=self.lived_seconds,
                game_details=game_details,
            )
        )

    def complete_wish_round(
        self,
        instance_id: int,
        *,
        game_id: str,
        session_id: str,
        round_id: str,
        started_at: float,
        outcome: GameResult,
        game_details: GameResultDetails | None = None,
    ) -> None:
        self._apply_wish_resolution(
            progress_game_wish(
                self.wishes,
                instance_id,
                game_id=game_id,
                session_id=session_id,
                round_id=round_id,
                started_at=started_at,
                elapsed=self.lived_seconds,
                outcome=outcome,
                definitions=WISH_CATALOG.definitions,
                game_details=game_details,
            ),
            personal=True,
        )

    def begin_food_handover(self, handover_id: str, *, object_id: str) -> None:
        """Application confirmed custody; capture context without inferring identity."""
        self._change(
            wishes=begin_food_handover(
                self.wishes,
                handover_id=handover_id,
                object_id=object_id,
                elapsed=self.lived_seconds,
                definitions=WISH_CATALOG.definitions,
            )
        )

    def recognize_food_handover(self, handover_id: str, food_id: str) -> None:
        """Actual identification settles the original gift, independently of eating."""
        self._apply_wish_resolution(
            recognize_food_handover(
                self.wishes,
                handover_id=handover_id,
                food_id=food_id,
                elapsed=self.lived_seconds,
                definitions=WISH_CATALOG.definitions,
            ),
            personal=True,
        )

    def withdraw_food_handovers(self, object_ids: frozenset[str]) -> None:
        self._change(wishes=withdraw_food_handovers(self.wishes, object_ids))

    def release_food_handovers(self, object_ids: frozenset[str]) -> None:
        """Consumed/permanently removed objects no longer need technical markers."""
        self._change(
            wishes=replace(
                self.wishes,
                food_handovers=tuple(
                    r
                    for r in self.wishes.food_handovers
                    if r.object_id not in object_ids
                ),
            )
        )

    def record_game_experience(
        self,
        experience: GameExperience,
        *,
        now: float,
        arrangement_ready: bool = False,
        previous_units: int = 0,
        awarded_fun: float = 0.0,
    ) -> float:
        """Commit one finished minigame, retaining no session statistics."""
        reward = calculate_game_session_fun(
            experience,
            self.fun,
            previous_units=previous_units,
            awarded_fun=awarded_fun,
        )
        if experience.completed_units == previous_units:
            return 0.0
        before = self.fun
        self._change(
            fun=clamp_need_value(self.fun + reward.fun_points, 0.0),
            energy=clamp_need_value(self.energy - reward.energy_cost, 0.0),
            social=clamp_need_value(self.social + reward.social_gain, 0.0),
        )
        self._record_accepted_contact("play", now)
        if (
            previous_units
            < BALANCE.integer(
                "friendship",
                "minimum_play_rounds",
            )
            <= experience.completed_units
        ):
            self.experience_interaction(HelpfulInteraction("play", arrangement_ready))
        return self.fun - before

    def record_physical_play(
        self,
        activity: str,
        receipt: str,
        *,
        joint: bool,
        previous_units: int,
        awarded_fun: float,
    ) -> float:
        """Settle a real physical unit without pretending it is a board game."""
        if activity not in ("mouse_play", "scratch_post"):
            raise ValueError("Unknown physical activity")
        if joint and not self._record_care_experience(
            CareExperience(
                receipt,
                self.lived_seconds,
                CareActivity.PLAY,
                MoodletOutcome.COMPLETED,
                WishArea.PHYSICAL_PLAY,
                WishTargetKind.CARE,
                activity,
                pleasant=True,
            )
        ):
            return 0.0
        from .fun import completed_unit_reward_fraction

        fraction = completed_unit_reward_fraction(
            previous_units + 1
        ) - completed_unit_reward_fraction(previous_units)
        taper = (
            BALANCE.number("fun", "reward_fraction_at_full_fun")
            if self.fun >= BALANCE.number("fun", "high_fun_threshold")
            else 1
        )
        gain = min(
            100 - self.fun,
            max(
                0.0, BALANCE.number("fun", "maximum_fun_gain_per_session") - awarded_fun
            ),
            BALANCE.number("stations", "play_fun_gain") * fraction * taper,
        )
        self._change(
            fun=clamp_need_value(self.fun + gain),
            energy=clamp_need_value(
                self.energy - BALANCE.number("stations", "play_energy_cost")
            ),
            social=clamp_need_value(
                self.social
                + (BALANCE.number("stations", "play_joint_social_gain") if joint else 0)
            ),
        )
        if joint:
            if (
                previous_units
                < BALANCE.integer("friendship", "minimum_play_rounds")
                <= previous_units + 1
            ):
                self.experience_interaction(HelpfulInteraction("play", True))
            self._record_accepted_contact("play", self.updated_at)
            self._apply_wish_resolution(
                fulfill_activity_wish(
                    self.wishes,
                    WishArea.PHYSICAL_PLAY,
                    activity,
                    elapsed=self.lived_seconds,
                    definitions=WISH_CATALOG.definitions,
                    event_id=receipt,
                ),
                personal=True,
            )
        return gain

    def advance(
        self,
        now: float,
        *,
        auto_routine: bool = False,
        allow_bedtime: bool | None = None,
        allow_nap: bool = False,
        interrupt_nap: bool = False,
        effort: float | None = None,
        elapsed_seconds: float | None = None,
        food_activity: FoodActivity | None = None,
        sleep_context: SleepContext | None = None,
        observed: bool = True,
    ) -> None:
        """Execute all elapsed time; only recent observations affect its tail."""
        steps = plan_pet_time(
            self.updated_at,
            now,
            auto_routine=auto_routine or bool(self.sleep_episode.kind) or self.sleeping,
            effort=effort,
            elapsed_seconds=elapsed_seconds,
            elapsed_start=self.lived_seconds,
            food_activity=food_activity,
        )
        if steps is None:
            return
        observation = sleep_context or SleepContext.permissions(
            allow_bedtime,
            allow_nap,
            interrupt_nap,
        )
        for step in steps:
            if not observed:
                step = replace(step, observed=False)
            self._apply_time_step(
                step,
                auto_routine=auto_routine,
                sleep_context=(
                    observation.earlier(max(0, now - step.wall_end))
                    if step.observed
                    else observation.unobserved()
                ),
            )
        self.finish_time_advance(
            now,
            lived_seconds=steps.elapsed_end,
            auto_routine=auto_routine,
            sleep_context=observation,
        )

    def advance_time_step(
        self,
        step: SimulationStep,
        *,
        auto_routine: bool,
        sleep_context: SleepContext,
    ) -> None:
        """Expose the completed boundary for application-owned resource effects."""
        self._apply_time_step(
            step,
            auto_routine=auto_routine,
            sleep_context=sleep_context,
        )
        self._update_sleep_endpoint(step.wall_end, auto_routine, sleep_context)

    def _apply_time_step(
        self,
        step: SimulationStep,
        *,
        auto_routine: bool,
        sleep_context: SleepContext,
    ) -> None:
        """Apply one planned interval without planning or initializing history."""
        if self.lived_seconds != step.elapsed_start:
            raise ValueError("Time step does not start at the pet checkpoint")
        if step.context is not None:
            self.update_daily_routine(
                step.context,
                automatic=auto_routine,
                sleep_context=sleep_context.earlier(step.seconds),
            )
        self._advance_progression(
            step.elapsed_end, step.effort, step.food_activity, observed=step.observed
        )
        self._change(updated_at=step.wall_end)

    def _update_sleep_endpoint(
        self,
        now: float,
        automatic: bool,
        context: SleepContext,
    ) -> None:
        self._roll_meals(context_at(now))
        if automatic or self.sleep_episode.kind or self.sleeping:
            self.update_daily_routine(
                context_at(now),
                automatic=automatic,
                sleep_context=context,
            )

    def finish_time_advance(
        self,
        now: float,
        *,
        lived_seconds: float,
        auto_routine: bool,
        sleep_context: SleepContext,
    ) -> None:
        """Verify the shared endpoint before finalizing calendar/legacy metadata."""
        if self.lived_seconds != lived_seconds:
            raise ValueError("Completed time plan does not match the pet checkpoint")
        self._update_sleep_endpoint(now, auto_routine, sleep_context)
        self._change(
            updated_at=now,
            wishes=expire_wishes(self.wishes, elapsed=lived_seconds),
            relationship=begin_continuous_friendship(
                self.friendship_history, lived_seconds
            ),
        )

    def experience_cursor(self, event: CursorExperience) -> None:
        """Record qualified impressions at the already-advanced lifecycle endpoint."""
        self._change(
            moodlets=apply_cursor_experience(
                self.moodlets,
                event,
                elapsed=self.lived_seconds,
                definitions=MOODLET_CATALOG.definitions,
            )
        )

    def experience_interaction(self, event: InteractionEvent) -> bool:
        """Commit a perceived fact; continuing emotions never repeat direct loss."""
        effects = apply_interaction_event(
            self.moodlets,
            event,
            elapsed=self.lived_seconds,
            definitions=MOODLET_CATALOG.definitions,
        )
        self._commit_interaction(effects)
        return effects.refused

    def _commit_interaction(self, effects: InteractionConsequences) -> None:
        changes: dict[str, Any] = {"moodlets": effects.moodlets}
        if effects.penalty_kind:
            friendship = apply_negative_event(
                self,
                effects.penalty_kind,
                effects.penalty_points,
            )
            changes.update(
                friendship=friendship.points, relationship=friendship.history
            )
        self._change(**changes)

    def apply_object_withholding(self, loss: float) -> float:
        """Commit a bounded application decision without manufacturing care."""
        return self.apply_relationship_penalty("withholding", loss)

    def apply_relationship_penalty(self, kind: str, loss: float) -> float:
        previous = self.friendship
        progress = apply_negative_event(self, kind, loss)
        self._change(friendship=progress.points, relationship=progress.history)
        return previous - self.friendship

    def _record_accepted_contact(self, action: str, stamp: float) -> None:
        """Commit personal contact without reviving the retired reward ledger."""
        progress = record_accepted_contact(self, action, stamp)
        if progress is not None:
            self._change(relationship=progress.history)

    def interact(
        self,
        action: str,
        *,
        now: float | None = None,
        food_id: FoodId | None = None,
        sleep_context: SleepContext | None = None,
    ) -> CareResult:
        """Commit one care transition and its friendship reward atomically."""
        stamp = resolve_care_time(now)
        transition = plan_care_action(
            self,
            action,
            now=stamp,
            food_id=food_id,
        )
        was_sleeping = self.sleeping
        result = self._apply_care_transition(transition, stamp)
        if transition.changed:
            if action == "sleep":
                decision = calculate_manual_sleep_transition(
                    sleeping=not transition.sleeping,
                    elapsed=self.lived_seconds,
                    wall=stamp,
                    context=sleep_context or SleepContext(),
                )
                self._change(sleeping=decision.sleeping, sleep_episode=decision.episode)
            elif was_sleeping or self.sleep_episode.kind:
                self._change(
                    sleep_episode=SleepEpisode(
                        protect_until=self.lived_seconds
                        + BALANCE.number(
                            "sleep",
                            "manual_protection_seconds",
                        ),
                    )
                )
        return result

    def begin_sleep_care(self, *, search: bool) -> None:
        """Enter one bounded awake break without resetting the sleep episode."""
        self._change(
            sleeping=False,
            sleep_origin="",
            sleep_episode=replace(
                self.sleep_episode,
                care_break=True,
                search_until=self.lived_seconds
                + BALANCE.number("sleep", "search_seconds")
                if search
                else self.lived_seconds,
            ),
        )

    def note_sleep_intake(self) -> None:
        if self.sleep_episode.care_break:
            self._change(
                sleep_episode=replace(
                    self.sleep_episode,
                    intake_until=self.lived_seconds
                    + BALANCE.number(
                        "sleep",
                        "portion_seconds",
                    ),
                )
            )

    def end_sleep_care(
        self,
        *,
        failed: bool,
        sources: tuple[str, ...] = (),
    ) -> None:
        self._change(
            sleeping=True,
            sleep_episode=replace(
                self.sleep_episode,
                care_break=False,
                search_until=0,
                intake_until=0,
                food_failed=failed,
                failed_food_sources=sources if failed else (),
            ),
        )

    def consume_item(
        self,
        item_id: str,
        origin: ConsumptionOrigin,
        *,
        now: float,
        object_id: str | None = None,
    ) -> CareResult | None:
        """Use canonical nutrition; autonomous intake is not human attention."""
        if self.sleeping:
            return None
        action = (
            "energy_drink"
            if item_id == "energy_drink"
            else "water"
            if item_id == "water"
            else "feed"
        )
        transition = plan_care_action(
            self,
            action,
            now=now,
            food_id=item_id if action == "feed" else None,
            food_permission=food_wish_permission(
                self.wishes,
                item_id,
                elapsed=self.lived_seconds,
                definitions=WISH_CATALOG.definitions,
                object_id=object_id,
                personal=origin == ConsumptionOrigin.HANDOVER,
            ),
        )
        if origin == ConsumptionOrigin.AUTONOMOUS:
            transition = replace(
                transition,
                contact_action=None,
                needs=replace(transition.needs, social=self.social),
            )
        return self._apply_care_transition(
            transition,
            now,
            personal=origin == ConsumptionOrigin.HANDOVER,
            object_id=object_id,
        )

    def capture_checkpoint(self) -> PetValues:
        """The already immutable complete value is a safe independent capture."""
        return self._values

    def restore_checkpoint(self, checkpoint: PetValues) -> None:
        """Restore owned values without replacing this live PetState identity."""
        self._values = checkpoint

    def begin_cat_nap(self) -> None:
        """Spatial owner has confirmed a safe rest contact."""
        if not self.sleeping:
            from .sleep import SleepEpisode, sleep_setting

            self._change(sleeping=True, sleep_episode=SleepEpisode(
                "nap", self.lived_seconds, 0,
                self.updated_at + sleep_setting("nap_seconds"),
            ))

    def prepare_item_consumption(
        self,
        item_id: str,
        origin: ConsumptionOrigin,
        *,
        now: float,
        object_id: str | None = None,
    ) -> PreparedItemConsumption | None:
        """Plan a complete consumption transition without mutating this pet."""
        working = deepcopy(self)
        result = working.consume_item(item_id, origin, now=now, object_id=object_id)
        if result is None or result.consumed_item_id is None:
            return None
        return PreparedItemConsumption(working.capture_checkpoint(), result)

    def restore_values(self, snapshot: PetState) -> None:
        """Compatibility for existing callers until the stage-seven migration."""
        self.restore_checkpoint(snapshot.capture_checkpoint())

    def anchor_live_session(self, now: float) -> None:
        """Rebase wall time without resetting the durable elapsed axis."""
        self._change(
            updated_at=now,
            relationship=begin_continuous_friendship(
                self.friendship_history,
                self.lived_seconds,
            ),
        )

    def _apply_care_transition(
        self,
        transition: CareTransition,
        stamp: float,
        *,
        personal: bool = True,
        object_id: str | None = None,
    ) -> CareResult:
        if transition.interaction is not None:
            self._commit_interaction(transition.interaction)
        if not transition.changed:
            return transition.result
        self._set_needs(transition.needs)
        self._change(
            sleeping=transition.sleeping,
            sleep_origin=transition.sleep_origin,
            nap_until=transition.nap_until,
            auto_sleep_night=transition.auto_sleep_night,
        )
        if transition.food is not None:
            self._change(food=transition.food)
        if (
            self.meals_date != transition.meals_date
            or tuple(self.meals_today) != transition.meals_today
        ):
            self._change(
                meals_date=transition.meals_date,
                meals_today=transition.meals_today,
            )
        if transition.contact_action is not None:
            self._record_accepted_contact(
                transition.contact_action,
                stamp,
            )
        if transition.result.effect == CareEffect.GROOMED:
            self.experience_interaction(HelpfulInteraction("grooming"))
            if personal:
                moodlets, receipt = allocate_experience_receipt(
                    self.moodlets,
                    elapsed=self.lived_seconds,
                    prefix="grooming",
                )
                self._change(moodlets=moodlets)
                self._record_care_experience(
                    CareExperience(
                        receipt,
                        self.lived_seconds,
                        CareActivity.GROOMING,
                        MoodletOutcome.COMPLETED,
                        pleasant=True,
                    )
                )
        if transition.result.effect == CareEffect.WATER_CONSUMED:
            self._change(
                water_intake_available_at=self.lived_seconds
                + BALANCE.number("stations", "intake_cooldown_seconds")
            )
            self._apply_wish_resolution(
                fulfill_activity_wish(
                    self.wishes,
                    WishArea.WATER,
                    "water",
                    elapsed=self.lived_seconds,
                    definitions=WISH_CATALOG.definitions,
                    object_id=object_id,
                ),
                personal=personal,
            )
        if transition.result.food_consumed:
            self._change(
                food_intake_available_at=self.lived_seconds
                + BALANCE.number("stations", "intake_cooldown_seconds")
            )
            assert transition.result.food_id is not None
            self.experience_interaction(
                FoodConsumed(
                    transition.result.food_id,
                    personal,
                )
            )
            if DEFAULT_CATALOG.foods[transition.result.food_id].category == "meal":
                self.experience_interaction(HelpfulInteraction("meal"))
            if transition.wish_instance_id is not None:
                self._apply_wish_resolution(
                    fulfill_activity_wish(
                        self.wishes,
                        WishArea.FOOD,
                        transition.result.food_id,
                        elapsed=self.lived_seconds,
                        definitions=WISH_CATALOG.definitions,
                        object_id=object_id,
                        instance_id=transition.wish_instance_id,
                    ),
                    personal=personal,
                )
            if personal:
                self._change(
                    moodlets=record_personal_food(
                        self.moodlets,
                        food_id=transition.result.food_id,
                        elapsed=self.lived_seconds,
                        object_id=object_id,
                        wish_instance_id=transition.wish_instance_id,
                        repetitive=transition.result.effect == CareEffect.FOOD_REPEAT,
                    )
                )
            if object_id is not None:
                self.release_food_handovers(frozenset((object_id,)))
        elif transition.result.affection_accepted:
            before = self.moodlets
            self.experience_interaction(HelpfulInteraction("petting"))
            if transition.wish_instance_id is not None:
                self._apply_wish_resolution(
                    fulfill_activity_wish(
                        self.wishes,
                        WishArea.AFFECTION,
                        "pet",
                        elapsed=self.lived_seconds,
                        definitions=WISH_CATALOG.definitions,
                        instance_id=transition.wish_instance_id,
                    ),
                    personal=personal,
                )
            if personal and transition.result.effect == CareEffect.AFFECTION:
                if transition.wish_instance_id is not None:
                    receipt = f"wish:{transition.wish_instance_id}:fulfilled"
                else:
                    moodlets, receipt = allocate_experience_receipt(
                        self.moodlets,
                        elapsed=self.lived_seconds,
                        prefix="petting",
                    )
                    self._change(moodlets=moodlets)
                event = CareExperience(
                    receipt,
                    self.lived_seconds,
                    CareActivity.PETTING,
                    MoodletOutcome.COMPLETED,
                    WishArea.AFFECTION,
                    WishTargetKind.CARE,
                    "pet",
                    pleasant=True,
                )
                self._record_care_experience(event)
                self._change(
                    moodlets=award_everyday_experience(
                        before,
                        self.moodlets,
                        event,
                    )
                )
        return transition.result

    def due_meal(self, context: TimeContext) -> str | None:
        """Return the due meal ID, or None when only snacks remain."""
        return due_meal(
            context,
            meals_date=self.meals_date,
            meals_today=self.meals_today,
        )

    def status_hint(self, context: TimeContext | None = None) -> StatusHint:
        """Return the semantic status hint, not a language-specific sentence."""
        return choose_status_hint(self, context)
