"""Real version-seven databases upgrade without inventing old hygiene evidence."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from magical_handy_cats.application.settings import PetSettings
from magical_handy_cats.application.social_content import SocialCategory
from magical_handy_cats.application.social_history import (
    SocialContentHistory,
    SocialContentReceipt,
)
from magical_handy_cats.application.storage_contracts import SaveRevision, StorageError
from magical_handy_cats.infrastructure.friendship_codec import (
    decode_friendship,
    encode_friendship,
)
from magical_handy_cats.infrastructure.pet_codec import (
    decode_pet_state,
    encode_pet_state,
)
from magical_handy_cats.infrastructure.sqlite import schema
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.pet.mind.adaptive_models import AdaptiveMemory
from magical_handy_cats.pet.state import PetState

NOW = 1_800_000_000.0


def quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class HygieneMigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path, self.seed = self.folder / "v7.db", self.folder / "seed.db"
        pet = PetState(satiety=0, updated_at=NOW)
        pet.advance(NOW + 7200)
        pet.interact("pet", now=NOW + 7200)
        self.pet = pet
        self.settings = PetSettings(zodiac_sign="leo")
        self.social = SocialContentHistory((
            SocialContentReceipt(SocialCategory.FACT, "uselessfacts:fixture", "a" * 64),
        ))
        SqliteStateStore(self.seed).save(
            pet,
            self.settings,
            expected_revision=SaveRevision(),
            adaptive=AdaptiveMemory(),
            social_history=self.social,
        )
        self.create_version_seven()

    def create_version_seven(self) -> None:
        """Use delivered DDL and copy only fields supported before hygiene.

        Current runtime writers must continue requiring all six needs. This
        isolated fixture strips the new column/cursors without weakening them.
        """
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute(f"PRAGMA application_id={schema.APPLICATION_ID}")
            for migration in schema.MIGRATIONS[:7]:
                for statement in migration.statements:
                    connection.execute(statement)
                connection.execute(
                    "INSERT INTO schema_migrations VALUES (?,?,0)",
                    (migration.version, migration.name),
                )
            connection.execute("PRAGMA user_version=7")
            connection.execute("ATTACH DATABASE ? AS fixture", (str(self.seed),))
            names = [
                r[0]
                for r in connection.execute(
                    "SELECT name FROM main.sqlite_schema WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%' AND name!='schema_migrations'",
                )
            ]
            for name in names:
                columns = [
                    r[1]
                    for r in connection.execute(
                        f"PRAGMA main.table_info({quoted(name)})",
                    )
                ]
                fields = ",".join(quoted(c) for c in columns)
                filter_need = (
                    " WHERE need NOT IN ('hygiene','hydration')"
                    if name
                    in (
                        "need_exposure_buckets",
                        "poor_care_cursors",
                    )
                    else ""
                )
                connection.execute(
                    f"INSERT INTO main.{quoted(name)} ({fields}) "
                    f"SELECT {fields} FROM fixture.{quoted(name)}{filter_need}",
                )
            connection.commit()

    def test_version_seven_upgrade_preserves_progress_and_adds_safe_hygiene(
        self,
    ) -> None:
        loaded = SqliteStateStore(self.path).load_session(now=NOW + 7200)
        self.assertEqual(loaded.revision.value, 1)
        self.assertEqual(loaded.state.hygiene, 75)
        for name in (
            "satiety",
            "energy",
            "social",
            "affection",
            "fun",
            "mood",
            "friendship",
            "lived_seconds",
            "updated_at",
            "wishes",
        ):
            self.assertEqual(getattr(loaded.state, name), getattr(self.pet, name))
        self.assertEqual(loaded.settings, self.settings)
        self.assertEqual(loaded.social_history, self.social)
        for old, new in zip(
            self.pet.friendship_history.critical,
            loaded.state.friendship_history.critical,
            strict=True,
        ):
            self.assertEqual(new.critical[:5], old.critical[:5])
            self.assertEqual(new.zero[:5], old.zero[:5])
            self.assertEqual((new.critical[5], new.zero[5]), (0, 0))
        evidence = loaded.state.moodlets.poor_care
        assert evidence is not None
        self.assertEqual(evidence.needs[5].accounted.at, 7200)
        self.assertFalse(evidence.needs[5].exposed)
        self.assertEqual(evidence.needs[5].handled_level, 0)
        self.assertEqual(
            loaded.state.moodlets.care_evidence, self.pet.moodlets.care_evidence
        )
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone(),
                (schema.SCHEMA_VERSION,),
            )
            self.assertEqual(
                connection.execute("PRAGMA foreign_key_check").fetchall(), []
            )

    def test_upgrade_keeps_an_unmodified_version_seven_backup(self) -> None:
        SqliteStateStore(self.path).load_session()
        backups = list(self.folder.glob(".v7.db.schema-v7-*.sqlite3"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (7,))
            self.assertNotIn(
                "hygiene",
                [
                    r[1]
                    for r in connection.execute(
                        "PRAGMA table_info(pet_state)",
                    )
                ],
            )
            self.assertEqual(
                connection.execute("SELECT revision FROM save_state").fetchone(), (1,)
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM need_exposure_buckets WHERE need='hygiene'",
                ).fetchone(),
                (0,),
            )

    def test_failed_upgrade_rolls_back_ddl_rows_version_and_revision(self) -> None:
        failed = schema.SchemaMigration(
            8,
            "hygiene_need",
            (
                *schema.MIGRATIONS[7].statements[:5],
                "INVALID SQL",
            ),
        )
        with patch.object(schema, "MIGRATIONS", (*schema.MIGRATIONS[:7], failed)):
            with self.assertRaises(StorageError):
                SqliteStateStore(self.path).load_session()
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (7,))
            self.assertNotIn(
                "hygiene",
                [
                    r[1]
                    for r in connection.execute(
                        "PRAGMA table_info(pet_state)",
                    )
                ],
            )
            self.assertEqual(
                connection.execute("SELECT revision FROM save_state").fetchone(), (1,)
            )
            self.assertFalse(
                connection.execute(
                    "SELECT name FROM sqlite_schema WHERE name LIKE 'previous_%'",
                ).fetchall()
            )
        self.assertEqual(SqliteStateStore(self.path).load_session().state.hygiene, 75)

    def test_upgraded_state_can_be_groomed_and_saved_with_six_cursors(self) -> None:
        store = SqliteStateStore(self.path)
        loaded = store.load_session()
        loaded.state.interact("groom", now=NOW + 7200)
        store.save(
            loaded.state,
            loaded.settings,
            expected_revision=loaded.revision,
            adaptive=loaded.adaptive_memory,
            social_history=loaded.social_history,
        )
        restored = store.load_session()
        self.assertEqual(restored.state.hygiene, 100)
        self.assertEqual(restored.revision.value, 2)
        self.assertEqual(restored.state.moodlets, loaded.state.moodlets)

    def test_legacy_relationship_and_cursors_expand_without_fabricated_exposure(
        self,
    ) -> None:
        raw = encode_pet_state(self.pet)
        del raw["hygiene"]
        old = raw["relationship"]
        old["version"] = 1
        for bucket in old["critical"]:
            bucket["critical"] = bucket["critical"][:5]
            bucket["zero"] = bucket["zero"][:5]
        del raw["moodlets"]["poor_care"]["needs"]["hygiene"]
        restored = decode_pet_state(raw, now=NOW + 7200)
        self.assertEqual(restored.hygiene, 75)
        for bucket in restored.friendship_history.critical:
            self.assertEqual((bucket.critical[5], bucket.zero[5]), (0, 0))
        evidence = restored.moodlets.poor_care
        assert evidence is not None
        self.assertEqual(evidence.needs[5].accounted.at, 7200)
        encoded = encode_friendship(restored.friendship_history)
        self.assertEqual(encoded["version"], 2)
        self.assertEqual(decode_friendship(encoded, 7200), restored.friendship_history)

    def test_current_database_cannot_silently_omit_the_hygiene_cursor(self) -> None:
        store = SqliteStateStore(self.path)
        store.load_session()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("DELETE FROM poor_care_cursors WHERE need='hygiene'")
            connection.commit()
        with self.assertRaises(StorageError):
            store.load_session()

    def test_invalid_hygiene_cannot_replace_a_valid_saved_checkpoint(self) -> None:
        store = SqliteStateStore(self.path)
        loaded = store.load_session()
        checkpoint = loaded.state.capture_checkpoint()
        for value in (-1, 101, float("nan"), float("inf")):
            loaded.state.restore_checkpoint(replace(checkpoint, hygiene=value))
            with self.subTest(value=value), self.assertRaises(StorageError):
                store.save(
                    loaded.state,
                    loaded.settings,
                    expected_revision=loaded.revision,
                    adaptive=loaded.adaptive_memory,
                    social_history=loaded.social_history,
                )
        self.assertEqual(store.load_session().state.capture_checkpoint(), checkpoint)
