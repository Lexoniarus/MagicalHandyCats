"""Real host flows, hidden information and durable source-owned effects."""

from __future__ import annotations

import random
import shutil
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

from magical_handy_cats.application.storage_contracts import (
    StorageError,
    StorageFailureKind,
)
from magical_handy_cats.application.wish_forecast import RoomTimeProgression
from magical_handy_cats.games.contracts import GameId
from magical_handy_cats.host.contracts import PendingSaveError
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.local_jokes import load_local_jokes
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.pet.mind.dialogue_events import DIALOGUE_EVENTS
from magical_handy_cats.pet.routine import context_at
from magical_handy_cats.world.contracts import ObjectState
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class BackendFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cat.db"
        self.clock, self.worker = FakeClock(), ManualSocialWorker()
        self.session = CatSession.open(
            self.path,
            clock=self.clock,
            worker=self.worker,
            rng=random.Random(17),
        )

    def advance_until(self, predicate: Callable[[], bool], limit: int = 160) -> None:
        for _ in range(limit):
            if predicate():
                return
            self.clock.advance(1)
            self.session.tick()
        self.fail("Backend flow did not reach its expected boundary")

    def game(self) -> dict[str, Any]:
        value = self.session.game_snapshot()
        assert value is not None
        return value

    def ready(self) -> None:
        self.advance_until(lambda: not self.game()["busy"])

    def test_all_six_games_open_without_granting_completed_round_rewards(self) -> None:
        for game in GameId:
            with self.subTest(game=game):
                before = self.session.snapshot().pet.fun
                self.assertTrue(self.session.open_game(game.value))
                self.assertEqual(self.game()["id"], game.value)
                self.session.close_game()
                self.assertEqual(self.session.snapshot().pet.fun, before)
        self.assertEqual(self.worker.requests, [])

    def test_rps_reveal_and_close_grant_exactly_one_session_reward(self) -> None:
        self.session.open_game("rock_paper_scissors")
        self.session.game_action("choose", "rock")
        self.assertIsNone(self.game()["companion"])
        self.advance_until(lambda: sum(self.game()["score"].values()) == 1)
        self.assertIn(self.game()["companion"], ("rock", "paper", "scissors"))
        before = self.session.snapshot().pet.fun
        self.session.close_game()
        awarded = self.session.snapshot().pet.fun
        self.assertGreater(awarded, before)
        self.session.close_game()
        self.assertEqual(self.session.snapshot().pet.fun, awarded)
        reopened = CatSession.open(self.path, clock=self.clock, worker=self.worker)
        self.assertAlmostEqual(reopened.snapshot().pet.fun, awarded)
        self.assertIsNone(reopened.game_snapshot())

    def test_tic_tac_toe_runs_player_and_companion_turns_to_a_result(self) -> None:
        self.session.open_game("tic_tac_toe")
        for _ in range(5):
            self.ready()
            board = self.game()["board"]
            if board["winner"] is not None:
                break
            self.session.game_action("choose", board["cells"].index(""))
        self.ready()
        self.assertIsNotNone(self.game()["board"]["winner"])
        self.assertEqual(
            sum(self.game()["score"][k] for k in ("wins", "losses", "draws")), 1
        )
        self.session.game_action("next")
        self.ready()
        self.assertIsNone(self.game()["board"]["winner"])

    def test_blackjack_hole_card_stays_hidden_until_dealer_reveal(self) -> None:
        self.session.open_game("blackjack")
        self.ready()
        view = self.game()
        if view["table"]["phase"] == "player":
            self.assertIsNone(view["table"]["dealer"][1])
            self.assertIsNone(view["hand"]["cards"][1])
            self.assertNotIn("dealer_total", view["table"])
            self.session.game_action("stand")
        self.advance_until(
            lambda: sum(self.game()["score"][k] for k in ("wins", "losses", "draws"))
            >= 1
        )
        self.assertTrue(all(self.game()["table"]["dealer"]))

    def test_connect_four_completes_search_drop_and_round(self) -> None:
        self.session.open_game("connect_four")
        for _ in range(22):
            self.ready()
            board = self.game()["board"]
            if board["winner"] is not None:
                break
            column = next(i for i in range(7) if board["cells"][i] == 0)
            self.session.game_action("choose", column)
        self.ready()
        self.assertIsNotNone(self.game()["board"]["winner"])
        self.assertEqual(
            sum(self.game()["score"][k] for k in ("wins", "losses", "draws")), 1
        )

    def test_mastermind_keeps_secret_hidden_until_the_round_ends(self) -> None:
        self.session.open_game("mastermind")
        self.ready()
        self.assertEqual(self.game()["code"]["slots"], [None] * 4)
        for _ in range(10):
            if self.game()["view"]["result"] is not None:
                break
            self.session.game_action("submit", ["red"] * 4)
            self.ready()
        self.assertIsNotNone(self.game()["view"]["result"])
        self.assertTrue(all(self.game()["code"]["slots"]))

    def test_full_quiz_round_rewards_once_and_conceals_answers_before_reveal(
        self,
    ) -> None:
        self.session.open_game("quiz")
        for index in range(10):
            self.ready()
            view = self.game()
            self.assertEqual(view["index"], index)
            self.assertIsNone(view["correct"])
            self.assertEqual(view["explanation"], "")
            self.assertEqual(len(view["answers"]), 4)
            self.session.game_action("answer", view["answers"][0]["id"])
            self.assertIsNone(self.game()["correct"])
            self.ready()
            self.assertTrue(self.game()["revealed"])
            if index < 9:
                self.session.game_action("next")
        self.assertTrue(self.game()["finished"])
        before = self.session.snapshot().pet.fun
        self.session.close_game()
        self.assertEqual(self.session.snapshot().pet.fun, before)

    def test_snapshots_are_detached_and_invalid_game_inputs_do_not_mutate(self) -> None:
        self.session.open_game("tic_tac_toe")
        self.ready()
        view = self.game()
        view["board"]["cells"][0] = "tampered"
        self.assertEqual(self.game()["board"]["cells"][0], "")
        before = self.session.snapshot()
        for value in (True, "1", -1, 9, 1.2):
            with self.assertRaises(ValueError):
                self.session.game_action("choose", value)
        with self.assertRaises(ValueError):
            self.session.open_game("unknown")
        self.assertEqual(self.session.snapshot(), before)
        self.assertEqual(self.game()["id"], "tic_tac_toe")

    def test_round_save_failure_blocks_callbacks_and_retry_does_not_replay(
        self,
    ) -> None:
        self.session.open_game("rock_paper_scissors")
        self.session.game_action("choose", "rock")
        failure = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        self.clock.advance(1)
        with patch.object(SqliteStateStore, "save", side_effect=failure):
            with self.assertRaises(StorageError):
                self.session.tick()
        pending = self.session.snapshot()
        with self.assertRaises(PendingSaveError):
            self.session.tick()
        self.session.retry_save()
        self.assertEqual(self.session.snapshot().pet, pending.pet)
        self.advance_until(lambda: sum(self.game()["score"].values()) == 1)
        self.session.close_game()

    def test_feeding_uses_original_intake_digestion_and_persistence(self) -> None:
        before = self.session.snapshot().pet.satiety
        self.session.perform_care("feed", food_id="apple")
        self.assertGreater(self.session.snapshot().pet.satiety, before)
        after = self.session.snapshot().pet
        reopened = CatSession.open(self.path, clock=self.clock, worker=self.worker)
        self.assertEqual(reopened.snapshot().pet, after)

    def test_item_is_not_consumable_until_real_custody_and_inspection(self) -> None:
        item = self.session.place_item("apple", x=50)
        before = self.session.snapshot().pet.satiety
        self.assertFalse(
            self.session.consume_item(item.instance_id, interaction_id="first")
        )
        self.session.offer_item(item.instance_id, revision=item.revision)
        self.assertFalse(
            self.session.consume_item(item.instance_id, interaction_id="first")
        )
        self.session.complete_item_inspection(item.instance_id)
        self.assertTrue(
            self.session.consume_item(item.instance_id, interaction_id="first")
        )
        self.assertGreater(self.session.snapshot().pet.satiety, before)
        after = self.session.snapshot().pet.satiety
        self.session.consume_item(item.instance_id, interaction_id="second")
        self.assertEqual(self.session.snapshot().pet.satiety, after)
        self.assertEqual(
            next(i for i in self.session.world_snapshot().objects
                 if i.instance_id == item.instance_id).state, ObjectState.CONSUMED
        )

    def test_wish_forecast_is_isolated_and_pin_and_dismiss_persist(self) -> None:
        self.session.tick()
        before, world = self.session.snapshot(), self.session.world_snapshot()
        self.session.forecast(hours=24)
        self.assertEqual(self.session.snapshot(), before)
        self.assertEqual(self.session.world_snapshot(), world)
        wishes = self.session.snapshot().pet.wishes
        self.assertTrue(wishes)
        target = wishes[0].instance_id
        self.session.set_wish_pinned(target, True)
        reopened = CatSession.open(self.path, clock=self.clock, worker=self.worker)
        self.assertTrue(
            next(
                w for w in reopened.snapshot().pet.wishes if w.instance_id == target
            ).pinned
        )
        self.session.dismiss_wish(target)
        self.assertNotIn(
            target, [w.instance_id for w in self.session.snapshot().pet.wishes]
        )

    def test_suspension_pauses_game_and_reconstructs_elapsed_time_once(self) -> None:
        self.session.open_game("rock_paper_scissors")
        self.session.game_action("choose", "rock")
        self.session.suspend()
        paused_game = self.session.game_snapshot()
        before = self.session.snapshot().pet.lived_seconds
        self.clock.advance(3600)
        with self.assertRaises(RuntimeError):
            self.session.game_action("choose", "paper")
        self.session.resume()
        self.assertEqual(self.session.game_snapshot(), paused_game)
        self.assertEqual(self.session.snapshot().pet.lived_seconds, before + 3600)
        self.session.tick()
        self.assertEqual(self.session.snapshot().pet.lived_seconds, before + 3600)

    def test_bad_settings_are_rejected_and_reads_never_start_provider_jobs(
        self,
    ) -> None:
        before = self.session.snapshot()
        for change in (
            {"online_social": "yes"},
            {"zodiac_sign": "cat"},
            {"observe_computer": True},
        ):
            with self.assertRaises(ValueError):
                self.session.update_settings(**change)
        self.session.settings_snapshot()["online_social"] = True
        self.session.social_snapshot()
        self.assertEqual(self.session.snapshot(), before)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.worker.requests, [])

    def test_local_catalogue_contains_reviewed_one_and_two_part_jokes(self) -> None:
        jokes = load_local_jokes()
        self.assertEqual(len(jokes), 17)
        self.assertEqual({j.category.value for j in jokes}, {"single", "twopart"})
        self.assertTrue(all(j.license_name and j.source_url for j in jokes))

    def test_all_game_commentary_events_have_original_cat_copy(self) -> None:
        # Blank quiz/turn prompts also change the logical reading deadlines.
        for event in DIALOGUE_EVENTS:
            if event.startswith("game_"):
                with self.subTest(event=event):
                    reaction = self.session._mind.select_reaction(
                        event,
                        self.session._state,
                        context_at(self.clock.wall),
                        self.clock.uptime,
                    )
                    self.assertIsNotNone(reaction)
                    assert reaction is not None
                    self.assertTrue(reaction.text.strip())

    def test_object_memory_age_is_not_offset_again_when_reopening(self) -> None:
        item = self.session.place_item("apple", x=50)
        self.session.offer_item(item.instance_id, revision=item.revision)
        self.session.complete_item_inspection(item.instance_id)
        held = next(i for i in self.session.world_snapshot().objects
                    if i.instance_id == item.instance_id)
        self.session.put_down_item(item.instance_id, revision=held.revision, x=50)
        self.clock.advance(120)
        self.session.tick()
        first = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        reopened = CatSession.open(self.path, clock=self.clock, worker=self.worker)
        reopened.save()
        second = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertEqual(first.object_memory, second.object_memory)

    def test_closed_and_live_wish_progression_share_the_same_deadlines(self) -> None:
        self.session.tick()
        offline_path = self.path.with_name("offline.db")
        shutil.copyfile(self.path, offline_path)
        self.clock.advance(600)
        reopened = CatSession.open(offline_path, clock=self.clock, worker=self.worker)
        self.session.tick()
        self.assertEqual(
            reopened.snapshot().pet.wishes, self.session.snapshot().pet.wishes
        )
        elapsed = reopened.snapshot().pet.lived_seconds
        reopened.tick()
        self.assertEqual(reopened.snapshot().pet.lived_seconds, elapsed)

    def test_failed_final_suspend_save_must_be_retried_before_closing(self) -> None:
        original, calls = SqliteStateStore.save, 0

        def save(store, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise StorageError(StorageFailureKind.IO, self.path, "Suspend failure")
            return original(store, *args, **kwargs)

        with patch.object(SqliteStateStore, "save", save):
            with self.assertRaises(StorageError):
                self.session.suspend()
        with self.assertRaises(PendingSaveError):
            self.session.close()
        with self.assertRaises(PendingSaveError):
            self.session.suspend()
        self.assertFalse(self.worker.closed)
        self.session.retry_save()
        self.session.close()
        self.assertTrue(self.worker.closed)

    def test_failed_resume_does_not_lose_the_elapsed_clock_interval(self) -> None:
        self.session.suspend()
        before = self.session.snapshot().pet.lived_seconds
        self.clock.advance(600)
        with patch.object(RoomTimeProgression, "advance", side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.session.resume()
        self.assertEqual(self.session.snapshot().pet.lived_seconds, before)
        self.session.resume()
        self.assertEqual(self.session.snapshot().pet.lived_seconds, before + 600)
