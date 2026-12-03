"""Pure domain decisions and PetState-owned mutation regression coverage."""

from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime

from magical_handy_cats.infrastructure.pet_codec import encode_pet_state
from magical_handy_cats.pet.care_actions import (
    CareTransition,
    plan_care_action,
)
from magical_handy_cats.pet.friendship import (
    record_accepted_contact,
)
from magical_handy_cats.pet.lifecycle import (
    calculate_daily_routine,
    plan_pet_time,
)
from magical_handy_cats.pet.progression import calculate_pet_progression
from magical_handy_cats.pet.routine import context_at
from magical_handy_cats.pet.state import PetState

START = datetime(2026, 10, 12, 12).timestamp()


class DomainTransitionTests(unittest.TestCase):
    def test_care_plans_do_not_mutate_pet_or_saved_history(self) -> None:
        for action in ("pet", "talk", "feed", "play", "sleep", "energy_drink"):
            with self.subTest(action=action):
                state = PetState(
                    updated_at=START,
                    satiety=22,
                    mood=30,
                    energy=65,
                    social=25,
                    affection=35,
                    friendship=60,
                )
                before = encode_pet_state(state)
                transition = plan_care_action(state, action, now=START)
                self.assertIsInstance(transition, CareTransition)
                self.assertEqual(encode_pet_state(state), before)
                with self.assertRaises(FrozenInstanceError):
                    setattr(transition, "changed", False)

    def test_rejected_care_preserves_every_field_even_during_sleep(self) -> None:
        for action, energy in (("play", 4), ("energy_drink", 100)):
            with self.subTest(action=action):
                state = PetState(
                    energy=energy,
                    sleeping=True,
                    sleep_origin="manual",
                    updated_at=START,
                )
                before = encode_pet_state(state)
                plan = plan_care_action(state, action, now=START)
                self.assertFalse(plan.changed)
                self.assertEqual(state.interact(action, now=START), plan.result)
                self.assertEqual(encode_pet_state(state), before)

    def test_need_and_friendship_evaluations_are_pure(self) -> None:
        state = PetState(
            updated_at=START,
            friendship=40,
            affection=25,
            social=18,
        )
        previous = encode_pet_state(state)
        needs = calculate_pet_progression(state, 3600, effort=0.9)
        friendship = record_accepted_contact(state, "pet", START)
        self.assertEqual(encode_pet_state(state), previous)
        self.assertNotEqual(needs.needs.energy, state.energy)
        with self.assertRaises(FrozenInstanceError):
            setattr(needs.needs, "fun", 0)
        self.assertEqual(
            set(needs.needs.__dataclass_fields__),
            {
                "satiety",
                "energy",
                "fun",
                "social",
                "affection",
                "hygiene",
                "hydration",
            },
        )
        self.assertIsNotNone(friendship)
        assert friendship is not None
        self.assertEqual(friendship.points, state.friendship)

    def test_invalid_endpoint_preserves_the_pure_need_result(self) -> None:
        state = PetState(updated_at=START)
        baseline = calculate_pet_progression(state, 0)
        for duration in (-1, float("nan"), float("inf")):
            with self.subTest(endpoint=duration):
                self.assertEqual(calculate_pet_progression(state, duration), baseline)

    def test_need_policy_and_aggregate_use_identical_values(self) -> None:
        for sleeping in (True, False):
            for effort in (None, 0.0, 1.0):
                with self.subTest(sleeping=sleeping, effort=effort):
                    state = PetState(
                        satiety=60,
                        mood=40,
                        energy=50,
                        social=15,
                        affection=18,
                        sleeping=sleeping,
                        sleep_origin="manual" if sleeping else "",
                        updated_at=START,
                    )
                    before = encode_pet_state(state)
                    expected = calculate_pet_progression(state, 1800, effort)
                    self.assertEqual(encode_pet_state(state), before)
                    state._advance_progression(1800, effort)
                    self.assertEqual(state.food, expected.food)
                    self.assertEqual(state.mood, expected.mood)
                    for key in ("satiety", "fun", "energy", "social", "affection"):
                        with self.subTest(need=key):
                            self.assertAlmostEqual(
                                getattr(state, key),
                                getattr(expected.needs, key),
                            )

    def test_friendship_transition_matches_aggregate_history(self) -> None:
        state = PetState(
            friendship=20,
            affection=30,
            updated_at=START,
        )
        original = encode_pet_state(state)
        decision = record_accepted_contact(state, "pet", START)
        self.assertIsNotNone(decision)
        assert decision is not None
        self.assertEqual(encode_pet_state(state), original)
        state._record_accepted_contact("pet", START)
        self.assertEqual(state.friendship, decision.points)
        self.assertEqual(state.friendship_history, decision.history)
        self.assertEqual(
            state.friendship_gained_today,
            sum(e.amount for e in decision.history.rewards),
        )
        unchanged = encode_pet_state(state)
        state._record_accepted_contact("pet", START + 10)
        self.assertEqual(encode_pet_state(state), unchanged)

    def test_timeline_plan_never_modifies_state(self) -> None:
        state = PetState(updated_at=START, energy=20)
        before = encode_pet_state(state)
        clock = context_at(START + 3600)
        transition = calculate_daily_routine(state, clock, allow_nap=True)
        steps = plan_pet_time(
            state.updated_at,
            START + 3600,
            auto_routine=True,
            effort=0.8,
        )
        self.assertIsNotNone(steps)
        assert steps is not None
        self.assertIsNotNone(next(iter(steps), None))
        self.assertEqual(encode_pet_state(state), before)
        self.assertTrue(transition.sleeping)
        self.assertFalse(state.sleeping)

    def test_routine_policy_matches_aggregate_transition(self) -> None:
        for auto in (True, False):
            with self.subTest(auto_routine=auto):
                state = PetState(updated_at=START, energy=45)
                steps = plan_pet_time(
                    state.updated_at,
                    START + 3600,
                    auto_routine=auto,
                    effort=0.85,
                )
                self.assertIsNotNone(steps)
                state.advance(START + 3600, auto_routine=auto, effort=0.85)
                self.assertEqual(state.updated_at, START + 3600)
        context = context_at(START + 12 * 3600)
        state = PetState(updated_at=START)
        planned = calculate_daily_routine(state, context, allow_bedtime=True)
        state.update_daily_routine(context, allow_bedtime=True)
        self.assertEqual(state.sleeping, planned.sleeping)
        self.assertEqual(state.sleep_origin, planned.sleep_origin)

    def test_invalid_time_never_mutates_pet(self) -> None:
        state = PetState(updated_at=START)
        before = encode_pet_state(state)
        self.assertIsNone(plan_pet_time(START, float("nan")))
        state.advance(float("nan"))
        self.assertEqual(encode_pet_state(state), before)


if __name__ == "__main__":
    unittest.main()
