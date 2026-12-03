"""Portrait adapters consume the same central station tuning as domain owners."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from magical_handy_cats.browser.endpoint import BrowserEndpoint
from magical_handy_cats.browser.validation import validate_arguments
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.sqlite.station_rows import (
    decode_stations,
    encode_stations,
)
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.pet.balance import BalanceCatalog, parse_balance
from tests.fakes import FakeClock
from tests.support.portrait import present_motion, present_toy_inspection
from tests.support.social import ManualSocialWorker


class StationConfigurationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = FakeClock()
        self.session = self.open_session("initial")

    def open_session(self, name: str) -> CatSession:
        session = CatSession.open(
            self.path / f"{name}.sqlite3",
            clock=self.clock,
            worker=ManualSocialWorker(),
            rng=random.Random(7),
        )
        session.save()
        return session

    def configure(
        self,
        *,
        stations: dict[str, int | float] | None = None,
        behavior: dict[str, int | float] | None = None,
    ) -> BalanceCatalog:
        source = (
            Path(__file__).resolve().parents[1]
            / "magical_handy_cats/data/balance.json"
        )
        raw = json.loads(source.read_text(encoding="utf-8"))
        raw["stations"].update(stations or {})
        raw["object_behavior"].update(behavior or {})
        balance = parse_balance(raw)
        for module in (
            "application.cat_stations",
            "browser.validation",
            "host.session",
            "host.autonomy",
            "host.toy_use",
            "host.room_commands",
            "host.portrait_session",
            "infrastructure.sqlite.station_rows",
            "pet.state",
        ):
            self.enterContext(patch(f"magical_handy_cats.{module}.BALANCE", balance))
        return balance

    def send(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        return json.loads(
            BrowserEndpoint(self.session).dispatch_json(
                json.dumps({
                    "protocol": "cat-room/v1",
                    "installationId": "station-config-test",
                    "requestId": uuid4().hex,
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

    def test_visible_units_share_configured_duration_and_maximum_with_the_owner(
        self,
    ) -> None:
        self.configure(stations={"play_unit_seconds": 7, "play_maximum_units": 3})
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), fun=30)
        )
        self.assertTrue(self.send("play_start", {"station_id": "mouse"})["ok"])
        cue = None
        for _ in range(80):
            self.advance(0.25)
            cue = self.session.public_projection()["presentation"]["physical_play"]
            if cue is not None:
                break
        assert cue is not None
        self.assertEqual(cue["duration"], 7)
        self.assertEqual(cue["maximum_units"], 3)
        self.advance(6.5)
        before = self.session.snapshot().pet.fun
        self.assertFalse(
            self.send(
                "play_unit_complete", {"episode_id": cue["episode_id"], "unit": 1}
            )["ok"]
        )
        self.assertEqual(self.session.snapshot().pet.fun, before)
        self.advance(0.5)
        self.assertTrue(
            self.send(
                "play_unit_complete", {"episode_id": cue["episode_id"], "unit": 1}
            )["ok"]
        )
        self.advance(7)
        self.assertTrue(
            self.send(
                "play_unit_complete", {"episode_id": cue["episode_id"], "unit": 2}
            )["ok"]
        )
        next_cue = self.session.public_projection()["presentation"]["physical_play"]
        self.assertEqual(next_cue["unit"], 3)
        self.assertEqual(next_cue["maximum_units"], 3)
        station_state = self.session._stations.snapshot()
        self.assertEqual(decode_stations(encode_stations(station_state)), station_state)
        loaded = SqliteStateStore(self.path / "initial.sqlite3").load_session(
            now=self.clock.wall_time()
        )
        self.assertEqual(loaded.stations, station_state)
        self.advance(7)
        self.assertTrue(
            self.send(
                "play_unit_complete", {"episode_id": cue["episode_id"], "unit": 3}
            )["ok"]
        )
        self.assertIsNone(self.session._stations.snapshot().play)
        self.assertTrue(self.session._toy.pending_return)
        self.assertIsNone(self.session._stations.snapshot().play)

    def test_capacity_above_four_is_exposed_validated_and_saved_without_loss(
        self,
    ) -> None:
        self.configure(stations={"capacity": 6})
        self.session = self.open_session("larger")
        initial = self.session.public_projection()["bowls"]
        self.assertEqual(initial["capacity"], 6)
        self.assertEqual(len(initial["food"]), 6)
        self.assertEqual(len(initial["water"]), 6)
        validate_arguments("bowl_stock", {"food_id": "dry_food", "count": 6})
        with self.assertRaises(ValueError):
            validate_arguments("bowl_stock", {"food_id": "dry_food", "count": 7})
        reopened = self.open_session("larger")
        self.assertEqual(reopened.public_projection()["bowls"], initial)

    def test_reducing_capacity_keeps_legacy_stock_and_refill_identity_monotonic(
        self,
    ) -> None:
        original = self.session._stations.snapshot()
        self.configure(stations={"capacity": 3})
        self.session = self.open_session("initial")
        self.assertEqual(self.session._stations.snapshot(), original)
        self.assertEqual(self.session.public_projection()["bowls"]["capacity"], 3)
        self.assertTrue(self.send("bowl_water")["ok"])
        self.assertEqual(self.session._stations.snapshot(), original)
        reopened = self.open_session("initial")
        self.assertEqual(reopened._stations.snapshot(), original)

    def test_autonomous_seeking_uses_the_same_tuned_need_thresholds(self) -> None:
        self.configure(
            stations={"seek_hydration": 20}, behavior={"seek_food_satiety": 40}
        )
        for need, high, low, expected in (
            ("hydration", 50, 19, "water_bowl"),
            ("satiety", 55, 39, "food_bowl"),
        ):
            with self.subTest(need=need):
                self.session = self.open_session(need)
                checkpoint = self.session._state.capture_checkpoint()
                self.session._state.restore_checkpoint(
                    replace(checkpoint, **{need: high})
                )
                self.advance(0.25)
                self.assertIsNone(self.session.public_projection()["room"]["station"])
                self.session._state.restore_checkpoint(
                    replace(checkpoint, **{need: low})
                )
                self.advance(0.25)
                self.assertEqual(
                    self.session.public_projection()["room"]["station"], expected
                )

    def test_manual_play_obeys_the_same_configured_energy_gate(self) -> None:
        self.configure(stations={"play_minimum_energy": 30})
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), energy=25)
        )
        self.assertFalse(self.send("play_start", {"station_id": "mouse"})["ok"])
        self.assertIsNone(self.session.public_projection()["room"]["station"])


if __name__ == "__main__":
    unittest.main()
