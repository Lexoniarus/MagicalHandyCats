"""Sixth-need effects through real domain, session and persistence owners."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import patch

from magical_handy_cats.application.care_requests import choose_care_request
from magical_handy_cats.application.read_snapshot import snapshot_pet
from magical_handy_cats.application.storage_contracts import (
    StorageError,
    StorageFailureKind,
)
from magical_handy_cats.host.contracts import PendingSaveError
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.legacy_pet_codec import decode_legacy_pet
from magical_handy_cats.infrastructure.pet_codec import (
    decode_pet_state,
    encode_pet_state,
)
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.pet.balance import parse_balance
from magical_handy_cats.pet.care_actions import plan_care_action
from magical_handy_cats.pet.care_evidence import CareActivity
from magical_handy_cats.pet.care_result import CareEffect
from magical_handy_cats.pet.mood import NeedMoodFactors, calculate_need_mood_target
from magical_handy_cats.pet.moodlets import MoodletId
from magical_handy_cats.pet.needs import (
    NeedCondition,
    NeedLevels,
    assess_need_conditions,
)
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.pet.status_hints import StatusHint
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker

NOW = 1_800_000_000.0


class HygienePolicyTests(unittest.TestCase):
    def test_hygiene_is_a_detached_sixth_need(self) -> None:
        pet = PetState(updated_at=NOW)
        view = snapshot_pet(pet)
        self.assertEqual(pet.hygiene, 75)
        self.assertEqual(view.needs.hygiene, 75)
        self.assertEqual(len(view.needs.__dataclass_fields__), 7)
        with self.assertRaises(FrozenInstanceError):
            setattr(view, "hygiene", 0)
        self.assertEqual(pet.hygiene, 75)

    def test_grooming_is_pure_until_the_aggregate_commits(self) -> None:
        pet = PetState(hygiene=20, mood=40, updated_at=NOW)
        before = pet.capture_checkpoint()
        plan = plan_care_action(pet, "groom", now=NOW)
        self.assertEqual(pet.capture_checkpoint(), before)
        self.assertEqual(plan.needs.hygiene, 55)
        self.assertEqual(plan.needs.energy, 73)
        result = pet.interact("groom", now=NOW)
        self.assertEqual(result.effect, CareEffect.GROOMED)
        self.assertEqual(pet.hygiene, 55)
        self.assertEqual(pet.mood, 40)
        self.assertEqual(pet.friendship, before.friendship)
        self.assertEqual(
            (pet.satiety, pet.fun, pet.social, pet.affection), (75, 75, 75, 75)
        )
        evidence = pet.moodlets.care_evidence
        assert evidence is not None
        self.assertEqual(evidence.experiences[-1].activity, CareActivity.GROOMING)
        self.assertTrue(evidence.experiences[-1].pleasant)

    def test_satisfied_grooming_does_not_spend_energy_or_create_more_experiences(
        self,
    ) -> None:
        pet = PetState(hygiene=89, updated_at=NOW)
        pet.interact("groom", now=NOW)
        self.assertEqual(pet.hygiene, 100)
        before = pet.capture_checkpoint()
        for _ in range(5):
            self.assertEqual(
                pet.interact("groom", now=NOW).effect, CareEffect.GROOM_SATISFIED
            )
            self.assertEqual(pet.capture_checkpoint(), before)

    def test_grooming_respects_sleep_and_does_not_wake_the_cat(self) -> None:
        pet = PetState(hygiene=10, sleeping=True, updated_at=NOW)
        before = pet.capture_checkpoint()
        self.assertEqual(
            pet.interact("groom", now=NOW).effect, CareEffect.GROOM_SLEEPING
        )
        self.assertEqual(pet.capture_checkpoint(), before)

    def test_other_care_preserves_existing_hygiene(self) -> None:
        pet = PetState(hygiene=12, updated_at=NOW)
        for action in ("feed", "talk", "pet", "energy_drink"):
            pet.interact(action, now=NOW)
            self.assertEqual(pet.hygiene, 12)

    def test_awake_and_sleeping_decay_use_elapsed_time_and_stay_bounded(self) -> None:
        for sleeping, expected in ((False, 73), (True, 74.5)):
            with self.subTest(sleeping=sleeping):
                pet = PetState(sleeping=sleeping, updated_at=NOW)
                pet.advance(NOW + 3600)
                self.assertAlmostEqual(pet.hygiene, expected)
        pet = PetState(hygiene=0.5, updated_at=NOW)
        pet.advance(NOW + 3600)
        self.assertEqual(pet.hygiene, 0)
        pet.advance(NOW + 3600)
        self.assertEqual(pet.hygiene, 0)

    def test_one_long_interval_and_small_ticks_have_the_same_hygiene(self) -> None:
        coarse, fine = PetState(updated_at=NOW), PetState(updated_at=NOW)
        coarse.advance(NOW + 5 * 3600)
        for seconds in range(300, 5 * 3600 + 1, 300):
            fine.advance(NOW + seconds)
        self.assertAlmostEqual(coarse.hygiene, 65)
        self.assertAlmostEqual(coarse.hygiene, fine.hygiene)

    def test_low_hygiene_contributes_to_mood_and_semantic_care_advice(self) -> None:
        clean = calculate_need_mood_target(
            NeedMoodFactors(100, 100, 100, 100, 100, 100, 100)
        )
        dirty = calculate_need_mood_target(NeedMoodFactors(100, 100, 100, 100, 100, 0))
        self.assertAlmostEqual(clean, 80)
        self.assertLessEqual(dirty, 30)
        self.assertEqual(
            assess_need_conditions(NeedLevels(100, 100, 100, 100, 100, 30)),
            frozenset((NeedCondition.LOW_HYGIENE,)),
        )
        pet = PetState(hygiene=10, updated_at=NOW)
        self.assertEqual(choose_care_request(pet), "care_request_groom")
        self.assertEqual(pet.status_hint(), StatusHint.NEEDS_GROOMING)

    def test_neglected_hygiene_has_its_own_exposure_and_recovery(self) -> None:
        pet = PetState(hygiene=0, updated_at=NOW)
        pet.advance(NOW + 2 * 3600)
        self.assertTrue(any(b.critical[5] > 0 for b in pet.friendship_history.critical))
        self.assertTrue(
            any(e.definition_id == MoodletId.UNKEMPT for e in pet.moodlets.active)
        )
        pet.interact("groom", now=NOW + 7200)
        pet.interact("groom", now=NOW + 7200)
        pet.advance(NOW + 7200 + 60)
        episode = next(
            e for e in pet.moodlets.active if e.definition_id == MoodletId.UNKEMPT
        )
        self.assertIsNotNone(episode.recovery_since)
        self.assertGreater(pet.hygiene, 40)

    def test_legacy_json_defaults_only_the_missing_need(self) -> None:
        original = PetState(satiety=42, energy=61, hygiene=23, updated_at=NOW)
        raw = encode_pet_state(original)
        self.assertEqual(decode_pet_state(raw, now=NOW), original)
        del raw["hygiene"]
        raw["relationship"]["version"] = 1
        loaded = decode_legacy_pet(raw, now=NOW)
        self.assertEqual(loaded.hygiene, 75)
        self.assertEqual(
            loaded.capture_checkpoint(),
            replace(original.capture_checkpoint(), hygiene=75),
        )

    def test_present_invalid_legacy_hygiene_is_rejected(self) -> None:
        for value in (True, -1, 101, float("inf"), float("nan"), "50"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                decode_legacy_pet(dict(hygiene=value), now=NOW)

    def test_invalid_hygiene_balance_cannot_make_care_or_recovery_impossible(
        self,
    ) -> None:
        source = (
            Path(__file__).resolve().parents[1] / "magical_handy_cats/data/balance.json"
        )
        for section, key, value in (
            ("care", "groom_hygiene_gain", 0),
            ("care", "groom_satisfied_hygiene", 20),
            ("needs", "sleeping_hygiene_loss_per_hour", 3),
        ):
            raw = json.loads(source.read_text(encoding="utf-8"))
            raw[section][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                parse_balance(raw)


class HygieneSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cat.db"
        self.clock = FakeClock()

    def open_session(self) -> CatSession:
        return CatSession.open(
            self.path,
            clock=self.clock,
            worker=ManualSocialWorker(),
            rng=random.Random(7),
        )

    def test_grooming_is_durable_and_uses_the_existing_tickle_reaction(self) -> None:
        session = self.open_session()
        reply = session.perform_care("groom")
        self.assertEqual(reply.result.effect, CareEffect.GROOMED)
        self.assertEqual(reply.snapshot.pet.hygiene, 100)
        self.assertIsNotNone(reply.animation)
        assert reply.animation is not None
        self.assertEqual(reply.animation.id, "tickle")
        self.assertEqual(reply.animation.source, "Cats/Sprites/Tickle.png")
        self.assertTrue(reply.text)
        reopened = self.open_session()
        self.assertEqual(reopened.snapshot().pet.hygiene, 100)
        self.assertEqual(reopened.snapshot().pet.energy, 73)

    def test_ticks_care_and_reopening_do_not_consume_elapsed_hygiene_twice(
        self,
    ) -> None:
        session = self.open_session()
        # Isolate elapsed-time ownership from optional trips and body episodes.
        # Settings and deadlines are durable so reopening preserves the fixture.
        session.update_settings(
            auto_walk=False, auto_routine=False, spontaneous_talk=False,
        )
        session._activity.next_rest = session._activity.next_box = 100000
        session.save()
        self.clock.advance(3600)
        reopened = self.open_session()
        self.assertAlmostEqual(reopened.snapshot().pet.hygiene, 73)
        reopened.tick()
        reopened.perform_care("talk")
        self.assertAlmostEqual(reopened.snapshot().pet.hygiene, 73)
        self.assertAlmostEqual(self.open_session().snapshot().pet.hygiene, 73)

    def test_pending_grooming_save_retry_does_not_repeat_cost_or_credit(self) -> None:
        session = self.open_session()
        error = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        with patch.object(SqliteStateStore, "save", side_effect=error):
            with self.assertRaises(StorageError):
                session.perform_care("groom")
        before = session.snapshot().pet
        with self.assertRaises(PendingSaveError):
            session.perform_care("groom")
        reply = session.retry_save()
        assert reply is not None
        self.assertEqual(reply.snapshot.pet, before)
        self.assertEqual(self.open_session().snapshot().pet, before)

    def test_sleeping_session_refuses_grooming_without_ending_sleep(self) -> None:
        session = self.open_session()
        session.perform_care("sleep")
        before = session.snapshot().pet
        reply = session.perform_care("groom")
        self.assertEqual(reply.result.effect, CareEffect.GROOM_SLEEPING)
        self.assertEqual(reply.snapshot.pet, before)

    def test_forecast_includes_hygiene_without_mutating_the_session(self) -> None:
        session = self.open_session()
        session.update_settings(auto_routine=False)
        before = session.snapshot()
        messages = session.forecast(hours=24)
        self.assertIn("hygiene", {m.kind for m in messages})
        self.assertLessEqual(len(messages), 7)
        self.assertEqual(session.snapshot(), before)
