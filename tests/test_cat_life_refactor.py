"""Actor, presentation and same-instance play regressions through real owners."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from magical_handy_cats.application.cat_behavior import CatBehavior
from magical_handy_cats.browser.endpoint import BrowserEndpoint
from magical_handy_cats.host.cat_activity import BodyEpisode
from magical_handy_cats.host.portrait_session import PortraitSession
from magical_handy_cats.host.session import CatSession
from magical_handy_cats.infrastructure.sqlite.schema import SCHEMA_VERSION
from magical_handy_cats.infrastructure.world_catalog import build_domain_definitions
from magical_handy_cats.pet.food_catalog import DEFAULT_CATALOG
from magical_handy_cats.world.contracts import (
    ObjectFootprint,
    ObjectState,
    WorldSurface,
)
from magical_handy_cats.world.portrait import PortraitPoint
from magical_handy_cats.world.room import RoomPoint
from magical_handy_cats.world.state import WorldState
from tests.fakes import FakeClock
from tests.support.social import ManualSocialWorker


class CatLifeRefactorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cat.db"
        self.clock = FakeClock()
        self.session = self.open()
        self.session.update_settings(auto_walk=False, spontaneous_talk=False)

    def open(self) -> CatSession:
        return CatSession.open(
            self.path,
            clock=self.clock,
            rng=random.Random(23),
            worker=ManualSocialWorker(),
        )

    def step(self, seconds: float) -> None:
        for _ in range(round(seconds * 4)):
            self.clock.advance(0.25)
            self.session.tick()

    def clear_floor(self) -> None:
        self.session._spatial._locate(PortraitPoint(130, 30))
        self.session._activity.next_rest = self.session._activity.next_box = 100000

    def test_actor_identity_and_singletons_survive_a_cold_save(self) -> None:
        actor_id = self.session.cat.actor_id
        self.session.save()
        other = self.open()
        self.assertEqual(other.public_projection()["actor_id"], actor_id)
        self.assertEqual(SCHEMA_VERSION, 10)
        for definition in ("toy_mouse", "cat_box"):
            originals = [
                i
                for i in other.world_snapshot().objects
                if i.definition_id == definition
            ]
            self.assertEqual(len(originals), 1)
            with self.assertRaises(ValueError):
                other.place_item(definition, x=140)
            with self.assertRaises(ValueError):
                other.execute_browser(
                    "place", {"definition_id": definition, "x": 140, "depth": 95}
                )
        self.assertEqual(self.open().cat.actor_id, actor_id)

    def test_unknown_actor_is_rejected_before_any_effect(self) -> None:
        endpoint = BrowserEndpoint(self.session)
        before = self.session.snapshot()
        reply = json.loads(
            endpoint.dispatch_json(
                json.dumps({
                    "protocol": "cat-room/v1",
                    "installationId": "test",
                    "requestId": "1",
                    "actor_id": "cat_" + "0" * 32,
                    "name": "care",
                    "args": {"action": "pet"},
                })
            )
        )
        self.assertFalse(reply["ok"])
        self.assertEqual(self.session.snapshot(), before)

    def test_dom_pause_and_passive_input_do_not_pin_autonomy(self) -> None:
        behavior = CatBehavior(0, 10)
        for now in range(60):
            behavior.input(now)
        self.assertEqual(behavior.next_roam, 10)
        behavior.presentation_paused = True
        self.assertFalse(CatBehavior.restore(behavior.export(), 60).presentation_paused)

    def test_affection_cue_is_authored_finite_and_actor_bound(self) -> None:
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), affection=25)
        )
        self.session.perform_care("pet")
        cue = self.session.public_projection()["presentation"]["cue"]
        self.assertEqual(cue["kind"], "emote")
        self.assertEqual(cue["emote"], "heart")
        self.assertEqual(cue["actor_id"], self.session.cat.actor_id)
        self.step(1.25)
        next_cue = self.session.public_projection()["presentation"]["cue"]
        self.assertEqual(next_cue["kind"], "text")
        self.session._playback.silence()
        self.assertIsNone(self.session.public_projection()["presentation"]["cue"])

    def test_unshown_speech_and_body_action_expire_without_read_credit(self) -> None:
        self.session.perform_care("talk")
        self.session._playback.start_action("dance", 0.56)
        self.session._playback.advance(1)
        self.assertEqual(self.session._playback.animation, "idle")
        self.session._playback.advance(35)
        self.assertIsNone(self.session._playback.cue("actor", "generation"))

    def test_motion_needs_matching_ready_and_visible_settle_before_effect(self) -> None:
        world = WorldState(
            WorldSurface(180, 320), build_domain_definitions(DEFAULT_CATALOG)
        )
        effects: list[str] = []
        actor = PortraitSession(world, lambda action, _args: effects.append(action))
        actor._locate(actor.geometry.support("tree_hub").point)
        actor.support_id = "tree_hub"
        actor.configure_presentation("generation")
        actor.start("tree", "probe", {}, support="tree_top")
        plan = actor.motion_snapshot()
        assert plan is not None
        point = actor.point
        actor.advance(0.5)
        self.assertEqual(actor.point, point)
        self.assertFalse(
            actor.receive_motion("motion_ready", plan["id"], plan["episode_id"], "old")
        )
        self.assertTrue(
            actor.receive_motion(
                "motion_ready", plan["id"], plan["episode_id"], "generation"
            )
        )
        actor.advance(1)
        self.assertEqual(actor.motion_snapshot()["lifecycle"], "awaiting_settle")  # type: ignore[index]
        self.assertEqual(effects, [])
        self.assertEqual(plan["timeline"]["phases"][-1]["frame_end"], 9)
        self.assertTrue(
            actor.receive_motion(
                "motion_presented", plan["id"], plan["episode_id"], "generation"
            )
        )
        actor.advance(0.01)
        self.assertEqual(effects, ["probe"])

    def test_mouse_drag_does_not_teleport_cat_or_identify_or_consume_toy(self) -> None:
        self.clear_floor()
        mouse = self.session._world.get(self.session._toy.instance_id)
        point = self.session._spatial.point
        before_food = self.session._state.food.recent_food_ids
        self.session._portrait_items.drag_start(
            mouse.instance_id, mouse.revision, "drag", 120, 35
        )
        self.assertEqual(self.session._spatial.point, point)
        self.assertIsNone(self.session._memory.learned_instance(mouse.instance_id))
        self.step(3)
        self.assertEqual(self.session._state.food.recent_food_ids, before_food)
        self.assertEqual(
            self.session._world.get(mouse.instance_id).state, ObjectState.USER_HELD
        )
        self.assertIsNotNone(self.session._toy.physical_presentation())

    def test_pause_fences_a_late_toy_unit_without_an_extra_tick(self) -> None:
        self.clear_floor()
        mouse = self.session._world.get(self.session._toy.instance_id)
        self.session._portrait_items.drag_start(
            mouse.instance_id, mouse.revision, "drag", 120, 35
        )
        self.step(8)
        presentation = self.session._toy.physical_presentation()
        assert presentation is not None
        before = self.session._state.fun
        self.session.execute_browser(
            "frontend_activity", {"kind": "presentation_pause"}
        )
        with self.assertRaises(ValueError):
            self.session.execute_browser(
                "play_unit_complete",
                {
                    "episode_id": presentation["episode_id"],
                    "unit": 1,
                },
            )
        self.assertEqual(self.session._state.fun, before)

    def test_saved_mouse_normalizes_without_replaying_pointer(self) -> None:
        self.clear_floor()
        mouse = self.session._world.get(self.session._toy.instance_id)
        self.session._portrait_items.drag_start(
            mouse.instance_id, mouse.revision, "drag", 120, 35
        )
        self.session.save()
        restored = self.open()
        item = restored._world.get(mouse.instance_id)
        self.assertEqual(item.state, ObjectState.RESTING)
        self.assertTrue(restored._toy.pending_return)
        self.assertIsNone(restored._portrait_items.presentation()["gesture_id"])
        with self.assertRaises(ValueError):
            restored._portrait_items.drag_move("drag", 130, 35)

    def test_box_hops_and_interrupted_exit_finish_safely(self) -> None:
        self.clear_floor()
        owner = self.session._activity
        self.assertTrue(owner.enter_box())
        recipes: set[str] = set()
        for _ in range(100):
            motion = self.session._spatial.motion
            if motion is not None:
                recipes.add(motion.recipe)
            self.step(0.25)
            if owner.box_phase == "occupied":
                break
        self.assertEqual(owner.box_phase, "occupied")
        self.assertIn("box_enter", recipes)
        for _ in range(12):
            owner.advance(0.25, available=False)
            self.session._spatial.advance(0.25)
        self.assertEqual(owner.box_phase, "idle")
        self.assertFalse(owner.active)
        self.assertEqual(self.session._spatial.point, PortraitPoint(78, 48))

    def test_body_profile_elapsed_is_independent_of_tick_partition(self) -> None:
        self.clear_floor()
        owner = self.session._activity
        owner.episode = BodyEpisode("same", "test", ("excited", "dance", "crying"))
        owner.advance(0.9, available=True)
        coarse = owner.episode
        owner.episode = BodyEpisode("same", "test", ("excited", "dance", "crying"))
        for _ in range(9):
            owner.advance(0.1, available=True)
        fine = owner.episode
        assert coarse is not None and fine is not None
        self.assertEqual(coarse.beat, fine.beat)
        self.assertAlmostEqual(coarse.elapsed, fine.elapsed)

    def test_cold_box_flight_keeps_safe_exit_owner(self) -> None:
        self.clear_floor()
        self.assertTrue(self.session._activity.enter_box())
        for _ in range(80):
            self.step(0.25)
            motion = self.session._spatial.motion
            if (
                motion is not None
                and motion.recipe == "box_enter"
                and motion.elapsed > 0.1
            ):
                break
        self.session.save()
        restored = self.open()
        restored.configure_presentation()
        self.assertEqual(restored._activity.box_phase, "cancel_entry")
        for _ in range(24):
            motion = restored._spatial.motion_snapshot()
            if motion is not None and motion["lifecycle"] == "planned":
                self.assertTrue(
                    restored._spatial.receive_motion(
                        "motion_ready",
                        motion["id"],
                        motion["episode_id"],
                        motion["generation"],
                    )
                )
            self.clock.advance(0.25)
            restored.tick()
            motion = restored._spatial.motion_snapshot()
            if motion is not None and motion["lifecycle"] == "awaiting_settle":
                self.assertTrue(
                    restored._spatial.receive_motion(
                        "motion_presented",
                        motion["id"],
                        motion["episode_id"],
                        motion["generation"],
                    )
                )
        self.assertEqual(restored._activity.box_phase, "idle")
        self.assertEqual(restored._spatial.point, PortraitPoint(78, 48))

    def test_mouse_handover_keeps_budget_and_requires_real_inspection(self) -> None:
        self.clear_floor()
        items = self.session._portrait_items
        mouse = self.session._world.get(self.session._toy.instance_id)
        items.drag_start(mouse.instance_id, mouse.revision, "drag", 120, 35)
        self.step(3)
        play = self.session._stations.snapshot().play
        assert play is not None
        self.assertTrue(items.drag_drop("drag", 120, 35, offer=True))
        self.assertIsNone(self.session._memory.learned_instance(mouse.instance_id))
        for _ in range(60):
            self.step(0.25)
            view = items.presentation()
            feedback, inspection = view["feedback"], view["inspection"]
            if feedback is not None:
                items.acknowledge_feedback(feedback["id"])
            if inspection is not None:
                items.complete_inspection(inspection["id"])
            if self.session._toy.phase == "autoplay":
                break
        resumed = self.session._stations.snapshot().play
        assert resumed is not None
        self.assertEqual(resumed.episode_id, play.episode_id)
        self.assertFalse(resumed.joint)
        known = self.session._memory.learned_instance(mouse.instance_id)
        assert known is not None
        self.assertEqual(known.kind, "toy")
        self.assertEqual(self.session._state.food.recent_food_ids, ())

    def test_safety_placement_keeps_return_but_explicit_placement_revokes_it(
        self,
    ) -> None:
        self.clear_floor()
        toy = self.session._toy
        mouse = self.session._world.get(toy.instance_id)
        self.session._world.collect_resting(
            mouse.instance_id, expected_revision=mouse.revision
        )
        toy.phase, toy._pending_return = "return", True
        mouse = self.session._world.get(toy.instance_id)
        self.session._portrait_items.put_down(
            mouse.instance_id, mouse.revision, 140, 95, origin="safety"
        )
        self.assertTrue(toy.pending_return)
        placed = self.session._world.get(mouse.instance_id)
        self.session._portrait_items.move(placed.instance_id, placed.revision, 141, 95)
        self.assertFalse(toy.pending_return)

    def test_solo_play_returns_the_same_mouse_after_exactly_two_units(self) -> None:
        self.clear_floor()
        self.session._state.restore_checkpoint(
            replace(self.session._state.capture_checkpoint(), fun=30)
        )
        toy, items = self.session._toy, self.session._portrait_items
        mouse = self.session._world.get(toy.instance_id)
        items.move(mouse.instance_id, mouse.revision, 140, 95)
        episode = toy.start_resting()
        completed: list[int] = []
        for _ in range(220):
            self.step(0.25)
            view = items.presentation()
            if view["feedback"] is not None:
                items.acknowledge_feedback(view["feedback"]["id"])
            if view["inspection"] is not None:
                items.complete_inspection(view["inspection"]["id"])
            play = toy.physical_presentation()
            if play is not None and play["elapsed"] >= play["duration"]:
                self.assertEqual(play["episode_id"], episode)
                toy.complete_unit(episode, play["unit"])
                completed.append(play["unit"])
            if completed == [1, 2] and not toy.pending_return:
                break
        self.assertEqual(completed, [1, 2])
        self.assertFalse(toy.pending_return)
        returned = self.session._world.get(mouse.instance_id)
        self.assertEqual(returned.state, ObjectState.RESTING)
        assert returned.position is not None
        room = self.session.world_snapshot().room
        assert room is not None
        self.assertAlmostEqual(returned.position.x, 23.4)
        self.assertAlmostEqual(room.depth_for(mouse.instance_id), 125.2)
        with self.assertRaises(ValueError):
            toy.complete_unit(episode, 2)

    def test_box_placement_uses_its_full_footprint(self) -> None:
        self.clear_floor()
        box = self.session._world.get(self.session._activity.box_id)
        before = self.session.world_snapshot()
        with self.assertRaises(ValueError):
            self.session._portrait_items.move(box.instance_id, box.revision, 84, 50)
        self.assertEqual(self.session.world_snapshot(), before)
        moved = self.session._portrait_items.move(
            box.instance_id, box.revision, 140, 95
        )
        assert moved.position is not None
        self.assertEqual(moved.position.x, 140)

    def test_due_box_visit_from_default_position_finishes_without_wide_floor_pose(
        self,
    ) -> None:
        owner = self.session._activity
        self.assertEqual(self.session._spatial.point, PortraitPoint(84, 50))
        self.assertFalse(owner._floor_pose_fits())
        owner.next_box = self.session._state.lived_seconds + 2
        owner.next_rest = self.session._state.lived_seconds + 10000
        self.session.save()
        # Match the CI fixture's wait before startup without changing its actor
        # position or bypassing the foreground motion receipts.
        self.clock.advance(183)
        self.session = self.open()
        endpoint = BrowserEndpoint(self.session)
        serial = 0

        def send(name: str, args: dict[str, Any]) -> dict[str, Any]:
            nonlocal serial
            serial += 1
            reply = json.loads(
                endpoint.dispatch_json(
                    json.dumps({
                        "protocol": "cat-room/v1",
                        "installationId": "box-regression",
                        "requestId": str(serial),
                        "name": name,
                        "args": args,
                    })
                )
            )
            self.assertTrue(reply["ok"], reply)
            return reply

        profiles: set[str] = set()
        recipes: set[str] = set()
        box_ids: set[str] = set()
        for _ in range(160):
            motion = self.session._spatial.motion_snapshot()
            if motion is not None:
                if motion["lifecycle"] in ("planned", "awaiting_settle"):
                    name = (
                        "motion_ready"
                        if motion["lifecycle"] == "planned"
                        else "motion_presented"
                    )
                    self.assertTrue(
                        send(
                            name,
                            {
                                "motion_id": motion["id"],
                                "episode_id": motion["episode_id"],
                                "generation": motion["generation"],
                            },
                        )["result"]
                    )
            self.clock.advance(0.25)
            view = send("tick", {})["snapshot"]
            profile = view["presentation"]["profile"]
            if profile is not None:
                profiles.add(profile)
            motion = view["presentation"]["motion"]
            if motion is not None:
                recipes.add(motion["recipe"])
            boxes = [
                item for item in view["objects"] if item["definition_id"] == "cat_box"
            ]
            self.assertEqual(len(boxes), 1)
            box_ids.add(boxes[0]["instance_id"])
            if (
                "box_exit" in recipes
                and not self.session._activity.active
                and self.session._spatial.idle_ready
            ):
                break
        self.assertTrue({"box_enter", "box_exit"} <= recipes)
        self.assertTrue(
            {"box_reveal", "box_1", "box_2", "box_3", "box_hide"} <= profiles
        )
        self.assertEqual(len(box_ids), 1)
        self.assertEqual(self.session._spatial.point, PortraitPoint(78, 48))
        self.assertFalse(self.session._activity.active)

    def test_box_visit_keeps_target_clearance_and_floor_rest_envelope(self) -> None:
        owner = self.session._activity
        owner.next_box = 10000
        owner.next_rest = 0
        owner.advance(0.25, available=True)
        self.assertIsNone(owner.episode)
        self.assertTrue(self.session._spatial.idle_ready)
        self.assertFalse(owner._floor_pose_fits())
        item = self.session._world.place_resting("dry_food", 78, ObjectFootprint(3, 3))
        self.session._world.move_in_room(
            item.instance_id, RoomPoint(78, 48), 0, expected_revision=item.revision
        )
        owner.next_box = 0
        before = self.session.world_snapshot()
        owner.advance(0.25, available=True)
        self.assertEqual(owner.box_phase, "idle")
        self.assertTrue(self.session._spatial.idle_ready)
        self.assertEqual(self.session.world_snapshot(), before)
