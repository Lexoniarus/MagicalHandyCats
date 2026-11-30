"""Care arbitration remains live across speech, game pauses and cat naps."""

from __future__ import annotations

import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from magical_handy_cats.host.session import CatSession
from magical_handy_cats.interaction.room_playback import InteractionPlayback
from magical_handy_cats.pet.mind.catalog import Reaction
from magical_handy_cats.pet.sleep import SleepContext, SleepEpisode, sleep_transition
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class CatBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cat.db"
        self.clock = FakeClock()
        self.session = self.open()
        self.session.update_settings(auto_walk=False, spontaneous_talk=False)

    def open(self) -> CatSession:
        return CatSession.open(
            self.path,
            clock=self.clock,
            worker=ManualSocialWorker(),
            rng=random.Random(7),
        )

    def needs(self, **changes: Any) -> None:
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), **changes)
        )

    def advance(self, seconds: int) -> None:
        for _ in range(seconds * 4):
            self.clock.advance(0.25)
            self.session.tick()

    def test_unread_speech_does_not_starve_a_cat_with_full_bowls(self) -> None:
        self.needs(satiety=20, hydration=20)
        self.session._playback.speak(Reaction.spoken("audit", "Hallo.", "idle", "talk"))
        self.advance(15)
        stocks = self.session._stations.snapshot()
        self.assertLess(len(stocks.food) + len(stocks.water), 8)
        self.assertTrue(self.session._playback.player.active)

    def test_game_refuses_care_demand_and_energy_release_has_hysteresis(self) -> None:
        self.needs(energy=25)
        self.assertFalse(self.session.open_game("rock_paper_scissors"))
        self.needs(energy=39)
        self.assertFalse(self.session.open_game("rock_paper_scissors"))
        self.needs(energy=40)
        self.assertTrue(self.session.open_game("rock_paper_scissors"))

    def test_hygiene_gates_but_social_fun_and_affection_do_not(self) -> None:
        self.needs(social=0, fun=0, affection=0, hygiene=70)
        self.assertFalse(self.session.open_game("rock_paper_scissors"))
        self.needs(hygiene=71)
        self.assertTrue(self.session.open_game("rock_paper_scissors"))

    def test_care_pause_keeps_private_checkpoint_and_allows_bowl_supply(self) -> None:
        self.assertTrue(self.session.open_game("rock_paper_scissors"))
        original = self.session._games.export_checkpoint()
        self.needs(hydration=50)
        self.advance(1)
        checkpoint = self.session._games.export_checkpoint()
        paused = self.session.game_snapshot()
        assert paused is not None
        self.assertTrue(paused["care_pause"])
        self.assertEqual(checkpoint, original)
        self.advance(15)
        self.assertEqual(self.session._games.export_checkpoint(), checkpoint)
        self.assertLess(len(self.session._stations.snapshot().water), 4)
        self.assertTrue(self.session.resume_game()["accepted"])
        self.assertEqual(self.session._games.export_checkpoint(), checkpoint)

    def test_paused_game_reopens_without_advancing_or_revealing_secrets(self) -> None:
        self.session.open_game("mastermind")
        self.needs(hygiene=50)
        self.advance(1)
        checkpoint = self.session._games.export_checkpoint()
        self.session.save()
        reopened = self.open()
        paused = reopened.game_snapshot()
        assert paused is not None
        self.assertTrue(paused["care_pause"])
        self.assertEqual(reopened._games.export_checkpoint(), checkpoint)
        self.assertEqual(paused["code"]["slots"], [None] * 4)

    def test_empty_bowls_do_not_create_repeated_trips(self) -> None:
        self.needs(satiety=1, hydration=1)
        self.session._stations.restore(
            replace(self.session._stations.snapshot(), food=(), water=())
        )
        self.advance(10)
        self.assertIsNone(self.session._spatial.episode)

    def test_new_routine_is_enabled_but_explicit_false_survives_reopen(self) -> None:
        self.assertTrue(self.session.settings_snapshot()["auto_routine"])
        self.session.update_settings(auto_routine=False)
        self.assertFalse(self.open().settings_snapshot()["auto_routine"])

    def test_naps_have_no_human_window_and_need_minimum_sleep_and_recovery(
        self,
    ) -> None:
        context = SleepContext(cat_naps=True, last_input_elapsed=0)
        for wall in (1_800_000_000, 1_800_043_200):
            result = sleep_transition(
                SleepEpisode(),
                sleeping=False,
                energy=25,
                elapsed=900,
                wall=wall,
                context=context,
                automatic=True,
            )
            self.assertTrue(result.sleeping)
            self.assertEqual(result.episode.kind, "nap")
        for seconds, energy, expected in (
            (4499, 40, True),
            (4500, 39, True),
            (4500, 40, False),
        ):
            result = sleep_transition(
                SleepEpisode("nap", slept_seconds=seconds),
                sleeping=True,
                energy=energy,
                elapsed=5000,
                wall=1_800_000_000,
                context=context,
                automatic=True,
            )
            self.assertEqual(result.sleeping, expected)

    def test_real_input_delays_nap_but_exhaustion_does_not_wait(self) -> None:
        context = SleepContext(cat_naps=True, last_input_elapsed=850)

        def transition(energy: float) -> bool:
            return sleep_transition(
                SleepEpisode(),
                sleeping=False,
                energy=energy,
                elapsed=900,
                wall=1_800_000_000,
                context=context,
                automatic=True,
            ).sleeping

        self.assertFalse(transition(25))
        self.assertTrue(transition(10))

    def test_offline_nap_is_identical_across_reopening_boundaries(self) -> None:
        results = []
        original = self.path
        for name, chunks in (("coarse", [10800]), ("fine", [900] * 12)):
            self.path = original.with_name(name + ".db")
            self.clock = FakeClock()
            session = self.open()
            session.update_settings(auto_walk=False, spontaneous_talk=False)
            session._state.restore_checkpoint(
                replace(session._state.capture_checkpoint(), energy=25)
            )
            session.save()
            for duration in chunks:
                self.clock.advance(duration)
                session = self.open()
                session.save()
            results.append(session.snapshot().pet)
        for field in ("energy", "hydration", "satiety", "hygiene"):
            self.assertAlmostEqual(
                getattr(results[0], field), getattr(results[1], field), places=6
            )
        self.assertEqual(results[0].sleeping, results[1].sleeping)

    def test_live_nap_keeps_the_bed_after_contact(
        self,
    ) -> None:
        self.needs(energy=10)
        self.advance(1)
        self.assertFalse(self.session._state.sleeping)
        self.advance(15)
        self.assertTrue(self.session._state.sleeping)
        self.assertEqual(self.session._spatial.support_id, "bed")

        self.advance(20)
        self.assertTrue(self.session._state.sleeping)
        self.assertFalse(self.session._spatial.snapshot()["moving"])
        self.assertEqual(
            self.session.public_projection()["presentation"]["clip"], "sleeping"
        )

    def test_parked_comment_keeps_expiry(self) -> None:
        playback = InteractionPlayback(
            social_completed=lambda _: None, mark_spoken=lambda: None
        )
        playback.comment("Original game line", 1000)
        old_id = playback.snapshot().id
        playback.advance(0.25)
        saved = playback.park()
        playback.comment("Care line", 500)
        playback.advance(1)
        playback.unpark(saved)
        self.assertGreater(playback.snapshot().id, old_id)
        playback.advance(0.8)
        self.assertEqual(playback.snapshot().text, "")

    def test_modal_stops_play_but_keeps_care_live(self) -> None:
        self.session.update_settings(auto_walk=True)
        self.needs(fun=20)
        self.advance(10)
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_pause"}
        )
        self.advance(20)
        self.assertIsNone(self.session._spatial.episode)
        self.needs(hydration=20)
        self.advance(15)
        self.assertLess(len(self.session._stations.snapshot().water), 4)

    def test_long_foreground_gap_never_sets_sleep_in_flight(self) -> None:
        self.needs(energy=10)
        self.session._spatial.call(22, 120)
        self.clock.advance(120)
        self.session.tick()
        self.assertFalse(self.session._state.sleeping)

    def test_play_choice_alternates_when_both_stations_are_accessible(self) -> None:
        self.needs(fun=20)
        self.assertEqual(
            self.session._stations.autoplay_candidate("scratch_post"), "mouse_play"
        )
        self.assertEqual(
            self.session._stations.autoplay_candidate("mouse_play"), "scratch_post"
        )

    def test_host_game_admission_preserves_route_and_existing_episode(self) -> None:
        self.session._spatial.call(22, 120)
        before = self.session._spatial.export()
        with self.assertRaises(ValueError):
            self.session.open_game("quiz")
        self.assertEqual(self.session._spatial.export(), before)
        self.session._spatial.cancel()
        self.session.open_game("rock_paper_scissors")
        checkpoint = self.session._games.export_checkpoint()
        with self.assertRaises(ValueError):
            self.session.open_game("quiz")
        self.assertEqual(self.session._games.export_checkpoint(), checkpoint)

    def test_contact_cancels_a_floor_route(self) -> None:
        self.session._spatial.call(22, 120)
        self.advance(1)
        self.session.contact()
        point = self.session._spatial.point
        self.advance(2)
        self.assertEqual(self.session._spatial.point, point)
        self.assertTrue(self.session._spatial.idle_ready)

    def test_legacy_main_sleep_keeps_elapsed_sleep_and_protection(self) -> None:
        episode = SleepEpisode(
            "main",
            started=10,
            slept_seconds=1000,
            wake_wall=self.clock.wall + 50000,
            protect_until=1800,
        )
        self.needs(sleeping=True, sleep_episode=episode, lived_seconds=1010)
        self.session.save()
        migrated = self.open()
        self.assertEqual(migrated._state.sleep_episode.kind, "nap")
        self.assertEqual(migrated._state.sleep_episode.slept_seconds, 1000)
        self.assertEqual(migrated._state.sleep_episode.protect_until, 1800)

    def test_reopened_roaming_arrival_still_gets_its_dwell(self) -> None:
        self.session.update_settings(auto_walk=True)
        self.advance(10)
        self.assertTrue(self.session._behavior.roaming)
        self.session.save()
        self.session = self.open()
        self.assertTrue(self.session._behavior.roaming)
        self.advance(12)
        self.assertFalse(self.session._behavior.roaming)
        self.assertGreater(
            self.session._behavior.next_roam, self.session._state.lived_seconds + 10
        )


if __name__ == "__main__":
    unittest.main()
