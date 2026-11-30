"""Portrait floor clearance, support reachability and safe interruption."""

from __future__ import annotations

import unittest

from magical_handy_cats.world.portrait import (
    PortraitObstacle,
    PortraitPoint,
    PortraitRoom,
)
from magical_handy_cats.world.portrait_navigation import (
    floor_point_clear,
    floor_route,
    floor_segment_clear,
)


class PortraitNavigationTests(unittest.TestCase):
    def test_projection_retains_depth_separately_from_elevation(self) -> None:
        room = PortraitRoom.load()
        self.assertEqual(room.project(PortraitPoint(40, 70, 30)), (40, 228))
        self.assertEqual(room.project(PortraitPoint(40, 40)), (40, 228))

    def test_every_admitted_tree_contact_has_an_ascent_and_return(self) -> None:
        for variant in ("perch", "stairs"):
            room = PortraitRoom.load(variant)
            start = room.support("floor").point
            elevated_chill = False
            for support in room.supports:
                if support.station_id != "tree":
                    continue
                with self.subTest(variant=variant, support=support.id):
                    route = room.navigate(start, support.id)
                    if not support.admitted:
                        self.assertIsNone(route)
                        self.assertEqual(support.unavailable_reason,
                                         "native_jump_clearance")
                        continue
                    self.assertIsNotNone(route)
                    assert route is not None
                    self.assertEqual(route.points[-1], support.point)
                    back = room.return_to_floor(support.point)
                    self.assertIsNotNone(back)
                    assert back is not None
                    self.assertEqual(back.points[-1], start)
                    elevated_chill |= (support.point.elevation > 0
                                       and support.fits("chilling"))
            self.assertTrue(elevated_chill)

    def test_route_detours_around_an_inflated_dynamic_item(self) -> None:
        room = PortraitRoom.load()
        start, end = PortraitPoint(85, 90), PortraitPoint(150, 90)
        item = PortraitObstacle("dropped_item", 108, 86, 118, 94)
        dynamic = (item,)
        self.assertFalse(floor_segment_clear(room, start, end, dynamic))
        route = floor_route(room, start, end, dynamic)
        self.assertIsNotNone(route)
        assert route is not None
        self.assertGreater(len(route), 2)
        for first, second in zip(route, route[1:]):
            self.assertTrue(floor_segment_clear(room, first, second, dynamic))

    def test_blocked_tree_entry_prevents_both_ascent_and_descent(self) -> None:
        room = PortraitRoom.load()
        entry = room.support("tree_entry").point
        blocker = (PortraitObstacle(
            "item", entry.x - 2, entry.depth - 2,
            entry.x + 2, entry.depth + 2,
        ),)
        self.assertIsNone(room.navigate(
            room.support("floor").point, "tree_top", dynamic_obstacles=blocker,
        ))
        self.assertIsNone(room.return_to_floor(
            room.support("tree_top").point, dynamic_obstacles=blocker,
        ))

    def test_floor_limits_and_furniture_include_cat_clearance(self) -> None:
        room = PortraitRoom.load()
        self.assertFalse(floor_point_clear(room, PortraitPoint(7, 30)))
        self.assertFalse(floor_point_clear(room, PortraitPoint(95, 60)))
        self.assertFalse(floor_point_clear(room, PortraitPoint(60, 75)))
        self.assertTrue(floor_point_clear(room, room.support("floor").point))

    def test_rear_diagonal_corners_are_eroded_by_the_whole_footprint(self) -> None:
        room = PortraitRoom.load()
        self.assertFalse(floor_point_clear(room, PortraitPoint(8, 3)))
        self.assertFalse(floor_point_clear(room, PortraitPoint(172, 3)))
        self.assertFalse(floor_point_clear(room, PortraitPoint(20, 10)))
        self.assertTrue(floor_point_clear(room, PortraitPoint(31, 4)))
        self.assertTrue(floor_point_clear(room, PortraitPoint(9, 25)))

    def test_airborne_interruption_finishes_at_last_known_support(self) -> None:
        room = PortraitRoom.load()
        support = room.support("tree_lower")
        self.assertEqual(room.safe_interruption(
            PortraitPoint(45, 80, 50), support.id,
        ), support.point)
        self.assertIsNone(room.navigate(PortraitPoint(45, 80, 50), "floor"))

    def test_blocked_floor_interruption_falls_back_to_clear_support(self) -> None:
        room = PortraitRoom.load()
        block = (PortraitObstacle("item", 82, 48, 86, 52),)
        safe = room.safe_interruption(
            PortraitPoint(84, 50), "floor", dynamic_obstacles=block,
        )
        self.assertTrue(floor_point_clear(room, safe, block))

    def test_low_perches_do_not_admit_standing_or_seated_pose(self) -> None:
        room = PortraitRoom.load()
        for identity in ("tree_base", "tree_lower", "tree_middle"):
            support = room.support(identity)
            self.assertTrue(support.fits("lying"))
            self.assertFalse(support.fits("chilling"))
            self.assertGreaterEqual(support.clearance, 16.8)
        self.assertFalse(PortraitRoom.load("stairs").support("tree_step")
                         .fits("chilling"))

    def test_unknown_variant_and_invalid_coordinates_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            PortraitRoom.load("foreign_tree")
        with self.assertRaises(ValueError):
            PortraitPoint(float("nan"), 0)
        with self.assertRaises(ValueError):
            PortraitObstacle("bad", 5, 0, 2, 4)


if __name__ == "__main__":
    unittest.main()
