"""Real perception/custody composition in the fixed portrait geometry."""

from __future__ import annotations

import random
import unittest
from dataclasses import replace
from typing import Any
from unittest.mock import patch

from magical_handy_cats.application.active_time import ActiveSessionClock, SessionInputs
from magical_handy_cats.application.session_time import SessionTimeProgression
from magical_handy_cats.character.profile import CatProfile
from magical_handy_cats.host.items import CatItems
from magical_handy_cats.host.portrait_items import PortraitItems
from magical_handy_cats.host.portrait_recovery import recover_portrait_custody
from magical_handy_cats.host.portrait_session import PortraitSession
from magical_handy_cats.infrastructure.world_catalog import build_domain_definitions
from magical_handy_cats.pet.food_catalog import DEFAULT_CATALOG
from magical_handy_cats.pet.mind.adaptive import AdaptiveRoutine
from magical_handy_cats.pet.mind.object_memory import ObjectMemory
from magical_handy_cats.pet.moodlet_types import MoodletId
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.world.contracts import (
    ObjectFootprint,
    ObjectState,
    WorldSurface,
)
from magical_handy_cats.world.portrait import PortraitPoint
from magical_handy_cats.world.room import RoomPoint, RoomSpatialState
from magical_handy_cats.world.state import WorldState
from tests.fakes import FakeClock


class PortraitItemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.world = WorldState(WorldSurface(180, 320),
                                build_domain_definitions(DEFAULT_CATALOG))
        self.state = PetState(satiety=20, energy=90, updated_at=self.clock.wall)
        self.memory = ObjectMemory(now=self.clock.uptime)
        self.spatial = PortraitSession(self.world, self.execute)
        profile = CatProfile.load()
        self.items = CatItems(
            self.world, self.state, self.memory,
            profile.create_mind(started_at=self.clock.uptime, rng=random.Random(2)),
            AdaptiveRoutine(), clock=ActiveSessionClock(self.clock.elapsed_time),
            progression=SessionTimeProgression(self.world, self.memory),
            inputs=self.inputs,
        )
        self.owner = PortraitItems(self.world, self.items, self.state, self.memory,
                                   self.spatial, inputs=self.inputs)

    def inputs(self) -> SessionInputs:
        return SessionInputs(self.clock.wall, self.clock.uptime, False, False,
                             False, False, 1.0)

    def execute(self, action: str, _args: dict[str, Any]) -> None:
        self.fail(f"Unexpected station action during item movement: {action}")

    def advance(self, steps: int, *, acknowledge: bool = True,
                inspect: bool = True) -> None:
        for _ in range(steps):
            self.clock.advance(.2)
            self.spatial.advance(.2)
            self.owner.advance(.2)
            presentation = self.owner.presentation()
            if acknowledge and presentation["feedback"]:
                self.owner.acknowledge_feedback(presentation["feedback"]["id"])
            if acknowledge and inspect and presentation["inspection"]:
                self.owner.complete_inspection(presentation["inspection"]["id"])

    def test_placement_and_unseen_relocation_reveal_no_identity(self) -> None:
        item = self.owner.place("dry_food", 80, 92)
        self.assertEqual(self.memory.snapshot(), ())
        moved = self.owner.move(item.instance_id, item.revision, 145, 100)
        self.assertEqual(moved.instance_id, item.instance_id)
        self.assertEqual(self.memory.snapshot(), ())
        room = self.world.snapshot().room
        assert room is not None
        self.assertEqual(room.depth_for(item.instance_id), 100)

    def test_drag_cancel_returns_same_portion_and_rejects_gesture_replay(self) -> None:
        item = self.owner.place("dry_food", 80, 92)
        self.owner.drag_start(item.instance_id, item.revision, "gesture1", 90, 80)
        self.owner.drag_move("gesture1", 100, 95)
        self.owner.drag_cancel("gesture1")
        returned = self.world.get(item.instance_id)
        self.assertEqual(returned.state, ObjectState.RESTING)
        assert returned.position is not None
        self.assertEqual(returned.position.x, 80)
        room = self.world.snapshot().room
        assert room is not None
        self.assertEqual(room.depth_for(item.instance_id), 92)
        with self.assertRaises(ValueError):
            self.owner.drag_start(item.instance_id, returned.revision,
                                  "gesture1", 80, 92)

    def test_invalid_drag_start_is_atomic(self) -> None:
        item = self.owner.place("dry_food", 80, 92)
        before = self.world.snapshot()
        with self.assertRaises(ValueError):
            self.owner.drag_start(item.instance_id, item.revision, "invalid", 500, 80)
        self.assertEqual(self.world.snapshot(), before)

    def test_drop_settles_same_instance_without_immediate_intake(self) -> None:
        item = self.owner.place("dry_food", 80, 92)
        self.owner.drag_start(item.instance_id, item.revision, "drop", 90, 95)
        before = self.state.satiety
        self.assertFalse(self.owner.drag_drop("drop", 90, 95))
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.RESTING)
        self.assertEqual(len(self.world.snapshot().objects), 1)
        self.assertEqual(self.state.satiety, before)

    def test_forged_inspection_id_never_identifies_a_placed_item(self) -> None:
        self.owner.place("dry_food", 80, 92)
        self.assertFalse(self.owner.complete_inspection("object_1"))
        self.assertEqual(self.memory.snapshot(), ())

    def test_put_down_retains_requested_depth_and_updates_own_placement(self):
        item = self.owner.place("dry_food", 145, 100)
        self.owner.offer(item.instance_id, item.revision)
        held = self.world.get(item.instance_id)
        before = self.state.satiety
        self.owner.put_down(item.instance_id, held.revision, 140, 95)
        placed = self.world.get(item.instance_id)
        self.assertEqual(placed.state, ObjectState.RESTING)
        room = self.world.snapshot().room
        assert room is not None
        self.assertEqual(room.depth_for(item.instance_id), 95)
        known, = self.memory.snapshot()
        self.assertEqual((known.x, known.depth), (140, 95))
        self.assertEqual(self.owner.presentation()["phase"], "idle")
        self.assertEqual(self.state.satiety, before)

    def test_put_down_prevalidates_and_rolls_back_failed_depth_commit(self):
        item = self.owner.place("dry_food", 145, 100)
        self.owner.offer(item.instance_id, item.revision)
        held = self.world.get(item.instance_id)
        before = (self.world.snapshot(), self.memory.snapshot(),
                  self.state.capture_checkpoint())
        with self.assertRaises(ValueError):
            self.owner.put_down(item.instance_id, held.revision, 8, 3)
        self.assertEqual((self.world.snapshot(), self.memory.snapshot(),
                          self.state.capture_checkpoint()), before)
        with patch.object(self.world, "move_in_room", side_effect=OSError("failed")):
            with self.assertRaises(OSError):
                self.owner.put_down(item.instance_id, held.revision, 140, 95)
        self.assertEqual((self.world.snapshot(), self.memory.snapshot(),
                          self.state.capture_checkpoint()), before)
        self.assertEqual(self.owner.presentation()["phase"], "inspect")

    def test_placement_avoids_other_item_footprints_but_can_relocate_itself(self):
        item = self.owner.place("dry_food", 140, 95)
        with self.assertRaises(ValueError):
            self.owner.place("wet_food", 140, 95)
        self.owner.move(item.instance_id, item.revision, 141, 95)

    def test_new_placement_preserves_current_contact_and_committed_landing(self):
        before = self.world.snapshot()
        with self.assertRaises(ValueError):
            self.owner.place("dry_food", self.spatial.point.x,
                             self.spatial.point.depth)
        self.assertEqual(self.world.snapshot(), before)
        item = self.owner.place("dry_food", 145, 100)
        top = self.spatial.geometry.support("tree_top").point
        self.spatial._locate(top)
        self.spatial.support_id = "tree_top"
        self.spatial.start("floor", "chill", {}, support="tree_entry")
        self.spatial.advance(.3)
        landing = self.spatial.geometry.support("tree_entry").point
        before = self.world.snapshot()
        with self.assertRaises(ValueError):
            self.owner.move(item.instance_id, item.revision, landing.x, landing.depth)
        self.assertEqual(self.world.snapshot(), before)
        # Future walking waypoints are not broadly reserved against the user.
        self.owner.move(item.instance_id, item.revision, 140, 100)

    def test_legacy_overlapping_item_can_still_be_moved_away(self):
        item = self.world.place_resting("dry_food", self.spatial.point.x,
                                        ObjectFootprint(3, 3))
        room = self.world.snapshot().room
        assert room is not None
        self.world.locate_in_room(replace(
            room, object_depths=((item.instance_id, self.spatial.point.depth),),
        ))
        moved = self.owner.move(item.instance_id, item.revision, 145, 100)
        self.assertEqual(moved.instance_id, item.instance_id)

    def test_menu_handover_uses_same_portion_and_requires_real_inspection(self) -> None:
        item = self.owner.place("dry_food", 145, 100)
        before = self.state.satiety
        self.assertTrue(self.owner.offer(item.instance_id, item.revision))
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.PET_HELD)
        self.assertFalse(any(row.recognized for row in self.memory.snapshot()))
        self.assertEqual(self.state.satiety, before)
        self.assertIsNone(self.owner.presentation()["gesture_id"])
        self.advance(60)
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.CONSUMED)
        self.assertEqual(len(self.world.snapshot().objects), 1)
        self.assertIsNotNone(self.owner.last_consumption)
        self.assertIsNotNone(self.owner.consumption_id)

    def test_menu_handover_is_refused_while_sleeping_without_taking_item(self) -> None:
        item = self.owner.place("dry_food", 145, 100)
        self.state.interact("sleep", now=self.clock.wall)
        before = self.world.snapshot()
        self.assertFalse(self.owner.offer(item.instance_id, item.revision))
        self.assertEqual(self.world.snapshot(), before)

    def test_stale_or_early_inspection_receipts_do_not_unlock_recognition(self) -> None:
        item = self.owner.place("dry_food", 145, 100)
        self.owner.offer(item.instance_id, item.revision)
        inspection = self.owner.presentation()["inspection"]
        self.assertIsNotNone(inspection)
        self.assertFalse(self.owner.complete_inspection(inspection["id"]))
        self.assertFalse(self.owner.complete_inspection("stale-inspection"))
        self.advance(25, inspect=False)
        self.assertFalse(any(row.recognized for row in self.memory.snapshot()))
        self.assertTrue(self.owner.complete_inspection(inspection["id"]))
        self.advance(40)
        self.assertFalse(self.owner.complete_inspection(inspection["id"]))

    def test_autonomous_approach_inspection_and_once_only_consumption(self) -> None:
        item = self.owner.place("dry_food", 85, 92)
        before = self.state.satiety
        self.advance(240)
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.CONSUMED)
        self.assertGreater(self.state.satiety, before)
        after = self.state.satiety
        self.advance(40)
        self.assertLessEqual(self.state.satiety, after)

    def test_hidden_inspection_cannot_reveal_identity_or_consume(self) -> None:
        item = self.owner.place("dry_food", 85, 92)
        self.advance(180, inspect=False)
        self.assertEqual(self.owner.presentation()["phase"], "inspect")
        self.assertNotEqual(self.world.get(item.instance_id).state,
                            ObjectState.CONSUMED)
        self.assertFalse(any(known.recognized for known in self.memory.snapshot()))

    def test_visibility_uses_depth_and_unavailable_attention(self) -> None:
        self.world.locate_in_room(RoomSpatialState(RoomPoint(20, 20)))
        self.owner.place("dry_food", 150, 110)
        self.advance(15)
        self.assertEqual(self.memory.snapshot(), ())
        top = self.spatial.geometry.support("tree_top").point
        self.spatial.elevation = top.elevation
        self.world.locate_in_room(RoomSpatialState(RoomPoint(top.x, top.depth)))
        self.owner.place("wet_food", 80, 92)
        self.advance(15)
        self.assertEqual(self.memory.snapshot(), ())

    def test_saved_drag_recovers_to_origin_without_consumption(self) -> None:
        item = self.owner.place("dry_food", 80, 92)
        self.owner.drag_start(item.instance_id, item.revision, "saved", 120, 100)
        saved = self.owner.export()
        before = self.state.satiety
        restored = PortraitItems(self.world, self.items, self.state, self.memory,
                                 self.spatial, inputs=self.inputs, saved=saved)
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.RESTING)
        position = self.world.get(item.instance_id).position
        assert position is not None
        self.assertEqual(position.x, 80)
        self.assertIsNone(restored.presentation()["gesture_id"])
        self.assertEqual(self.state.satiety, before)

    def test_preoffline_recovery_puts_down_unknown_custody_without_credit(self):
        item = self.owner.place("dry_food", 145, 100)
        self.owner.offer(item.instance_id, item.revision)
        before = self.state.capture_checkpoint()
        recover_portrait_custody(
            self.world, self.state, self.memory, saved=self.owner.export(),
            point=self.spatial.point, geometry=self.spatial.geometry,
            now=self.clock.uptime,
        )
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.RESTING)
        self.assertEqual(self.state.satiety, before.satiety)
        self.assertEqual(self.state.friendship, before.friendship)
        self.assertFalse(any(record.recognized for record in self.memory.snapshot()))
        stable = (self.world.snapshot(), self.memory.snapshot(),
                  self.state.capture_checkpoint())
        recover_portrait_custody(
            self.world, self.state, self.memory, saved=self.owner.export(),
            point=self.spatial.point, geometry=self.spatial.geometry,
            now=self.clock.uptime,
        )
        self.assertEqual((self.world.snapshot(), self.memory.snapshot(),
                          self.state.capture_checkpoint()), stable)

    def test_preoffline_recovery_avoids_obstacles_and_rolls_back_failed_commit(self):
        item = self.owner.place("dry_food", 145, 100)
        self.owner.offer(item.instance_id, item.revision)
        # Reconstruct a pre-existing save layout; new user placements now reserve
        # the cat's footprint, but recovery must still handle old overlaps.
        legacy = self.world.place_resting("wet_food", 84, ObjectFootprint(3, 3))
        room = self.world.snapshot().room
        assert room is not None
        self.world.locate_in_room(replace(
            room, object_depths=(*room.object_depths, (legacy.instance_id, 50)),
        ))
        before = (self.world.snapshot(), self.memory.snapshot(),
                  self.state.capture_checkpoint())
        with patch.object(self.world, "locate_in_room", side_effect=OSError("failed")):
            with self.assertRaises(OSError):
                recover_portrait_custody(
                    self.world, self.state, self.memory, saved=self.owner.export(),
                    point=self.spatial.point, geometry=self.spatial.geometry,
                    now=self.clock.uptime,
                )
        self.assertEqual((self.world.snapshot(), self.memory.snapshot(),
                          self.state.capture_checkpoint()), before)
        recover_portrait_custody(
            self.world, self.state, self.memory, saved=self.owner.export(),
            point=self.spatial.point, geometry=self.spatial.geometry,
            now=self.clock.uptime,
        )
        position = self.world.get(item.instance_id).position
        assert position is not None
        room = self.world.snapshot().room
        assert room is not None
        self.assertNotEqual((position.x, room.depth_for(item.instance_id)), (84, 50))

    def test_observed_take_waits_and_uses_canonical_withholding_consequences(self):
        item = self.owner.place("dry_food", 145, 100)
        for _ in range(40):
            self.advance(1)
            if self.owner.presentation()["phase"] == "approach":
                break
        self.assertEqual(self.owner.presentation()["phase"], "approach")
        item = self.world.get(item.instance_id)
        self.owner.drag_start(item.instance_id, item.revision, "withhold", 140, 90)
        self.assertEqual(self.owner.presentation()["phase"], "await_return")
        before = self.state.friendship
        self.advance(150)
        self.assertLess(self.state.friendship, before)
        self.assertTrue(any(row.definition_id == MoodletId.WITHHELD
                            for row in self.state.moodlets.active))
        self.owner.drag_drop("withhold", 140, 90)
        self.advance(180)
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.CONSUMED)

    def test_unseen_stock_move_requires_absence_search_and_fresh_identification(self):
        self.state.restore_checkpoint(replace(self.state.capture_checkpoint(),
                                               satiety=100))
        item = self.owner.place("dry_food", 145, 100)
        self.owner.offer(item.instance_id, item.revision)
        self.advance(100)
        known, = self.memory.snapshot()
        self.assertEqual(known.disposition, "deferred")
        self.state.restore_checkpoint(replace(self.state.capture_checkpoint(),
                                               satiety=20))
        item = self.world.get(item.instance_id)
        self.owner.move(item.instance_id, item.revision, 145, 110)
        # World relocation itself neither discloses the new place nor erases loss.
        self.assertEqual(self.memory.get(known.token), known)
        saw_missing = False
        saw_reunion = False
        for _ in range(200):
            self.advance(1)
            records = self.memory.snapshot()
            saw_missing |= any(row.place_status == "missing" for row in records)
            saw_reunion |= (saw_missing and any(
                row.token != known.token and row.recognized
                and row.place_status == "remembered" for row in records
            ))
        self.assertTrue(saw_missing)
        self.assertTrue(saw_reunion)
        self.assertEqual(self.world.get(item.instance_id).state, ObjectState.CONSUMED)

    def test_floor_geometry_and_midair_points_are_distinct(self) -> None:
        self.assertEqual(self.spatial.point, PortraitPoint(84, 50))
        with self.assertRaises(ValueError):
            self.owner.place("dry_food", 8, 3)


if __name__ == "__main__":
    unittest.main()
