"""Real command transport, durable identities and visible station boundaries."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from magical_handy_cats.application.storage_contracts import (
    StorageError,
    StorageFailureKind,
)
from magical_handy_cats.browser.endpoint import BrowserEndpoint
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.world.portrait import PortraitPoint
from magical_handy_cats.world.portrait_navigation import floor_point_clear
from tests.fakes import FakeClock
from tests.support.portrait import present_motion, present_toy_inspection
from tests.support.social import ManualSocialWorker


class BrowserEndpointTests(unittest.TestCase):
    def test_game_care_pause_survives_a_real_nap_and_cold_reopen(self) -> None:
        self.clock.wall = datetime(2026, 11, 29, 14).timestamp()
        self.session = CatSession.open(
            self.path.with_name("nap.db"), clock=self.clock,
            worker=ManualSocialWorker(), rng=random.Random(19),
        )
        self.endpoint = BrowserEndpoint(self.session)
        self.assertTrue(self.send("settings", {"auto_routine": True})["ok"])
        self.assertTrue(
            self.send("game_open", {"game_id": "rock_paper_scissors"})["result"]
        )
        game = self.session.game_snapshot()
        assert game is not None
        episode = game["episode_id"]
        self.assertTrue(self.send("game_action", {
            "episode_id": episode, "action": "choose", "value": "paper",
        })["ok"])
        self.advance(1)
        self.session._state.restore_checkpoint(replace(
            self.session._state.capture_checkpoint(), energy=24,
        ))
        self.advance(15)
        checkpoint = self.session._games.export_checkpoint()
        paused = self.session.game_snapshot()
        assert paused is not None
        self.assertTrue(paused["care_pause"])
        self.assertTrue(self.session.snapshot().pet.sleeping)
        self.assertEqual(self.session._spatial.support_id, "bed")
        self.advance(10)
        self.assertFalse(self.session.public_projection()["room"]["moving"])
        self.assertEqual(self.session.public_projection()["presentation"]["clip"],
                         "sleeping")
        self.assertEqual(self.session._games.export_checkpoint(), checkpoint)
        self.assertFalse(self.send("game_action", {
            "episode_id": episode, "action": "choose", "value": "rock",
        })["ok"])
        self.session.suspend()
        self.clock.advance(3 * 3600)
        self.session = CatSession.open(
            self.path.with_name("nap.db"), clock=self.clock,
            worker=ManualSocialWorker(), rng=random.Random(19),
        )
        self.endpoint = BrowserEndpoint(self.session)
        self.assertFalse(self.session.snapshot().pet.sleeping)
        restored_game = self.session.game_snapshot()
        assert restored_game is not None
        self.assertTrue(restored_game["care_pause"])
        self.assertEqual(self.session._games.export_checkpoint(), checkpoint)
        self.advance(20)
        result = self.send("game_resume")
        self.assertTrue(result["ok"])
        self.assertTrue(result["result"]["accepted"], result)
        self.assertEqual(self.session._games.export_checkpoint(), checkpoint)
        resumed_game = self.session.game_snapshot()
        assert resumed_game is not None
        self.assertEqual(resumed_game["episode_id"], episode)
        self.advance(4)
        settled = self.session.game_snapshot()
        assert settled is not None
        self.assertEqual(sum(settled["score"].values()), 1)
        self.assertTrue(self.send("game_close", {"episode_id": episode})["ok"])
        awarded = self.session.snapshot().pet.fun
        reopened = CatSession.open(
            self.path.with_name("nap.db"), clock=self.clock,
            worker=ManualSocialWorker(), rng=random.Random(19),
        )
        self.assertIsNone(reopened.game_snapshot())
        self.assertEqual(reopened.snapshot().pet.fun, awarded)

    def test_lost_reply_restores_feedback_identity_and_reconciles_without_replay(
        self,
    ) -> None:
        identity = uuid4().hex
        first = self.send("bowl_water", identity=identity)
        result = first["result"]
        self.assertIsInstance(result["event_id"], str)
        reopened = CatSession.open(
            self.path, clock=self.clock, worker=ManualSocialWorker()
        )
        self.session, self.endpoint = reopened, BrowserEndpoint(reopened)
        self.assertEqual(reopened.public_projection()["last_result"], result)
        before = reopened._state.capture_checkpoint()
        revision = reopened.snapshot().revision
        reconciled = self.send("reconcile", {"key": f"test-installation:{identity}"})
        self.assertTrue(reconciled["ok"])
        self.assertEqual(reconciled["result"], result)
        self.assertEqual(reconciled["snapshot"]["last_result"], result)
        self.assertEqual(reopened._state.capture_checkpoint(), before)
        self.assertEqual(reopened.snapshot().revision, revision)
        self.assertIsNone(CatSession._restored_result({"event_id": 1, "text": "bad"}))

    def test_book_is_room_safe_and_history_is_transportable_after_pause(self) -> None:
        self.assertTrue(self.send("settings", {"zodiac_sign": "aries"})["ok"])
        reply = self.send("horoscope")
        self.assertTrue(reply["ok"])
        book = next(
            item
            for item in reply["snapshot"]["objects"]
            if item["definition_id"] == "horoscope_book"
        )
        point = PortraitPoint(book["position"]["x"], book["position"]["depth"])
        self.assertTrue(floor_point_clear(self.session._spatial.geometry, point))
        day = reply["snapshot"]["horoscope"]["days"][0]
        self.assertIsInstance(day["reading"]["sky"]["instant_utc"], str)
        self.assertTrue(self.send("suspend")["ok"])
        paused = self.send("snapshot")["snapshot"]
        book_after = next(
            item
            for item in paused["objects"]
            if item["instance_id"] == book["instance_id"]
        )
        self.assertEqual(book_after["position"], book["position"])

    def test_accepted_brushing_has_separate_poststroke_reaction(self) -> None:
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), hygiene=20)
        )
        self.assertTrue(self.send("care", {"action": "groom"})["ok"])
        seen = []
        for _ in range(80):
            self.clock.advance(0.25)
            view = self.send("tick")["snapshot"]
            if view["room"]["activity"] == "groom" and view["room"]["phase"] in (
                "active",
                "reaction",
            ):
                seen.append((view["room"]["phase"], view["presentation"]["clip"]))
        self.assertIn(("active", "chilling"), seen)
        self.assertIn(("reaction", "tickle"), seen)

    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cat.db"
        self.clock = FakeClock()
        self.session = CatSession.open(
            self.path,
            clock=self.clock,
            worker=ManualSocialWorker(),
            rng=random.Random(7),
        )
        self.session.save()
        self.endpoint = BrowserEndpoint(self.session)

    def send(
        self, name: str, args: dict[str, Any] | None = None, identity: str | None = None
    ) -> dict[str, Any]:
        return json.loads(
            self.endpoint.dispatch_json(
                json.dumps({
                    "protocol": "cat-room/v1",
                    "installationId": "test-installation",
                    "epoch": "test-worker",
                    "requestId": identity or uuid4().hex,
                    "name": name,
                    "args": args or {},
                })
            )
        )

    def advance(self, seconds: float) -> None:
        for _ in range(round(seconds * 4)):
            present_motion(self.session, self.send)
            self.clock.advance(0.25)
            self.session.tick()
            present_motion(self.session, self.send)
            present_toy_inspection(self.session, self.send)

    def test_snapshot_has_seven_needs_without_private_game_or_journal_data(
        self,
    ) -> None:
        reply = self.send("snapshot")
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["snapshot"]["pet"]["hydration"], 75)
        self.assertNotIn("journal", reply["snapshot"])
        self.assertNotIn("seed", json.dumps(reply["snapshot"]))

    def test_same_durable_refill_request_survives_a_new_worker_without_duplication(
        self,
    ) -> None:
        identity = uuid4().hex
        self.session.perform_care("water")
        before = len(self.session.public_projection()["bowls"]["water"])
        first = self.send("bowl_water", identity=identity)
        self.assertTrue(first["ok"])
        reopened = CatSession.open(
            self.path, clock=self.clock, worker=ManualSocialWorker()
        )
        self.session, self.endpoint = reopened, BrowserEndpoint(reopened)
        second = self.send("bowl_water", identity=identity)
        self.assertTrue(second["ok"])
        self.assertLessEqual(before, 4)
        self.assertEqual(len(second["snapshot"]["bowls"]["water"]), 4)
        self.assertEqual(first["result"], second["result"])

    def test_same_request_identity_with_different_payload_is_rejected(self) -> None:
        identity = uuid4().hex
        self.assertTrue(self.send("settings", {"auto_walk": False}, identity)["ok"])
        reply = self.send("settings", {"auto_walk": True}, identity)
        self.assertFalse(reply["ok"])
        self.assertFalse(self.session.settings_snapshot()["auto_walk"])

    def test_unknown_recovery_is_not_replayed_as_a_fresh_action(self) -> None:
        before = self.session.snapshot()
        reply = self.send("reconcile", {"key": "unknown-request"})
        self.assertEqual(reply["outcome"], "uncertain")
        self.assertEqual(self.session.snapshot(), before)

    def test_direct_feeding_waits_for_arrival_and_does_not_remove_bowl_stock(
        self,
    ) -> None:
        before = self.session.snapshot().pet.satiety
        reply = self.send(
            "station_start",
            {"station_id": "food_bowl", "action": "feed", "food_id": "wet_food"},
        )
        self.assertTrue(reply["ok"])
        self.assertEqual(self.session.snapshot().pet.satiety, before)
        self.advance(0.5)
        self.assertLessEqual(self.session.snapshot().pet.satiety, before)
        self.advance(4)
        self.assertGreater(self.session.snapshot().pet.satiety, before)
        self.assertEqual(len(self.session.public_projection()["bowls"]["food"]), 4)

    def test_cancelling_before_food_contact_cannot_grant_the_meal(self) -> None:
        before = self.session.snapshot().pet.satiety
        self.send(
            "station_start",
            {"station_id": "food_bowl", "action": "feed", "food_id": "wet_food"},
        )
        self.assertTrue(
            self.send(
                "station_cancel",
                {"episode_id": self.session.public_projection()["room"]["episode_id"]},
            )["ok"]
        )
        self.advance(4)
        self.assertLessEqual(self.session.snapshot().pet.satiety, before)

    def test_pending_write_retries_the_applied_care_without_applying_it_again(
        self,
    ) -> None:
        failure = StorageError(StorageFailureKind.IO, self.path, "fixture")
        with patch.object(SqliteStateStore, "save", side_effect=failure):
            reply = self.send("care", {"action": "pet"})
        self.assertEqual(reply["outcome"], "persistence_pending")
        changed = self.session.snapshot().pet.affection
        self.assertTrue(self.send("retry_save")["ok"])
        self.assertEqual(self.session.snapshot().pet.affection, changed)

    def test_unsafe_wall_corner_and_unknown_commands_do_not_move_the_cat(self) -> None:
        before = self.session.public_projection()["room"]
        self.assertFalse(self.send("call", {"x": 1, "depth": 1})["ok"])
        self.assertFalse(self.send("evaluate_python", {"source": "anything"})["ok"])
        self.assertEqual(self.session.public_projection()["room"], before)

    def test_processed_care_and_complete_result_share_one_sql_write(self) -> None:
        identity = uuid4().hex
        original = self.session._store.save
        with patch.object(self.session._store, "save", wraps=original) as save:
            reply = self.send("care", {"action": "pet"}, identity)
        self.assertTrue(reply["ok"])
        self.assertEqual(save.call_count, 1)
        record = SqliteStateStore(self.path).load_runtime()["journal"][-1]
        self.assertEqual(record["phase"], "complete")
        self.assertEqual(record["result"], reply["result"])
        self.assertEqual(reply["result"]["kind"], "care")
        self.assertIsInstance(reply["result"]["event_id"], str)
        changed = self.session.snapshot().pet.affection
        recovered = self.send("care", {"action": "pet"}, identity)
        self.assertEqual(recovered["result"], reply["result"])
        self.assertEqual(self.session.snapshot().pet.affection, changed)

    def test_retry_returns_original_typed_result_and_not_another_care_effect(
        self,
    ) -> None:
        identity = uuid4().hex
        failure = StorageError(StorageFailureKind.IO, self.path, "fixture")
        with patch.object(SqliteStateStore, "save", side_effect=failure):
            pending = self.send("care", {"action": "pet"}, identity)
        self.assertEqual(pending["outcome"], "persistence_pending")
        changed = self.session.snapshot().pet.affection
        # A malformed later request must not discard or reclassify the retained write.
        self.assertEqual(
            self.send("bowl_stock", {"food_id": "dry_food", "count": True})["outcome"],
            "rejected",
        )
        retry = self.send("retry_save")
        self.assertTrue(retry["ok"])
        self.assertEqual(retry["result"]["kind"], "care")
        self.assertEqual(
            retry["result"], self.send("care", {"action": "pet"}, identity)["result"]
        )
        self.assertEqual(self.session.snapshot().pet.affection, changed)

    def test_unexpected_partial_execution_is_uncertain_and_not_saved_or_replayed(
        self,
    ) -> None:
        before = self.session.snapshot().pet.affection
        execute = self.session.execute_browser

        def partial(name: str, args: dict[str, Any]) -> Any:
            execute(name, args)
            raise RuntimeError("fixture after mutation")

        with patch.object(self.session, "execute_browser", side_effect=partial):
            reply = self.send("care", {"action": "pet"})
        self.assertEqual(reply["outcome"], "uncertain")
        self.assertGreater(self.session.snapshot().pet.affection, before)
        self.assertEqual(self.send("care", {"action": "pet"})["outcome"], "uncertain")
        self.assertEqual(
            SqliteStateStore(self.path).load_session().state.affection, before
        )

    def test_strict_inputs_reject_coercions_and_invalid_food_before_movement(
        self,
    ) -> None:
        before = self.session.public_projection()
        for count in (True, 1.5, "1"):
            with self.subTest(count=count):
                self.assertEqual(
                    self.send("bowl_stock", {"food_id": "dry_food", "count": count})[
                        "outcome"
                    ],
                    "rejected",
                )
        reply = self.send(
            "station_start",
            {"station_id": "food_bowl", "action": "feed", "food_id": "missing"},
        )
        self.assertEqual(reply["outcome"], "rejected")
        self.assertEqual(self.session.public_projection()["room"], before["room"])
        self.assertEqual(self.session.public_projection()["bowls"], before["bowls"])

    def test_stale_station_cancel_does_not_cancel_the_current_episode(self) -> None:
        first = self.send(
            "station_start",
            {"station_id": "food_bowl", "action": "feed", "food_id": "dry_food"},
        )
        self.assertTrue(
            self.send("station_cancel", {"episode_id": first["result"]})["ok"]
        )
        second = self.send(
            "station_start", {"station_id": "water_bowl", "action": "drink"}
        )
        self.assertTrue(second["ok"])
        self.assertFalse(
            self.send("station_cancel", {"episode_id": first["result"]})["ok"]
        )
        self.assertEqual(
            self.session.public_projection()["room"]["episode_id"], second["result"]
        )

    def test_ticks_do_not_reward_physical_play_without_a_visible_completion(
        self,
    ) -> None:
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), fun=30)
        )
        self.assertTrue(self.send("play_start", {"station_id": "mouse"})["ok"])
        self.advance(15)
        view = self.session.public_projection()
        cue = view["presentation"]["physical_play"]
        self.assertIsNotNone(cue)
        self.assertLess(self.session.snapshot().pet.fun, 30)
        before = self.session.snapshot().pet.fun
        completed = self.send(
            "play_unit_complete", {"episode_id": cue["episode_id"], "unit": cue["unit"]}
        )
        self.assertTrue(completed["ok"])
        self.assertAlmostEqual(self.session.snapshot().pet.fun - before, 6)
        self.assertFalse(
            self.send(
                "play_unit_complete",
                {"episode_id": cue["episode_id"], "unit": cue["unit"]},
            )["ok"]
        )
        self.advance(0.25)
        self.assertEqual(
            self.session.public_projection()["last_result"]["event_id"],
            completed["result"]["event_id"],
        )

    def test_horoscope_batch_retains_the_original_reading_after_save_failure(
        self,
    ) -> None:
        self.assertTrue(self.send("settings", {"zodiac_sign": "aries"})["ok"])
        identity = uuid4().hex
        failure = StorageError(StorageFailureKind.IO, self.path, "fixture")
        with patch.object(SqliteStateStore, "save", side_effect=failure):
            pending = self.send("horoscope", identity=identity)
        self.assertEqual(pending["outcome"], "persistence_pending")
        selected = self.session.horoscope_snapshot()
        retry = self.send("retry_save")
        self.assertTrue(retry["ok"])
        self.assertTrue(retry["result"])
        self.assertEqual(self.session.horoscope_snapshot(), selected)
        self.assertEqual(
            self.send("horoscope", identity=identity)["result"], retry["result"]
        )

    def test_completed_station_result_surfaces_once_and_refusal_has_no_brush_pose(
        self,
    ) -> None:
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), hygiene=100)
        )
        self.assertTrue(self.send("care", {"action": "groom"})["ok"])
        result = None
        for _ in range(60):
            self.clock.advance(0.25)
            reply = self.send("tick")
            if reply["result"]:
                result = reply["result"]
                view = reply["snapshot"]
                self.assertNotEqual(view["presentation"]["clip"], "chilling")
                break
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["care"]["effect"], "groom_satisfied")
        self.clock.advance(0.25)
        following = self.send("tick")
        self.assertIsNone(following["result"])
        self.assertEqual(
            following["snapshot"]["last_result"]["event_id"], result["event_id"]
        )
