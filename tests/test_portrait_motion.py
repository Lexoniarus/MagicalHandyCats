"""Authoritative jump phases, swept clearance and interruption checkpoints."""

from __future__ import annotations

import unittest
from dataclasses import replace
from typing import Any

from magical_handy_cats.host.offline_portrait import OfflinePortraitAccess
from magical_handy_cats.host.portrait_session import PortraitSession, StationEpisode
from magical_handy_cats.infrastructure.world_catalog import build_domain_definitions
from magical_handy_cats.pet.food_catalog import DEFAULT_CATALOG
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.world.contracts import ObjectFootprint, WorldSurface
from magical_handy_cats.world.portrait import PortraitPoint, PortraitRoom
from magical_handy_cats.world.portrait_motion import (
    FLIGHT_SECONDS,
    FRAME_SECONDS,
    JUMP_BOUNDS,
    JUMP_SECONDS,
    MotionSample,
    PortraitMotion,
    jump_clearance_violations,
    motion_is_admitted,
    plan_motion,
    sample_position,
)
from magical_handy_cats.world.state import WorldState


def make_world() -> WorldState:
    return WorldState(WorldSurface(180, 320), build_domain_definitions(DEFAULT_CATALOG))


class PortraitMotionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.effects: list[tuple[str, dict[str, Any]]] = []
        self.world = make_world()
        self.actor = PortraitSession(self.world, self.execute)

    def execute(self, action: str, args: dict[str, Any]) -> bool:
        self.effects.append((action, args))
        return True

    def start_jump(self, target: str = "tree_top") -> None:
        self.actor._locate(self.actor.geometry.support("tree_hub").point)
        self.actor.support_id = "tree_hub"
        self.actor.start("tree", "probe", {}, support=target)

    def finish(self, actor: PortraitSession | None = None) -> None:
        actor = actor or self.actor
        for _ in range(1000):
            if actor.idle_ready:
                return
            actor.advance(.02)
        self.fail("The admitted movement did not reach a stable idle support")

    def test_landing_finishes_before_the_station_effect(self) -> None:
        self.start_jump()
        view = self.actor.motion_snapshot()
        assert view is not None
        self.assertEqual((view["phase"], view["frame"], view["hold_pose"]),
                         ("prepare", None, "idle"))
        self.actor.advance(.09)
        view = self.actor.motion_snapshot()
        assert view is not None
        self.assertEqual((view["phase"], view["frame"]), ("flight", 0))
        self.actor.advance(.54)
        view = self.actor.motion_snapshot()
        assert view is not None
        self.assertEqual((view["phase"], view["frame"]), ("landing", 6))
        self.assertEqual(self.actor.point,
                         self.actor.geometry.support("tree_top").point)
        self.assertEqual(self.effects, [])
        self.actor.advance(.35)
        self.assertEqual(self.effects, [])
        self.actor.advance(.01)
        self.assertEqual([name for name, _ in self.effects], ["probe"])

    def test_source_clip_bob_and_fixed_pivot_are_not_double_applied(self) -> None:
        self.start_jump()
        motion = self.actor.motion
        assert motion is not None
        view = motion.snapshot()
        self.assertEqual(view["pivot"], [32, 64])
        self.assertEqual(view["frame_offsets_y"], [0] * 12)
        self.assertEqual(len(JUMP_BOUNDS), 12)
        self.assertAlmostEqual((64 - min(row[1] for row in JUMP_BOUNDS)) * .7, 36.4)
        self.assertEqual(JUMP_BOUNDS[6][3], 64)
        # Root translation is a continuous directed arc, without an airborne
        # horizontal reversal or a vertical-only corridor segment.
        self.assertTrue(all(a.point.x > b.point.x
                            for a, b in zip(motion.samples, motion.samples[1:])))
        heights = [sample.point.elevation for sample in motion.samples]
        apex = max(range(len(heights)), key=heights.__getitem__)
        self.assertGreater(apex, 0)
        self.assertLess(apex, len(heights) - 1)
        self.assertTrue(all(
            a <= b for a, b in zip(heights[:apex], heights[1:apex + 1])
        ))
        self.assertTrue(all(a >= b for a, b in zip(heights[apex:], heights[apex + 1:])))
        self.assertEqual({motion.facing_at(i / 96) for i in range(97)}, {-1})

    def test_admitted_edges_clear_the_swept_silhouette_in_both_directions(self) -> None:
        for variant in ("perch", "stairs"):
            room = PortraitRoom.load(variant)
            for first, last in room.edges:
                for source, target in ((first, last), (last, first)):
                    with self.subTest(variant=variant, source=source, target=target):
                        motion = plan_motion(room, room.support(source).point,
                                             room.support(target).point, "proof")
                        self.assertEqual(jump_clearance_violations(room, motion), ())
                        self.assertTrue(motion_is_admitted(room, motion))

    def test_old_vertical_shortcut_fails_swept_platform_proof(self) -> None:
        room = PortraitRoom.load("stairs")
        motion = plan_motion(room, room.support("tree_lower").point,
                             room.support("tree_top").point, "unsafe")
        straight = replace(motion, samples=(MotionSample(0, motion.source),
                                           MotionSample(1, motion.target)))
        self.assertIn("tree_top", jump_clearance_violations(room, straight))
        self.assertFalse(motion_is_admitted(room, straight))

    def test_narrow_niches_have_an_explicit_safety_reason_without_unlocks(self) -> None:
        for identity in ("tree_base", "tree_lower", "tree_middle"):
            support = self.actor.geometry.support(identity)
            self.assertEqual(support.unavailable_reason, "native_jump_clearance")
            self.assertFalse(self.actor.accessible(identity))
            self.assertTrue(support.fits("lying"))
            with self.assertRaises(ValueError):
                self.actor.start("tree", "chill", {}, support=identity)

    def test_checkpoint_resume_is_identical_during_every_jump_phase(self) -> None:
        for elapsed in (.04, .15, .44, .65, 1.1):
            with self.subTest(elapsed=elapsed):
                world = make_world()
                actor = PortraitSession(world, self.execute)
                actor._locate(actor.geometry.support("tree_entry").point)
                actor.support_id = "tree_entry"
                actor.start("tree", "chill", {}, support="tree_top")
                actor.advance(min(1, elapsed))
                if elapsed > 1:
                    actor.advance(elapsed - 1)
                restored_world = make_world()
                restored_world.restore_snapshot(world.snapshot())
                restored = PortraitSession(restored_world, self.execute, actor.export())
                self.assertEqual(restored.motion_snapshot(), actor.motion_snapshot())
                for _ in range(150):
                    actor.advance(.02)
                    restored.advance(.02)
                    self.assertEqual(restored.point, actor.point)
                    self.assertEqual(restored.motion_snapshot(),
                                     actor.motion_snapshot())
                self.assertEqual(restored.export(), actor.export())

    def test_world_motion_mismatch_is_rejected_without_teleport(self) -> None:
        self.start_jump()
        self.actor.advance(.2)
        saved = self.actor.export()
        saved["elevation"] += 1
        before = self.world.snapshot()
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)
        self.assertEqual(self.world.snapshot(), before)

    def test_unsupported_motion_version_is_not_silently_restarted(self) -> None:
        self.start_jump()
        saved = self.actor.export()
        saved["motion"]["version"] = 99
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)

    def test_cancellation_never_teleports_or_executes_the_pending_effect(self) -> None:
        for elapsed in (.04, .2, .7):
            with self.subTest(elapsed=elapsed):
                self.setUp()
                self.start_jump()
                self.actor.advance(elapsed)
                point = self.actor.point
                self.actor.cancel()
                self.assertEqual(self.actor.point, point)
                self.assertFalse(self.actor.idle_ready)
                self.finish()
                self.assertEqual(self.actor.point.elevation, 0)
                self.assertNotIn("probe", [name for name, _ in self.effects])

    def test_transit_cancellation_reaches_a_holdable_support(self) -> None:
        self.actor.change_variant("stairs")
        self.start_jump()
        self.actor.advance(.4)
        self.actor.cancel()
        self.finish()
        self.assertIsNotNone(self.actor.resting_support)
        self.assertNotEqual(self.actor.resting_support, "tree_step")

    def test_floor_obstacle_change_stops_before_contact_without_effect(self) -> None:
        self.actor.start("water_bowl", "probe", {})
        self.actor.advance(.1)
        water = self.actor.geometry.support("water").point
        item = self.world.place_resting("dry_food", water.x, ObjectFootprint(3, 3))
        room = self.world.snapshot().room
        assert room is not None
        self.world.locate_in_room(replace(
            room, object_depths=((item.instance_id, water.depth),),
        ))
        for _ in range(200):
            self.actor.advance(.02)
            if self.actor.snapshot()["blocked_reason"]:
                break
        self.assertEqual(self.actor.snapshot()["blocked_reason"], "route_blocked")
        self.assertNotIn("probe", [name for name, _ in self.effects])
        self.actor.cancel()
        self.assertTrue(self.actor.idle_ready)

    def test_frontend_samples_reconstruct_the_exact_canonical_flight(self) -> None:
        self.start_jump()
        self.actor.advance(.234)
        motion = self.actor.motion
        assert motion is not None
        view = motion.snapshot()
        samples = tuple(MotionSample(row["progress"], PortraitPoint(
            row["x"], row["depth"], row["elevation"],
        )) for row in view["samples"])
        self.assertGreaterEqual(len(samples), 13)
        self.assertEqual(sample_position(samples, view["progress"]), self.actor.point)
        self.assertEqual(view["frame_seconds"], FRAME_SECONDS)

    def test_both_sleep_actions_remain_on_the_bed_after_contact(self) -> None:
        for action in ("sleep", "auto_sleep"):
            with self.subTest(action=action):
                self.setUp()
                self.actor.start("rest_bed", action, {})
                self.finish()
                self.assertEqual(self.actor.support_id, "bed")
                self.assertEqual(self.actor.point,
                                 self.actor.geometry.support("bed").point)
                self.assertEqual([name for name, _ in self.effects], [action])
                self.actor.advance(1)
                self.assertEqual(self.actor.resting_support, "bed")

    def test_motion_progress_is_independent_of_tick_partition(self) -> None:
        self.start_jump()
        world = make_world()
        world.restore_snapshot(self.world.snapshot())
        other = PortraitSession(world, self.execute, self.actor.export())
        self.actor.advance(.8)
        for _ in range(8):
            other.advance(.1)
        self.assertAlmostEqual(other.point.x, self.actor.point.x)
        self.assertAlmostEqual(other.point.elevation, self.actor.point.elevation)
        left, right = other.motion_snapshot(), self.actor.motion_snapshot()
        assert left is not None and right is not None
        self.assertEqual(left["frame"], right["frame"])

    def test_offline_route_accounts_for_remaining_flight_and_landing_time(self) -> None:
        self.start_jump()
        self.actor.advance(.3)
        motion = self.actor.motion
        assert motion is not None
        access = OfflinePortraitAccess(self.actor.export())
        path = self.actor.geometry.navigate(motion.target, "water")
        assert path is not None
        expected = JUMP_SECONDS - .3 + sum(
            plan_motion(self.actor.geometry, first, last, "expected").total_duration
            for first, last in zip(path.points, path.points[1:])
        )
        pet = PetState(updated_at=1_800_000_000)
        self.assertTrue(access.accessible(pet, self.world, "water_bowl"))
        self.assertAlmostEqual(access.travel(pet, self.world, "water_bowl"), expected)
        access.arrive(pet, self.world, "water_bowl")
        self.assertIsNone(access.saved["motion"])
        self.assertEqual(access.saved["elevation"], 0)

    def test_restore_rejects_unordered_motion_samples(self) -> None:
        self.start_jump()
        motion = self.actor.motion
        assert motion is not None
        saved = motion.export()
        saved["samples"][2]["progress"] = 0
        with self.assertRaises(ValueError):
            PortraitMotion.restore(saved)
        self.assertEqual(FLIGHT_SECONDS, .54)

    def test_committed_legacy_leg_finishes_then_replans_stacked_tail(self) -> None:
        actor = self.actor
        actor.change_variant("stairs")
        entry = actor.geometry.support("tree_entry").point
        actor._locate(entry)
        actor.support_id = "tree_entry"
        actor.episode = StationEpisode(
            "legacy", "tree", "tree_top", "probe", {}, "tree_entry"
        )
        actor.route = tuple(actor.geometry.support(identity).point
                            for identity in ("tree_step", "tree_lower", "tree_top"))
        actor.motion = plan_motion(actor.geometry, entry, actor.route[0],
                                    "legacy-leg", recipe_version=1)
        actor.advance(.3)
        saved = actor.export()
        restored = PortraitSession(self.world, self.execute, saved)
        self.finish(restored)
        self.assertEqual([action for action, _args in self.effects], ["probe"])
        self.assertEqual(restored.point.elevation, 0)
        self.assertIsNone(restored.episode)

    def legacy_actor(self, point: PortraitPoint, support: str,
                     target: str | None = None) -> PortraitSession:
        self.actor._locate(point)
        self.actor.support_id = support
        saved = self.actor.export()
        saved.pop("motion_version")
        saved["motion"] = None
        saved["route"] = [] if target is None else [
            {"x": self.actor.geometry.support(target).point.x,
             "depth": self.actor.geometry.support(target).point.depth,
             "elevation": self.actor.geometry.support(target).point.elevation},
        ]
        return PortraitSession(self.world, self.execute, saved)

    def test_legacy_niche_escapes_once_using_the_entire_low_hold(self) -> None:
        for identity in ("tree_base", "tree_lower", "tree_middle"):
            with self.subTest(identity=identity):
                self.setUp()
                point = self.actor.geometry.support(identity).point
                actor = self.legacy_actor(point, identity)
                self.assertEqual(actor.point, point)
                self.assertFalse(actor.recovery_required)
                motion = actor.motion_snapshot()
                assert motion is not None
                self.assertEqual((motion["kind"], motion["hold_pose"],
                                  motion["hold_frame"], motion["pose_locked"]),
                                 ("walk", "dead_2", 4, True))
                actor.advance(.2)
                actor.cancel()
                restored_world = make_world()
                restored_world.restore_snapshot(self.world.snapshot())
                restored = PortraitSession(restored_world, self.execute, actor.export())
                self.assertEqual(restored.point, actor.point)
                self.assertEqual(restored.motion_snapshot(), actor.motion_snapshot())
                self.finish(restored)
                self.assertEqual(restored.point.elevation, 0)
                self.assertEqual(restored.snapshot()["migration"]["phase"], "complete")
                self.assertFalse(restored.accessible(identity))
                self.assertNotIn("probe", [name for name, _ in self.effects])

    def test_provable_legacy_descent_settles_then_escapes_without_replaying_care(
        self,
    ) -> None:
        actor = self.legacy_actor(PortraitPoint(31.75, 83, 45),
                                  "tree_middle", "tree_lower")
        self.assertFalse(actor.recovery_required)
        self.assertEqual(actor.snapshot()["migration"]["phase"], "legacy_settle")
        self.finish(actor)
        self.assertEqual(actor.point.elevation, 0)
        self.assertNotIn("probe", [name for name, _ in self.effects])

    def test_unproved_legacy_airborne_save_requires_explicit_recovery(self) -> None:
        point = PortraitPoint(80, 75, 15)
        actor = self.legacy_actor(point, "floor", "floor")
        self.assertTrue(actor.recovery_required)
        self.assertEqual(actor.point, point)
        actor.cancel()
        actor.advance(1)
        self.assertEqual(actor.point, point)
        self.assertFalse(actor.accessible("water_bowl"))
        before = self.world.snapshot().objects
        actor.recover_legacy()
        self.assertEqual(actor.point.elevation, 0)
        self.assertTrue(actor.idle_ready)
        self.assertEqual(self.world.snapshot().objects, before)
        self.assertEqual(actor.snapshot()["migration"]["phase"], "recovered")
        with self.assertRaises(ValueError):
            actor.recover_legacy()

    def test_legacy_ascent_through_a_platform_requires_explicit_recovery(self) -> None:
        point = PortraitPoint(31.75, 83, 30)
        actor = self.legacy_actor(point, "tree_base", "tree_lower")
        self.assertTrue(actor.recovery_required)
        self.assertEqual(actor.point, point)

    def test_legacy_departure_checkpoint_preserves_the_offline_safe_path(self) -> None:
        actor = self.legacy_actor(self.actor.geometry.support("tree_lower").point,
                                  "tree_lower")
        actor.advance(1)
        actor.advance(.6)
        motion = actor.motion_snapshot()
        assert motion is not None
        self.assertEqual(motion["recovery_mode"], "departure")
        saved = actor.export()
        world = make_world()
        world.restore_snapshot(self.world.snapshot())
        restored = PortraitSession(world, self.execute, saved)
        self.assertEqual(restored.motion_snapshot(), motion)
        self.finish(restored)
        self.assertTrue(restored.idle_ready)
        # Absence reconciliation may consume only after this same remaining
        # recovery path and landing time; it grants no activity rewards.
        access = OfflinePortraitAccess(saved)
        pet = PetState(updated_at=1_800_000_000)
        self.assertTrue(access.accessible(pet, self.world, "water_bowl"))
        self.assertGreater(access.travel(pet, self.world, "water_bowl"), .5)
        access.arrive(pet, self.world, "water_bowl")
        self.assertEqual(access.saved["migration"]["phase"], "complete")

    def test_new_checkpoint_rejects_airborne_rest_and_orphaned_motion(self) -> None:
        saved = self.actor.export()
        saved["motion_version"] = 99
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)
        self.actor._locate(PortraitPoint(80, 75, 15))
        saved = self.actor.export()
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)
        self.setUp()
        self.start_jump()
        saved = self.actor.export()
        saved["episode"] = None
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)
        saved = self.actor.export()
        saved["episode"]["support"] = "bed"
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)

    def test_recovery_motion_requires_its_matching_migration_owner(self) -> None:
        actor = self.legacy_actor(self.actor.geometry.support("tree_lower").point,
                                  "tree_lower")
        saved = actor.export()
        saved["migration"] = None
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)
        saved = actor.export()
        saved["motion"]["hold_frame"] = 0
        with self.assertRaises(ValueError):
            PortraitSession(self.world, self.execute, saved)


if __name__ == "__main__":
    unittest.main()
