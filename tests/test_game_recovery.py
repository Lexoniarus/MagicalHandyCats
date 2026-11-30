"""Cold-worker game recovery preserves private outcomes and active-time phases."""

from __future__ import annotations

import random
import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from magical_handy_cats.application.active_time import ActiveSessionClock, SessionInputs
from magical_handy_cats.application.controller import CareController
from magical_handy_cats.application.game_experience import GameExperienceCoordinator
from magical_handy_cats.application.router import ApplicationRouter
from magical_handy_cats.character.profile import CatProfile
from magical_handy_cats.games.contracts import GameId
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.interaction.games.session import GameSessionCoordinator
from magical_handy_cats.interaction.room_playback import InteractionPlayback
from magical_handy_cats.pet.mind.adaptive import AdaptiveRoutine
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.pet.wish_catalog import WISH_CATALOG
from magical_handy_cats.pet.wishes import ActiveWish, WishId, WishState
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class GameHarness:
    """Real owners with public snapshots and explicit deterministic construction."""

    def __init__(self, state: PetState | None = None,
                 clock: FakeClock | None = None) -> None:
        self.clock = clock or FakeClock()
        self.state = state or PetState(fun=10, energy=95, updated_at=self.clock.wall)
        mind = CatProfile.load().create_mind(started_at=self.clock.uptime,
                                             rng=random.Random(41))
        adaptive = AdaptiveRoutine()
        time = ActiveSessionClock(self.clock.elapsed_time)
        self.router = ApplicationRouter(
            CareController(self.state, mind, adaptive, clock=time),
            game_experience=GameExperienceCoordinator(
                self.state, mind, adaptive, clock=time, arrangement_ready=lambda: True,
            ),
        )
        self.playback = InteractionPlayback(
            social_completed=self.social_completed, mark_spoken=self.mark_spoken,
        )
        self.games = GameSessionCoordinator(self.router, self.state, mind,
                                             self.playback, self.inputs)

    def social_completed(self, _event: Any) -> None:
        raise AssertionError("Game replay cannot complete a social event")

    def mark_spoken(self) -> None:
        pass  # The harness has no social presentation listener.

    def inputs(self) -> SessionInputs:
        return SessionInputs(self.clock.wall, self.clock.uptime, False, False,
                             False, False, None)

    def advance(self, seconds: float) -> None:
        while seconds > 1e-9:
            duration = min(.05, seconds)
            self.clock.advance(duration)
            self.router.advance_time(self.inputs())
            self.games.advance(duration)
            seconds -= duration

    def recover(self) -> GameHarness:
        saved = self.games.export_checkpoint()
        assert saved is not None
        state = PetState()
        state.restore_checkpoint(self.state.capture_checkpoint())
        restored = GameHarness(state, replace(self.clock))
        before = state.capture_checkpoint()
        restored.games.restore_checkpoint(saved)
        assert before == state.capture_checkpoint(), "Replay applied a pet effect"
        assert restored.games.snapshot() == self.games.snapshot(), "Phase changed"
        return restored

    def snapshot(self) -> dict[str, Any]:
        return self.games.snapshot() or {}


class GameRecoveryTests(unittest.TestCase):
    def create(self, path: Path, clock: FakeClock) -> CatSession:
        return CatSession.open(
            path, clock=clock, worker=ManualSocialWorker(), rng=random.Random(19)
        )

    def test_every_game_recovers_the_same_durable_filtered_phase(self) -> None:
        for identity in GameId:
            with self.subTest(game=identity), tempfile.TemporaryDirectory() as folder:
                clock = FakeClock()
                path = Path(folder) / "cat.db"
                session = self.create(path, clock)
                session.open_game(identity.value)
                if identity is GameId.ROCK_PAPER_SCISSORS:
                    session.game_action("choose", "paper")
                elif identity is GameId.TIC_TAC_TOE:
                    session.game_action("choose", 0)
                elif identity is GameId.CONNECT_FOUR:
                    session.game_action("choose", 0)
                for _ in range(7):
                    clock.advance(0.25)
                    session.tick()
                before = session.game_snapshot()
                recovered = self.create(path, clock)
                self.assertEqual(recovered.game_snapshot(), before)
                self.assertAlmostEqual(
                    recovered.snapshot().pet.fun, session.snapshot().pet.fun
                )

    def test_hidden_time_does_not_advance_rps_reveal_or_award_a_round(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path, clock = Path(folder) / "cat.db", FakeClock()
            session = self.create(path, clock)
            session.open_game("rock_paper_scissors")
            session.game_action("choose", "rock")
            session.suspend()
            before = session.game_snapshot()
            clock.advance(120)
            session.resume()
            self.assertEqual(session.game_snapshot(), before)
            recovered = self.create(path, clock)
            self.assertEqual(recovered.game_snapshot(), before)
            clock.advance(1)
            recovered.tick()
            game: dict[str, Any] = recovered.game_snapshot() or {}
            self.assertEqual(sum(game["score"].values()), 0)

    def test_repeated_recovery_cannot_settle_a_completed_rps_round_twice(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path, clock = Path(folder) / "cat.db", FakeClock()
            session = self.create(path, clock)
            session.open_game("rock_paper_scissors")
            session.game_action("choose", "rock")
            for _ in range(12):
                clock.advance(0.25)
                session.tick()
            before = session.snapshot().pet.fun
            for _ in range(3):
                session = self.create(path, clock)
                self.assertAlmostEqual(session.snapshot().pet.fun, before)
            session.close_game()
            awarded = session.snapshot().pet.fun
            self.assertGreater(awarded, before)
            session = self.create(path, clock)
            self.assertIsNone(session.game_snapshot())
            self.assertAlmostEqual(session.snapshot().pet.fun, awarded)


class DeterministicPhaseRecoveryTests(unittest.TestCase):
    def assert_future_matches(self, original: GameHarness, restored: GameHarness,
                              duration: float) -> None:
        for _ in range(round(duration / .05)):
            original.advance(.05)
            restored.advance(.05)
            self.assertEqual(restored.snapshot(), original.snapshot())
            self.assertEqual(restored.state.capture_checkpoint(),
                             original.state.capture_checkpoint())

    def ready(self, harness: GameHarness) -> None:
        for _ in range(2000):
            if not harness.snapshot().get("busy"):
                return
            harness.advance(.05)
        self.fail("Game never released its next choice")

    def test_rps_countdown_reveal_rng_and_close_credit_match_after_recovery(self):
        original = GameHarness()
        original.games.open("rock_paper_scissors", seed=17, episode="rps-fixture")
        original.games.action("choose", "paper")
        original.advance(2.1)
        self.assertIsNone(original.snapshot()["result"])
        restored = original.recover()
        self.assert_future_matches(original, restored, 2)
        self.assertIsNotNone(restored.snapshot()["result"])
        before = restored.state.fun
        original.games.close()
        restored.games.close()
        self.assertEqual(restored.state.fun, original.state.fun)
        self.assertGreater(restored.state.fun, before)
        settled = restored.state.capture_checkpoint()
        restored.games.close()
        self.assertEqual(restored.state.capture_checkpoint(), settled)

    def test_tic_tac_toe_companion_delay_preserves_rng_and_board(self):
        original = GameHarness()
        original.games.open("tic_tac_toe", seed=8, episode="ttt-fixture")
        original.games.action("choose", 0)
        original.advance(.7)
        self.assertTrue(original.snapshot()["busy"])
        restored = original.recover()
        self.assert_future_matches(original, restored, 2)
        self.assertFalse(restored.snapshot()["busy"])
        cells = restored.snapshot()["board"]["cells"]
        self.assertEqual(sum(cell == "O" for cell in cells), 1)

    def test_blackjack_hole_card_flight_stays_concealed_and_deck_matches(self):
        original = GameHarness()
        original.games.open("blackjack", seed=7, episode="bj-fixture")
        original.advance(2.0)
        self.assertTrue(original.snapshot()["busy"])
        self.assertEqual(len(original.snapshot()["table"]["dealer"]), 1)
        restored = original.recover()
        self.assert_future_matches(original, restored, .4)
        self.assertIsNone(restored.snapshot()["table"]["dealer"][1])
        original.games.action("stand")
        restored.games.action("stand")
        self.assert_future_matches(original, restored, 2)

    def test_connect_four_player_drop_and_deferred_search_restore_exactly(self):
        for delay in (.075, .25, .829):
            with self.subTest(delay=delay):
                original = GameHarness()
                original.games.open("connect_four", seed=7, episode="c4-fixture")
                original.games.action("choose", 3)
                original.advance(delay)
                self.assertTrue(original.snapshot()["busy"])
                restored = original.recover()
                self.assert_future_matches(original, restored, 1.5)
                self.assertEqual(sum(cell != 0 for cell in
                                     restored.snapshot()["board"]["cells"]), 2)

    def test_mastermind_partial_feedback_result_and_code_reveal_are_filtered(self):
        original = GameHarness()
        original.games.open("mastermind", seed=7, episode="mm-fixture")
        self.ready(original)
        rng = random.Random(7)
        colors = ("red", "yellow", "blue", "green", "purple", "white")
        winning = tuple(rng.choice(colors) for _ in range(4))
        original.games.action("submit", winning)
        original.advance(.15)
        view = original.snapshot()
        self.assertEqual(view["feedback_count"], 1)
        self.assertEqual(view["view"]["guesses"][-1]["feedback"]["exact"], 1)
        self.assertIsNone(view["view"]["result"])
        self.assertEqual(view["code"]["slots"], [None] * 4)
        restored = original.recover()
        self.assert_future_matches(original, restored, .5)
        self.assertEqual(restored.snapshot()["code"]["slots"][1:], [None] * 3)
        # A second cold start in the first code-slot reveal preserves its prefix.
        again = restored.recover()
        self.assert_future_matches(restored, again, 1)

    def test_quiz_locked_answer_hides_correctness_and_restores_resolution(self):
        original = GameHarness()
        original.games.open("quiz", seed=11, episode="quiz-fixture")
        self.ready(original)
        original.games.action("answer", original.snapshot()["answers"][0]["id"])
        original.advance(.3)
        self.assertIsNone(original.snapshot()["correct"])
        self.assertEqual(original.snapshot()["explanation"], "")
        restored = original.recover()
        self.assert_future_matches(original, restored, 8)
        self.assertTrue(restored.snapshot()["revealed"])
        self.assertIsNotNone(restored.snapshot()["correct"])

    def test_restoring_over_an_open_game_never_applies_close_rewards(self):
        original = GameHarness()
        original.games.open("rock_paper_scissors", seed=7, episode="open-fixture")
        original.games.action("choose", "rock")
        original.advance(3)
        checkpoint = original.games.export_checkpoint()
        assert checkpoint is not None
        before = original.state.capture_checkpoint()
        original.games.restore_checkpoint(checkpoint)
        self.assertEqual(original.state.capture_checkpoint(), before)

    def test_completed_quiz_budget_survives_recovery_without_duplicate_credit(self):
        original = GameHarness()
        original.games.open("quiz", seed=11, episode="quiz-budget")
        for index in range(10):
            self.ready(original)
            original.games.action("answer", original.snapshot()["answers"][0]["id"])
            if index == 9:
                original.advance(.2)
                break
            self.ready(original)
            original.games.action("next")
        pending = original.games.export_checkpoint()
        assert pending is not None
        self.assertEqual(pending["experience"]["quiz_units"], 0)
        restored = original.recover()
        for _ in range(150):
            self.assert_future_matches(original, restored, .05)
            if restored.snapshot()["revealed"]:
                break
        self.assertTrue(restored.snapshot()["revealed"])
        checkpoint = restored.games.export_checkpoint()
        assert checkpoint is not None
        self.assertEqual(checkpoint["experience"]["quiz_units"], 1)
        self.assertGreater(checkpoint["experience"]["quiz_fun"], 0)
        before = restored.state.capture_checkpoint()
        again = restored.recover()
        self.assertEqual(again.state.capture_checkpoint(), before)
        recovered_checkpoint = again.games.export_checkpoint()
        assert recovered_checkpoint is not None
        self.assertEqual(recovered_checkpoint["experience"], checkpoint["experience"])
        again.games.close()
        self.assertEqual(again.state.capture_checkpoint(), before)

    def test_impossible_dialogue_or_action_replay_restores_previous_live_phase(self):
        original = GameHarness()
        original.games.open("tic_tac_toe", seed=7, episode="rollback-game")
        original.games.action("choose", 0)
        original.advance(.2)
        checkpoint = original.games.export_checkpoint()
        assert checkpoint is not None
        for corrupt in ("dialogue", "action"):
            bad = deepcopy(checkpoint)
            if corrupt == "dialogue":
                bad["dialogue"] = []
            else:
                bad["actions"].append({"at": .2, "action": "choose", "value": 0})
                # This busy no-op is valid; use two immediate same-cell choices.
                bad["actions"] = [{"at": 0, "action": "choose", "value": 0},
                                  {"at": .2, "action": "next", "value": None},
                                  {"at": .2, "action": "choose", "value": 0}]
            before, state = original.snapshot(), original.state.capture_checkpoint()
            with self.assertRaises(ValueError):
                original.games.restore_checkpoint(bad)
            self.assertEqual(original.snapshot(), before)
            self.assertEqual(original.state.capture_checkpoint(), state)

    def test_idle_replay_jumps_time_boundaries_with_a_finite_callback_budget(self):
        original = GameHarness()
        original.games.open("rock_paper_scissors", seed=7, episode="long-idle")
        checkpoint = original.games.export_checkpoint()
        assert checkpoint is not None
        checkpoint["elapsed"] = 1_000_000
        restored = GameHarness()
        with patch.object(restored.playback, "advance",
                          wraps=restored.playback.advance) as advancement:
            restored.games.restore_checkpoint(checkpoint)
        self.assertEqual(advancement.call_count, 1)
        self.assertEqual(restored.snapshot(), original.snapshot())

    def test_pending_round_retains_its_original_wish_without_reassignment(self):
        original = GameHarness()
        definition = WISH_CATALOG.definitions[WishId.PLAY_GAME]
        target = definition.bind_target("rock_paper_scissors")
        wish = ActiveWish(1, definition.id, "rock_paper_scissors", 0, 1000,
                          goal=definition.goal, target=target)
        original.state.restore_checkpoint(replace(
            original.state.capture_checkpoint(),
            wishes=WishState(next_instance_id=2, active=(wish,)),
        ))
        original.games.open("rock_paper_scissors", seed=7, episode="wish-assignment")
        original.games.action("choose", "rock")
        original.advance(1)
        checkpoint = original.games.export_checkpoint()
        assert checkpoint is not None
        self.assertEqual(checkpoint["experience"]["round"]["wish_instance_id"], 1)
        replacement = replace(wish, instance_id=2)
        original.state.restore_checkpoint(replace(
            original.state.capture_checkpoint(),
            wishes=WishState(next_instance_id=3, active=(replacement,)),
        ))
        restored = original.recover()
        self.assert_future_matches(original, restored, 2)
        current, = restored.state.wishes.active
        self.assertEqual(current.instance_id, 2)
        self.assertEqual(current.game.round_ids, ())

    def test_journal_export_is_detached_and_not_a_public_secret_projection(self):
        original = GameHarness()
        original.games.open("mastermind", seed=7, episode="private-fixture")
        checkpoint = original.games.export_checkpoint()
        assert checkpoint is not None
        checkpoint["dialogue"][0]["text"] = "mutated caller copy"
        self.assertNotEqual(original.games.export_checkpoint(), checkpoint)
        for field in ("seed", "dialogue", "actions", "experience", "fingerprint"):
            self.assertNotIn(field, original.snapshot())

    def test_malformed_or_changed_content_journals_fail_before_live_mutation(self):
        original = GameHarness()
        original.games.open("rock_paper_scissors", seed=7, episode="limits-fixture")
        checkpoint = original.games.export_checkpoint()
        assert checkpoint is not None
        for field, invalid in (
            ("version", True), ("elapsed", float("inf")),
            ("elapsed", 1e12), ("seed", "9" * 1000),
            ("fingerprint", "old-catalogue"),
            ("actions", [{"at": -1, "action": "choose", "value": "rock"}]),
        ):
            with self.subTest(field=field, invalid=str(invalid)[:30]):
                bad = deepcopy(checkpoint)
                bad[field] = invalid
                before = original.snapshot()
                state = original.state.capture_checkpoint()
                with self.assertRaises(ValueError):
                    original.games.restore_checkpoint(bad)
                self.assertEqual(original.snapshot(), before)
                self.assertEqual(original.state.capture_checkpoint(), state)
