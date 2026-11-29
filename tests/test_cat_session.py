"""Real core composition, persistence failures and acknowledged cat dialogue."""

from __future__ import annotations

import hashlib
import random
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from magical_handy_cats.application.storage_contracts import (
    StorageError,
    StorageFailureKind,
)
from magical_handy_cats.host.contracts import PendingSaveError
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.sqlite.schema import APPLICATION_ID
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from tests.fakes import FakeClock


class CatSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "cat.sqlite3"
        self.clock = FakeClock()

    def open_session(self) -> CatSession:
        return CatSession.open(
            self.path, clock=self.clock, rng=random.Random(17),
        )

    def test_open_and_snapshot_are_read_only(self) -> None:
        session = self.open_session()
        first = session.snapshot()
        self.assertFalse(self.path.exists())
        self.clock.advance(60)
        self.assertEqual(session.snapshot(), first)

    def test_default_host_clock_can_commit_a_real_temporary_session(self) -> None:
        session = CatSession.open(self.path)
        reply = session.perform_care("pet")
        self.assertGreater(reply.snapshot.revision, 0)
        self.assertFalse(reply.snapshot.save_pending)
        self.assertTrue(self.path.is_file())

    def test_tick_and_care_share_one_elapsed_interval(self) -> None:
        session = self.open_session()
        before = session.snapshot().pet.lived_seconds
        self.clock.advance(60)
        session.tick()
        session.perform_care("pet")
        session.tick()
        self.assertEqual(session.snapshot().pet.lived_seconds, before + 60)

    def test_suspend_elapsed_time_does_not_depend_on_a_paused_performance_clock(
        self,
    ) -> None:
        class PausedClock(FakeClock):
            def monotonic_time(self) -> float:
                return 1000.0

        clock = PausedClock()
        session = CatSession.open(self.path, clock=clock)
        before = session.snapshot().pet.lived_seconds
        clock.advance(3600)
        session.tick()
        self.assertEqual(session.snapshot().pet.lived_seconds, before + 3600)

    def test_wall_clock_jump_does_not_duplicate_known_elapsed_time(self) -> None:
        session = self.open_session()
        before = session.snapshot().pet.lived_seconds
        self.clock.wall += 3600
        session.tick()
        self.assertEqual(session.snapshot().pet.lived_seconds, before)

    def test_petting_returns_a_durable_reply_and_available_pochi_clip(self) -> None:
        session = self.open_session()
        reply = session.perform_care("pet")
        self.assertFalse(reply.snapshot.save_pending)
        self.assertGreater(reply.snapshot.revision, 0)
        self.assertIsNotNone(reply.animation)
        assert reply.animation is not None
        self.assertEqual(reply.animation.id, "tickle")
        self.assertEqual(reply.animation.frame_width, 64)
        self.assertTrue(self.path.exists())
        stored = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertEqual(stored.state.affection, reply.snapshot.pet.affection)
        self.assertFalse(stored.settings.observe_computer)
        self.assertFalse(stored.settings.learn_rhythm)
        self.assertFalse(stored.settings.auto_routine)

    def test_save_uses_its_own_sqlite_product_identity(self) -> None:
        session = self.open_session()
        session.save()
        with closing(sqlite3.connect(self.path)) as connection:
            identity = connection.execute("PRAGMA application_id").fetchone()
        self.assertEqual(identity, (APPLICATION_ID,))
        self.assertNotEqual(APPLICATION_ID, 0x41494B4F)

    def test_reopening_advances_closed_time_once(self) -> None:
        session = self.open_session()
        session.perform_care("pet")
        before = session.snapshot().pet.lived_seconds
        self.clock.advance(3600)
        reopened = self.open_session()
        self.assertEqual(reopened.snapshot().pet.lived_seconds, before + 3600)
        reopened.tick()
        self.assertEqual(reopened.snapshot().pet.lived_seconds, before + 3600)

    def test_manual_sleep_uses_an_available_sleep_clip(self) -> None:
        session = self.open_session()
        reply = session.perform_care("sleep")
        self.assertTrue(reply.snapshot.pet.sleeping)
        self.assertIsNotNone(reply.animation)
        assert reply.animation is not None
        self.assertEqual(reply.animation.id, "sleeping")
        self.assertEqual(self.open_session().snapshot().pet.sleeping, True)

    def test_undefined_cat_actions_are_rejected_before_mutation(self) -> None:
        session = self.open_session()
        before = session.snapshot()
        for action in ("feed", "energy_drink", "play", "unknown"):
            with self.subTest(action=action):
                with self.assertRaises(ValueError):
                    session.perform_care(action)
                self.assertEqual(session.snapshot(), before)
                self.assertFalse(self.path.exists())

    def test_dialogue_uses_new_copy_and_one_completion_receipt(self) -> None:
        session = self.open_session()
        reply = session.perform_care("talk")
        self.assertIn(reply.text, {
            "Du darfst erzählen. Das letzte Miau gehört mir.",
            "Das hier ist mein Revier. Du darfst bleiben.",
        })
        self.assertTrue(reply.dialogue)
        self.assertIsNotNone(reply.dialogue_receipt)
        assert reply.dialogue_receipt is not None
        self.clock.advance(20)
        self.assertTrue(session.acknowledge_dialogue(reply.dialogue_receipt))
        after = session.snapshot()
        self.assertFalse(session.acknowledge_dialogue(reply.dialogue_receipt))
        self.assertEqual(session.snapshot(), after)

    def test_unknown_receipt_cannot_grant_social_credit(self) -> None:
        session = self.open_session()
        before = session.snapshot()
        self.assertFalse(session.acknowledge_dialogue("unseen"))
        self.assertEqual(session.snapshot(), before)
        self.assertFalse(self.path.exists())

    def test_failed_save_blocks_input_and_retry_does_not_repeat_care(self) -> None:
        session = self.open_session()
        failure = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        with patch.object(SqliteStateStore, "save", side_effect=failure):
            with self.assertRaises(StorageError):
                session.perform_care("pet")
        pending = session.snapshot()
        self.assertTrue(pending.save_pending)
        self.assertEqual(pending.revision, 0)
        with self.assertRaises(PendingSaveError):
            session.perform_care("pet")
        with self.assertRaises(PendingSaveError):
            session.tick()
        with self.assertRaises(PendingSaveError):
            session.save()
        self.clock.advance(60)
        reply = session.retry_save()
        self.assertIsNotNone(reply)
        assert reply is not None
        self.assertEqual(reply.snapshot.pet, pending.pet)
        self.assertFalse(reply.snapshot.save_pending)
        reopened = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertEqual(reopened.state.affection, pending.pet.affection)
        self.assertIsNone(session.retry_save())
        session.tick()
        self.assertEqual(
            session.snapshot().pet.lived_seconds, pending.pet.lived_seconds + 60,
        )

    def test_stale_session_cannot_overwrite_newer_saved_state(self) -> None:
        first, stale = self.open_session(), self.open_session()
        first.perform_care("pet")
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with self.assertRaises(StorageError) as error:
            stale.perform_care("pet")
        self.assertEqual(error.exception.kind, StorageFailureKind.STALE_REVISION)
        self.assertTrue(stale.snapshot().save_pending)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), before)

    def test_upstream_database_is_rejected_without_modification(self) -> None:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA application_id = 0x41494B4F")
            connection.execute("CREATE TABLE sentinel (value TEXT)")
            connection.execute("INSERT INTO sentinel VALUES ('private')")
            connection.commit()
        before = self.path.read_bytes()
        with self.assertRaises(StorageError) as error:
            self.open_session()
        self.assertEqual(error.exception.kind, StorageFailureKind.INVALID_DATABASE)
        self.assertEqual(self.path.read_bytes(), before)

    def test_read_models_are_frozen_and_detached(self) -> None:
        session = self.open_session()
        snapshot = session.snapshot()
        with self.assertRaises(FrozenInstanceError):
            setattr(snapshot.pet, "affection", -1)
        self.assertIsInstance(snapshot.pet.meals_today, tuple)
        self.assertEqual(session.snapshot(), snapshot)

    def test_commands_require_the_composition_owner_thread(self) -> None:
        session = self.open_session()
        with ThreadPoolExecutor(max_workers=1) as executor:
            request = executor.submit(session.perform_care, "pet")
            with self.assertRaises(RuntimeError):
                request.result()
        self.assertFalse(self.path.exists())
