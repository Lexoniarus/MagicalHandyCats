"""Real finite intake, migration boundaries and physical activity evidence."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from magical_handy_cats.application.active_time import SessionInputs
from magical_handy_cats.application.cat_stations import CatStationCoordinator
from magical_handy_cats.application.session import PetSessionRestorer
from magical_handy_cats.application.session_time import SessionTimeProgression
from magical_handy_cats.application.settings import PetSettings
from magical_handy_cats.application.social_history import SocialContentHistory
from magical_handy_cats.application.storage_contracts import SaveRevision
from magical_handy_cats.infrastructure.legacy_pet_codec import decode_legacy_pet
from magical_handy_cats.infrastructure.pet_codec import encode_pet_state
from magical_handy_cats.infrastructure.sqlite.station_rows import (
    decode_stations,
    encode_stations,
)
from magical_handy_cats.infrastructure.sqlite.store import SqliteStateStore
from magical_handy_cats.infrastructure.world_catalog import build_domain_definitions
from magical_handy_cats.pet.care_result import CareEffect
from magical_handy_cats.pet.food_catalog import DEFAULT_CATALOG
from magical_handy_cats.pet.mind.adaptive_models import AdaptiveMemory
from magical_handy_cats.pet.mind.catalog import render_wish_text
from magical_handy_cats.pet.mind.object_memory import ObjectMemory
from magical_handy_cats.pet.moodlets import MoodletId
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.pet.wish_catalog import WISH_CATALOG
from magical_handy_cats.pet.wishes import ActiveWish, WishTargetMode
from magical_handy_cats.world.contracts import WorldSurface
from magical_handy_cats.world.state import WorldState

NOW = 1_800_000_000.0


def progression(
    pet: PetState, stations: CatStationCoordinator
) -> SessionTimeProgression:
    world = WorldState(
        WorldSurface(180, 320), build_domain_definitions(DEFAULT_CATALOG)
    )
    return SessionTimeProgression(world, ObjectMemory(), stations=stations)


def advance(
    pet: PetState,
    service: SessionTimeProgression,
    seconds: float,
    *,
    offline: bool = True,
) -> None:
    service.advance(
        pet,
        SessionInputs(pet.updated_at + seconds, 0, False, False, False, False, None),
        seconds,
        reconstruct=offline,
    )


class CatStationTests(unittest.TestCase):
    def test_all_supported_wishes_render_including_generic_and_new_targets(
        self,
    ) -> None:
        for definition in WISH_CATALOG.definitions.values():
            with self.subTest(wish=definition.id):
                reference = (
                    None
                    if definition.target_mode == WishTargetMode.ANY
                    else definition.targets[0]
                )
                target = definition.bind_target(reference)
                wish = ActiveWish(
                    1,
                    definition.id,
                    target.target_id or "",
                    0,
                    100,
                    goal=definition.goal_for_target(target),
                    target=target,
                )
                text = render_wish_text(wish)
                self.assertTrue(text.strip())
                self.assertNotIn("{", text)

    def test_seventh_need_decays_and_legacy_absence_does_not(self) -> None:
        pet = PetState(updated_at=NOW)
        pet.advance(NOW + 3600)
        self.assertAlmostEqual(pet.hydration, 71)
        legacy = PetState(updated_at=NOW, hydration_since=None)
        legacy.advance(NOW + 3600)
        self.assertAlmostEqual(legacy.mood, 56.0)
        legacy.advance(NOW + 24 * 3600)
        self.assertEqual(legacy.hydration, 75)
        legacy.introduce_hydration(NOW + 24 * 3600)
        legacy.advance(NOW + 25 * 3600)
        self.assertAlmostEqual(legacy.hydration, 71)

    def test_water_has_its_own_effect_and_no_energy_gain(self) -> None:
        pet = PetState(updated_at=NOW, hydration=35, energy=20)
        stations = CatStationCoordinator(pet)
        result = stations.consume_bowl("water")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.effect, CareEffect.WATER_CONSUMED)
        self.assertEqual(result.consumed_item_id, "water")
        self.assertEqual(pet.hydration, 60)
        self.assertEqual(pet.energy, 20)
        self.assertEqual(len(stations.snapshot().water), 3)

    def test_direct_and_stocked_intake_share_the_pet_cooldown(self) -> None:
        pet = PetState(updated_at=NOW, satiety=20)
        stations = CatStationCoordinator(pet)
        pet.interact("feed", food_id="dry_food", now=NOW)
        before = stations.snapshot()
        self.assertIsNone(stations.consume_bowl("food"))
        self.assertEqual(stations.snapshot(), before)
        self.assertEqual(pet.satiety, 50)
        pet.advance(NOW + 30)
        self.assertIsNotNone(stations.consume_bowl("food"))
        self.assertEqual(len(stations.snapshot().food), 3)

    def test_foreground_progression_waits_for_actual_arrival(self) -> None:
        pet = PetState(updated_at=NOW, satiety=10, hydration=10)
        stations = CatStationCoordinator(pet)
        advance(pet, progression(pet, stations), 60, offline=False)
        self.assertEqual(len(stations.snapshot().food), 4)
        self.assertEqual(len(stations.snapshot().water), 4)

    def test_offline_intake_respects_reachability_and_actual_route_cost(self) -> None:
        pet = PetState(updated_at=NOW, hydration=40, satiety=100)
        arrived: list[str] = []
        stations = CatStationCoordinator(
            pet,
            accessible=lambda station: station == "water_bowl",
            travel_seconds=lambda _station: 60,
            arrive=arrived.append,
        )
        service = progression(pet, stations)
        advance(pet, service, 30)
        self.assertEqual(len(stations.snapshot().water), 4)
        advance(pet, service, 30)
        self.assertEqual(arrived, ["water_bowl"])
        self.assertEqual(len(stations.snapshot().water), 3)

    def test_offline_stock_is_finite_and_does_not_replenish_on_restore(self) -> None:
        pet = PetState(updated_at=NOW)
        stations = CatStationCoordinator(pet)
        service = progression(pet, stations)
        advance(pet, service, 48 * 3600)
        saved = stations.snapshot()
        self.assertEqual((len(saved.food), len(saved.water)), (0, 0))
        self.assertEqual((saved.offline_food, saved.offline_water), (4, 4))
        restored = CatStationCoordinator(pet, decode_stations(encode_stations(saved)))
        self.assertEqual(restored.snapshot(), saved)
        self.assertEqual(saved.next_portion_id, 9)

    def test_threshold_integration_is_independent_of_call_partition(self) -> None:
        coarse, fine = PetState(updated_at=NOW), PetState(updated_at=NOW)
        left, right = CatStationCoordinator(coarse), CatStationCoordinator(fine)
        advance(coarse, progression(coarse, left), 8 * 3600)
        service = progression(fine, right)
        for _ in range(96):
            advance(fine, service, 300)
        self.assertAlmostEqual(coarse.hydration, fine.hydration, places=6)
        self.assertAlmostEqual(coarse.satiety, fine.satiety, places=6)
        self.assertEqual(left.snapshot().food, right.snapshot().food)
        self.assertEqual(left.snapshot().water, right.snapshot().water)

    def test_physical_play_requires_contact_time_and_has_no_game_score(self) -> None:
        pet = PetState(updated_at=NOW, fun=30)
        stations = CatStationCoordinator(pet)
        stations.start_play("mouse_play", joint=True, episode_id="episode")
        with self.assertRaises(ValueError):
            stations.complete_play_unit("episode", 1, visible=True)
        stations.mark_play_contact("episode")
        pet.advance(NOW + 5)
        before = pet.fun
        result = stations.complete_play_unit("episode", 1, visible=True)
        self.assertAlmostEqual(pet.fun - before, 6)
        self.assertFalse(result.complete)
        with self.assertRaises(ValueError):
            stations.complete_play_unit("episode", 1, visible=True)
        stations.cancel_play()
        with self.assertRaises(ValueError):
            stations.start_play("scratch_post", joint=True, episode_id="other")

    def test_autonomous_play_does_not_invent_personal_contact(self) -> None:
        pet = PetState(updated_at=NOW, fun=30)
        stations = CatStationCoordinator(pet)
        before = pet.friendship_history
        stations.start_play("scratch_post", joint=False, episode_id="alone")
        stations.mark_play_contact("alone")
        pet.restore_checkpoint(replace(pet.capture_checkpoint(), lived_seconds=5))
        stations.complete_play_unit("alone", 1, visible=True)
        self.assertEqual(pet.friendship_history, before)

    def test_real_legacy_restore_does_not_backdate_water_or_starter_stock(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = SqliteStateStore(Path(folder) / "cat.sqlite3")
            store.save(
                PetState(updated_at=NOW, hydration_since=None),
                PetSettings(),
                expected_revision=SaveRevision(),
                adaptive=AdaptiveMemory(),
                social_history=SocialContentHistory(),
            )
            restored = PetSessionRestorer(
                store, wall_time=lambda: NOW + 86400
            ).restore()
            self.assertEqual(restored.state.hydration, 75)
            self.assertEqual(restored.state.hydration_since, NOW + 86400)
            self.assertFalse(
                any(
                    e.definition_id == MoodletId.THIRSTY
                    for e in restored.state.moodlets.active
                )
            )
            assert restored.stations is not None
            self.assertEqual(len(restored.stations.food), 4)
            self.assertEqual(restored.stations.offline_water, 0)
            store.save(
                restored.state,
                restored.settings,
                expected_revision=restored.revision,
                adaptive=AdaptiveMemory(),
                social_history=SocialContentHistory(),
                stations=restored.stations,
            )
            again = PetSessionRestorer(store, wall_time=lambda: NOW + 86400).restore()
            self.assertEqual(again.stations, restored.stations)

    def test_joint_physical_evidence_round_trips_without_a_fake_game(self) -> None:
        pet = PetState(updated_at=NOW, fun=30)
        stations = CatStationCoordinator(pet)
        stations.start_play("mouse_play", joint=True, episode_id="persisted")
        stations.mark_play_contact("persisted")
        pet.advance(NOW + 5)
        stations.complete_play_unit("persisted", 1, visible=True)
        restored = decode_legacy_pet(encode_pet_state(pet), now=pet.updated_at)
        self.assertEqual(restored.moodlets.care_evidence, pet.moodlets.care_evidence)
        self.assertEqual(
            decode_stations(encode_stations(stations.snapshot())), stations.snapshot()
        )


if __name__ == "__main__":
    unittest.main()
