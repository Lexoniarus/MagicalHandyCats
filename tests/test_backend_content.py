"""Social consent/admission, visibility, reading recovery and atomic persistence."""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from magical_handy_cats.application.social_content import SocialCategory
from magical_handy_cats.application.social_fetch import SocialFetchResult
from magical_handy_cats.application.storage_contracts import (
    StorageError,
    StorageFailureKind,
)
from magical_handy_cats.host.contracts import PendingSaveError
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.pet.horoscope import ZODIAC_SIGNS
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class BackendContentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cat.db"
        self.clock, self.worker = FakeClock(), ManualSocialWorker()
        self.session = self.open_session()

    def open_session(self) -> CatSession:
        return CatSession.open(
            self.path,
            clock=self.clock,
            worker=self.worker,
            rng=random.Random(3),
        )

    def tick(self, count: int = 1) -> None:
        for _ in range(count):
            self.clock.advance(1)
            self.session.tick()

    def finish_speech(self) -> list[str]:
        shown: list[str] = []
        for _ in range(80):
            speech = self.session.speech_snapshot()
            if speech.text:
                shown.append(speech.text)
                self.session.acknowledge_speech(speech.id)
                self.session.next_speech()
            self.tick()
            if not self.session.speech_snapshot().active:
                return shown
        self.fail("Reading did not complete")

    def test_social_opt_in_and_quota_are_durable_before_worker_dispatch(self) -> None:
        self.assertFalse(self.worker.requests)
        self.session.update_settings(online_social=True)
        self.assertTrue(self.worker.requests)
        loaded = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertTrue(loaded.settings.online_social)
        self.assertTrue(loaded.social_history.requests.attempts)
        self.session.update_settings(online_social=False)
        requests = len(self.worker.requests)
        self.tick(20)
        self.assertEqual(len(self.worker.requests), requests)

    def test_failed_consent_write_starts_no_worker_and_retry_preserves_preference(
        self,
    ) -> None:
        error = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        with patch.object(SqliteStateStore, "save", side_effect=error):
            with self.assertRaises(StorageError):
                self.session.update_settings(online_social=True)
        self.assertFalse(self.worker.requests)
        self.assertTrue(self.session.snapshot().save_pending)
        self.session.retry_save()
        self.tick()
        self.assertTrue(self.worker.requests)

    def test_failed_quota_reservation_never_starts_http(self) -> None:
        original, calls = SqliteStateStore.save, 0

        def save(store, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise StorageError(StorageFailureKind.IO, self.path, "Quota failure")
            return original(store, *args, **kwargs)

        with patch.object(SqliteStateStore, "save", save):
            with self.assertRaises(StorageError):
                self.session.update_settings(online_social=True)
        self.assertFalse(self.worker.requests)
        with self.assertRaises(PendingSaveError):
            self.session.select_social("single")
        self.session.retry_save()
        loaded = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertEqual(len(loaded.social_history.requests.attempts), 1)

    def test_reviewed_joke_is_available_without_a_provider_reply_and_not_repeated(
        self,
    ) -> None:
        self.session.update_settings(online_social=True)
        self.session.select_social("twopart")
        _, first = self.session.social_snapshot()
        assert first is not None
        self.assertEqual(first.category, SocialCategory.TWO_PARTS)
        self.assertTrue(first.license_name)
        shown = self.finish_speech()
        self.assertGreaterEqual(len(shown), 3)
        self.session.select_social("twopart")
        _, second = self.session.social_snapshot()
        assert second is not None
        self.assertNotEqual(second.fingerprint, first.fingerprint)
        loaded = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertEqual(len(loaded.social_history.entries), 2)

    def test_unacknowledged_dialogue_cannot_complete_by_waiting(self) -> None:
        self.session.update_settings(online_social=True)
        self.session.select_social("twopart")
        before = self.session.speech_snapshot()
        self.tick(12)
        self.assertEqual(self.session.speech_snapshot().id, before.id)
        self.assertTrue(self.session.speech_snapshot().active)
        self.session.next_speech()
        self.assertEqual(self.session.speech_snapshot().id, before.id)
        self.assertGreaterEqual(len(self.finish_speech()), 3)

    def test_disabling_social_discards_a_late_provider_reply(self) -> None:
        self.session.update_settings(online_social=True)
        category, token = self.worker.requests[0]
        self.session.select_social("fact")
        self.session.update_settings(online_social=False)
        self.worker.result = SocialFetchResult(token, category, failure="temporary")
        self.tick()
        self.assertIsNone(self.session.social_snapshot()[1])
        self.assertFalse(self.session.speech_snapshot().active)

    def test_horoscope_requires_sign_and_never_uses_network(self) -> None:
        self.assertFalse(self.session.read_horoscope())
        self.assertFalse(self.path.exists())
        self.session.update_settings(zodiac_sign="aries")
        self.assertTrue(self.session.read_horoscope())
        self.assertFalse(self.worker.requests)
        day = self.session.horoscope_snapshot().days[0]
        assert day.reading is not None
        self.assertIsNotNone(day.reading.sky)
        self.assertEqual(day.index, 0)

    def test_reading_progress_survives_reopen_and_expiry_does_not_renew(self) -> None:
        self.session.update_settings(zodiac_sign="aries")
        self.session.read_horoscope()
        self.tick()
        opening = self.session.speech_snapshot()
        self.assertTrue(opening.text)
        self.session.acknowledge_speech(opening.id)
        self.session.next_speech()
        previous = self.session.horoscope_snapshot().days[0]
        self.assertGreater(previous.index, 0)
        self.session.suspend()
        self.session = self.open_session()
        self.assertEqual(
            self.session.horoscope_snapshot().days[0].index, previous.index
        )
        self.assertTrue(self.session.read_horoscope())
        self.finish_speech()
        day = self.session.horoscope_snapshot().days[0]
        self.assertTrue(day.completed)
        self.assertIsNotNone(day.expires_at)
        expires = day.expires_at
        social = self.session.snapshot().pet.social
        self.assertTrue(self.session.read_horoscope())
        self.assertEqual(self.session.snapshot().pet.social, social)
        self.finish_speech()
        self.assertEqual(self.session.horoscope_snapshot().days[0].expires_at, expires)
        self.assertIsNotNone(expires)
        assert expires is not None
        self.clock.advance(expires - self.clock.wall + 1)
        self.session.tick()
        self.assertFalse(self.session.read_horoscope())

    def test_failed_reading_admission_rolls_back_credit_book_and_history(self) -> None:
        self.session.update_settings(zodiac_sign="aries")
        before, world = self.session.snapshot(), self.session.world_snapshot()
        error = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        with patch.object(SqliteStateStore, "save", side_effect=error):
            with self.assertRaises(StorageError):
                self.session.read_horoscope()
        self.assertEqual(self.session.snapshot(), before)
        self.assertEqual(self.session.world_snapshot().objects, world.objects)
        # World identities are never reused, including aborted admissions.
        self.assertGreaterEqual(
            self.session.world_snapshot().next_instance_id, world.next_instance_id
        )
        self.assertFalse(self.session.horoscope_snapshot().days)
        self.assertTrue(self.session.read_horoscope())

    def test_failed_reading_progress_can_resume_the_last_durable_cue(self) -> None:
        self.session.update_settings(zodiac_sign="aries")
        self.session.read_horoscope()
        error = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        self.clock.advance(1)
        with patch.object(SqliteStateStore, "save", side_effect=error):
            with self.assertRaises(StorageError):
                self.session.tick()
        self.assertFalse(self.session.snapshot().save_pending)
        self.assertEqual(self.session.horoscope_snapshot().days[0].index, 0)
        self.assertTrue(self.session.read_horoscope())
        self.finish_speech()
        self.assertTrue(self.session.horoscope_snapshot().days[0].completed)

    def test_real_offline_catalogue_covers_every_zodiac_sign(self) -> None:
        for sign in ZODIAC_SIGNS:
            with self.subTest(sign=sign):
                session = CatSession.open(
                    self.path.with_name(f"{sign}.db"),
                    clock=self.clock,
                    worker=ManualSocialWorker(),
                )
                session.update_settings(zodiac_sign=sign)
                self.assertTrue(session.read_horoscope())

    def test_expired_unfinished_book_does_not_break_ticks_after_reopening(self) -> None:
        self.session.update_settings(zodiac_sign="aries", spontaneous_talk=False)
        self.assertTrue(self.session.read_horoscope())
        self.clock.advance(86400)
        self.session.tick()
        history = self.session.horoscope_snapshot()
        self.assertFalse(history.days[0].completed)
        self.session = self.open_session()
        # Terminal World objects are omitted from the saved physical stock;
        # their allocated identities can still be bound in reading history.
        self.assertFalse(any(i.definition_id == "horoscope_book"
                             for i in self.session.world_snapshot().objects))
        self.session.tick()
        self.session.tick()
        self.assertEqual(self.session.horoscope_snapshot(), history)

    def test_close_releases_workers_and_rejects_further_mutations(self) -> None:
        self.session.close()
        self.session.close()
        self.assertTrue(self.worker.closed)
        with self.assertRaises(RuntimeError):
            self.session.perform_care("pet")

    def test_failed_joke_admission_retry_does_not_choose_or_credit_twice(self) -> None:
        self.session.update_settings(online_social=True)
        error = StorageError(StorageFailureKind.IO, self.path, "Synthetic failure")
        with patch.object(SqliteStateStore, "save", side_effect=error):
            with self.assertRaises(StorageError):
                self.session.select_social("twopart")
        _, pending = self.session.social_snapshot()
        self.assertIsNotNone(pending)
        before = self.session.snapshot().pet
        self.session.retry_save()
        self.assertEqual(self.session.social_snapshot()[1], pending)
        self.assertEqual(self.session.snapshot().pet, before)
        loaded = SqliteStateStore(self.path).load_session(now=self.clock.wall)
        self.assertEqual(len(loaded.social_history.entries), 1)
