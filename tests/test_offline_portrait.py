"""The absence adapter respects the same actual room and admitted supports."""

import math
import unittest
from dataclasses import replace

from magical_handy_cats.host.offline_portrait import OfflinePortraitAccess
from magical_handy_cats.host.portrait_session import PortraitSession
from magical_handy_cats.infrastructure.world_catalog import build_domain_definitions
from magical_handy_cats.pet.food_catalog import DEFAULT_CATALOG
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.world.contracts import ObjectFootprint, WorldSurface
from magical_handy_cats.world.portrait import PortraitRoom
from magical_handy_cats.world.room import RoomPoint, RoomSpatialState
from magical_handy_cats.world.state import WorldState


class OfflinePortraitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.geometry = PortraitRoom.load()
        self.world = WorldState(
            WorldSurface(180, 320), build_domain_definitions(DEFAULT_CATALOG)
        )
        point = self.geometry.support("floor").point
        self.world.locate_in_room(
            RoomSpatialState(
                RoomPoint(point.x, point.depth), layout_id="cat-portrait-perch"
            )
        )
        self.access = OfflinePortraitAccess({"variant": "perch", "elevation": 0})
        self.pet = PetState(updated_at=1_800_000_000)

    def test_dynamic_item_blocker_prevents_offline_intake_at_the_same_station(
        self,
    ) -> None:
        self.assertTrue(self.access.accessible(self.pet, self.world, "water_bowl"))
        point = self.geometry.support("water").point
        item = self.world.place_resting("dry_food", point.x, ObjectFootprint(3, 3))
        spatial = self.world.snapshot().room
        assert spatial is not None
        self.world.locate_in_room(
            replace(spatial, object_depths=((item.instance_id, point.depth),))
        )
        self.assertFalse(self.access.accessible(self.pet, self.world, "water_bowl"))

    def test_offline_travel_uses_the_actual_admitted_route_and_canonical_arrival(
        self,
    ) -> None:
        spatial = PortraitSession(self.world, lambda _action, _args: None)
        path = self.geometry.navigate(
            spatial.point, "food", dynamic_obstacles=spatial.obstacles()
        )
        assert path is not None
        distance = sum(
            math.dist((a.x, a.depth, a.elevation), (b.x, b.depth, b.elevation))
            for a, b in zip(path.points, path.points[1:])
        )
        self.assertAlmostEqual(
            self.access.travel(self.pet, self.world, "food_bowl"), distance / 32
        )
        self.access.arrive(self.pet, self.world, "food_bowl")
        point = self.geometry.support("food").point
        room = self.world.snapshot().room
        assert room is not None
        self.assertEqual(room.pet, RoomPoint(point.x, point.depth))

    def test_arbitrary_saved_airborne_shortcut_is_not_a_reachable_route(self) -> None:
        spatial = self.world.snapshot().room
        assert spatial is not None
        self.world.locate_in_room(replace(spatial, pet=RoomPoint(80, 75)))
        access = OfflinePortraitAccess({
            "variant": "perch",
            "elevation": 15,
            "route": [{"x": 84, "depth": 50, "elevation": 0}],
        })
        self.assertFalse(access.accessible(self.pet, self.world, "food_bowl"))

    def test_variant_cancel_never_keeps_a_pending_swap(self) -> None:
        actor = PortraitSession(self.world, lambda _action, _args: None)
        point = actor.geometry.support("tree_top").point
        actor._locate(point)
        actor.support_id = "tree_top"
        actor.change_variant("stairs")
        actor.advance(0.1)
        actor.cancel()
        self.assertIsNone(actor.pending_variant)
        for _ in range(200):
            actor.advance(0.1)
        self.assertEqual(actor.variant, "perch")
        self.assertTrue(
            actor.point.elevation == 0
            or any(s.point == actor.point for s in actor.geometry.supports)
        )
