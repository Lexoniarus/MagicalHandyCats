"""Real Cat attention binding, durable quiet periods and unresolved survival needs."""

from __future__ import annotations

import json
import random
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

from magical_handy_cats.application.care_requests import choose_care_request
from magical_handy_cats.application.cat_behavior import CatBehavior
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.pet.animation.idle_emote import choose_idle_emote
from magical_handy_cats.pet.balance import BALANCE
from magical_handy_cats.pet.state import PetState
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class CatAttentionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = FakeClock()
        self.path = self.folder / "cat.db"
        self.session = self.open()
        self.session.update_settings(
            auto_walk=False, auto_routine=False, spontaneous_talk=True,
        )
        self.healthy()
        self.empty_bowls()
        # Isolate the new care-request clock from the separate authored ambient
        # comment/wish clock; the normal tick and real text player still run.
        self.session._next_comment = float("inf")

    def open(self) -> CatSession:
        return CatSession.open(self.path, clock=self.clock,
                               worker=ManualSocialWorker(), rng=random.Random(7))

    def healthy(self, **changes: Any) -> None:
        values: dict[str, Any] = {
            "satiety": 100, "hydration": 100, "energy": 100,
            "hygiene": 100, "social": 100, "affection": 100,
            "fun": 100, "mood": 75,
        }
        self.session._state.restore_checkpoint(replace(
            self.session._state.capture_checkpoint(), **{**values, **changes},
        ))

    def empty_bowls(self) -> None:
        self.session._stations.restore(replace(
            self.session._stations.snapshot(), food=(), water=(),
        ))

    def tick(self, seconds: float = .25) -> None:
        self.clock.advance(seconds)
        self.session.tick()

    def test_each_of_seven_needs_selects_its_existing_authored_request(self) -> None:
        cases = (
            ("hydration", 45, "care_request_water"),
            ("satiety", 45, "care_request_feed"),
            ("hygiene", 45, "care_request_groom"),
            ("social", 45, "care_request_talk"),
            ("affection", 45, "care_request_pet"),
            ("fun", 45, "care_request_play"),
            ("energy", 25, "tired"),
        )
        for index, (need, value, expected) in enumerate(cases):
            with self.subTest(need=need):
                if index:
                    self.session.close()
                    self.path = self.folder / f"{need}.db"
                    self.session = self.open()
                    self.session.update_settings(
                        auto_walk=False, auto_routine=False, spontaneous_talk=True,
                    )
                    self.empty_bowls()
                    self.session._next_comment = float("inf")
                self.healthy(**{need: value})
                before = self.session._state.friendship_history
                self.tick()
                self.assertEqual(self.session._playback.player.event, expected)
                self.assertTrue(self.session.speech_snapshot().text)
                after = self.session._state.friendship_history
                self.assertEqual((after.last_contact, after.rewards, after.eligible),
                                 (before.last_contact, before.rewards, before.eligible))
                self.assertGreater(self.session._behavior.next_care_request,
                                   self.session._state.lived_seconds)
                self.assertFalse(self.session._playback._unshown)

    def test_tired_request_uses_only_canonical_twenty_five_boundary(self) -> None:
        pet = PetState(energy=26, satiety=100, hydration=100, hygiene=100,
                       social=100, affection=100, fun=100)
        self.assertIsNone(choose_care_request(pet))
        pet.restore_checkpoint(replace(pet.capture_checkpoint(), energy=25))
        self.assertEqual(choose_care_request(pet), "tired")
        pet.restore_checkpoint(replace(pet.capture_checkpoint(), sleeping=True))
        self.assertIsNone(choose_care_request(pet))

    def test_deliberate_contact_replaces_an_incidental_need_request(self) -> None:
        self.healthy(social=45)
        self.tick()
        self.assertEqual(self.session._playback.player.event, "care_request_talk")
        self.assertTrue(self.session._playback.player.interruptible)
        previous = self.session.speech_snapshot()
        self.session.contact()
        current = self.session.speech_snapshot()
        self.assertNotEqual(current.id, previous.id)
        self.assertTrue((self.session._playback.player.event or "").startswith(
            "click_"
        ))
        self.assertTrue(current.text or current.emote)

    def test_menu_defers_request_without_spending_the_unseen_cooldown(self) -> None:
        self.healthy(hydration=10)
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_pause"},
        )
        deadline = self.session._behavior.next_care_request
        self.tick(10)
        self.assertEqual(self.session.speech_snapshot().text, "")
        self.assertEqual(self.session._behavior.next_care_request, deadline)
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_resume"},
        )
        self.tick()
        self.assertEqual(self.session._playback.player.event, "care_request_water")

    def test_lowest_actual_need_wins_with_stable_tie_priority(self) -> None:
        self.healthy(hydration=45, satiety=45, energy=25, hygiene=10)
        self.assertEqual(choose_care_request(self.session._state), "care_request_groom")
        self.healthy(hydration=20, satiety=20, energy=25)
        self.assertEqual(choose_care_request(self.session._state), "care_request_water")

    def test_empty_water_requests_help_without_play_or_fake_intake(self) -> None:
        self.session.update_settings(auto_walk=True)
        self.healthy(hydration=10, fun=20)
        self.session._behavior.next_roam = 0
        before = self.session._stations.snapshot()
        self.tick()
        self.assertEqual(self.session._playback.player.event, "care_request_water")
        for _ in range(40):
            self.tick()
        self.assertIsNone(self.session._spatial.episode)
        self.assertIsNone(self.session._stations.snapshot().play)
        self.assertEqual(self.session._stations.snapshot().water, before.water)
        self.assertEqual(self.session._stations.snapshot().food, before.food)
        self.assertLessEqual(self.session._state.hydration, 10)
        self.assertLessEqual(self.session._state.fun, 20)

    def test_critical_empty_water_interrupts_uncredited_autonomous_play(self) -> None:
        self.session.update_settings(auto_walk=True, spontaneous_talk=False)
        self.healthy(fun=20)
        for _ in range(40):
            self.tick()
            if self.session._toy.active:
                break
            if (self.session._toy.physical_presentation()
                or self.session._spatial.physical_presentation()) is not None:
                break
        self.assertTrue(self.session._toy.active
                        or self.session._spatial.physical_presentation() is not None)
        self.healthy(hydration=10, fun=20)
        before = self.session._state.friendship_history
        for _ in range(40):
            self.tick()
        self.assertIsNone(self.session._stations.snapshot().play)
        self.assertIsNone(self.session._spatial.episode)
        self.assertLessEqual(self.session._state.fun, 20)
        after = self.session._state.friendship_history
        self.assertEqual((after.last_contact, after.rewards, after.eligible),
                         (before.last_contact, before.rewards, before.eligible))

    def test_request_cooldown_survives_a_cold_clock_epoch(self) -> None:
        self.healthy(hydration=10)
        self.tick()
        deadline = self.session._behavior.next_care_request
        spoken = self.session._behavior.next_spoken
        self.session.close()
        self.clock = FakeClock(wall=self.clock.wall, uptime=2)
        self.session = self.open()
        self.session._next_comment = float("inf")
        self.session._behavior.next_idle_emote = 100000
        self.assertEqual(self.session._behavior.next_care_request, deadline)
        self.assertEqual(self.session._behavior.next_spoken, spoken)
        self.tick(90)
        self.assertIsNone(self.session._playback.player.event)
        self.tick(deadline - self.session._state.lived_seconds + 1)
        self.assertEqual(self.session._playback.player.event, "care_request_water")

    def test_accepted_care_quiet_survives_reopen_and_then_requests_again(self) -> None:
        self.healthy(hygiene=10)
        self.session.perform_care("groom")
        deadline = self.session._behavior.care_quiet_until
        self.assertGreater(deadline, self.session._state.lived_seconds)
        self.healthy(hydration=10)
        self.session.close()
        self.clock = FakeClock(wall=self.clock.wall, uptime=2)
        self.session = self.open()
        self.session._next_comment = float("inf")
        self.session._behavior.next_idle_emote = 0
        self.assertEqual(self.session._behavior.care_quiet_until, deadline)
        self.tick(deadline - self.session._state.lived_seconds - 1)
        self.assertEqual(self.session.speech_snapshot().text, "")
        self.assertEqual(self.session.speech_snapshot().emote, "")
        self.tick(2)
        self.assertEqual(self.session._playback.player.event, "care_request_water")

    def test_idle_emote_uses_retained_policy_without_contact_or_need_gain(self) -> None:
        self.session.update_settings(spontaneous_talk=False)
        self.session._behavior.next_idle_emote = 0
        state = self.session._state
        expected = choose_idle_emote(
            energy=state.energy, satiety=state.satiety, mood=state.mood,
            affection=state.affection,
            emotions=self.session._mind.emotional_state(state),
        )
        before = state.capture_checkpoint()
        self.session._idle_emote()
        self.assertEqual(self.session.speech_snapshot().emote, expected)
        self.assertEqual(state.capture_checkpoint(), before)
        self.assertFalse(self.session._playback.player.active)
        self.assertFalse(self.session._playback._unshown)

    def test_idle_emote_yields_to_movement_game_speech_and_modal(self) -> None:
        self.session.update_settings(spontaneous_talk=False)
        self.session._behavior.next_idle_emote = 0
        self.session._spatial.call(145, 100)
        self.session._idle_emote()
        self.assertEqual(self.session.speech_snapshot().emote, "")
        self.session._spatial.cancel()
        self.session._behavior.presentation_paused = True
        self.session._idle_emote()
        self.assertEqual(self.session.speech_snapshot().emote, "")
        self.session._behavior.presentation_paused = False
        self.session._playback.comment("Existing text", 4000)
        self.session._idle_emote()
        self.assertEqual(self.session.speech_snapshot().text, "Existing text")
        self.assertEqual(self.session.speech_snapshot().emote, "")
        self.session._playback.silence()
        self.assertTrue(self.session.open_game("rock_paper_scissors"))
        self.session._idle_emote()
        self.assertNotEqual(self.session.speech_snapshot().emote, "star")

    def test_idle_emote_deadline_survives_reopen(self) -> None:
        self.session.update_settings(spontaneous_talk=False)
        # This test owns the emote clock, not a simultaneous optional box trip.
        # Persist both activity deadlines before the cold-clock reopen.
        optional_deadline = self.session._state.lived_seconds + 10000
        self.session._activity.next_box = optional_deadline
        self.session._activity.next_rest = optional_deadline
        self.session._behavior.next_idle_emote = 0
        self.session._idle_emote()
        deadline = self.session._behavior.next_idle_emote
        self.session.close()
        self.clock = FakeClock(wall=self.clock.wall, uptime=2)
        self.session = self.open()
        self.assertEqual(self.session._behavior.next_idle_emote, deadline)
        self.assertEqual(self.session._activity.next_box, optional_deadline)
        self.assertEqual(self.session._activity.next_rest, optional_deadline)
        self.session._idle_emote()
        self.assertEqual(self.session.speech_snapshot().emote, "")
        self.tick(deadline - self.session._state.lived_seconds + 1)
        self.assertTrue(self.session.speech_snapshot().emote)

    def test_idle_emote_remains_due_while_real_box_approach_is_active(self) -> None:
        self.session.update_settings(spontaneous_talk=False)
        self.session._behavior.next_idle_emote = 0
        self.session._activity.next_box = 0
        self.tick()
        self.assertEqual(self.session._activity.box_phase, "approach_floor")
        self.assertFalse(self.session._spatial.idle_ready)
        self.assertEqual(self.session.speech_snapshot().emote, "")
        self.assertEqual(self.session._behavior.next_idle_emote, 0)

    def test_old_checkpoint_adds_idle_grace_and_preserves_progress(self) -> None:
        self.healthy(lived_seconds=10000)
        self.session.close()
        with closing(sqlite3.connect(self.path)) as connection:
            payload = json.loads(connection.execute(
                "SELECT payload FROM runtime_extension WHERE key='host'",
            ).fetchone()[0])
            for name in ("next_care_request", "next_idle_emote",
                         "care_quiet_until", "next_spoken"):
                payload["behavior"].pop(name)
            connection.execute(
                "UPDATE runtime_extension SET payload=? WHERE key='host'",
                (json.dumps(payload),),
            )
            connection.commit()
        self.session = self.open()
        self.assertEqual(self.session._state.lived_seconds, 10000)
        self.assertEqual(self.session._behavior.next_care_request, 10000)
        self.assertEqual(self.session._behavior.next_idle_emote, 10000 + BALANCE.number(
            "attention", "idle_initial_minimum_seconds",
        ))
        self.assertEqual(self.session._behavior.care_quiet_until, 0)

    def test_attention_deadlines_reject_invalid_saved_values(self) -> None:
        stored = self.session._behavior.export()
        for name in ("next_care_request", "next_idle_emote",
                     "care_quiet_until", "next_spoken"):
            for value in (float("inf"), float("nan"), -1, True):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        CatBehavior.restore({**stored, name: value}, 0)


if __name__ == "__main__":
    unittest.main()
