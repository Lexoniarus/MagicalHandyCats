"""Physical toy play reaches a real prop from clear floor, not tree entry."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from magical_handy_cats.world.portrait import PortraitRoom
from magical_handy_cats.world.portrait_navigation import floor_point_clear


class PhysicalPlayContactTests(unittest.TestCase):
    def test_every_play_stance_has_clear_feet_and_a_ground_route_home(self) -> None:
        for variant in ("perch", "stairs"):
            room = PortraitRoom.load(variant)
            for identity in ("tree_play", "toy"):
                with self.subTest(variant=variant, identity=identity):
                    support = room.support(identity)
                    self.assertEqual(support.point.elevation, 0)
                    self.assertTrue(floor_point_clear(room, support.point))
                    self.assertTrue(support.fits("attack"))
                    route = room.navigate(room.support("floor").point, identity)
                    self.assertIsNotNone(route)
                    assert route is not None
                    self.assertEqual(route.points[-1], support.point)
                    self.assertIsNotNone(room.return_to_floor(support.point))

    def test_tree_play_is_separate_from_the_distant_climbing_entry(self) -> None:
        for variant in ("perch", "stairs"):
            room = PortraitRoom.load(variant)
            play = room.support("tree_play").point
            entry = room.support("tree_entry").point
            self.assertNotEqual(play, entry)
            self.assertGreater(play.depth, 90)
            self.assertLess(play.x, entry.x)

    def test_mirrored_native_paw_socket_meets_the_recorded_real_prop(self) -> None:
        path = Path(__file__).resolve().parents[1] / (
            "magical_handy_cats/data/portrait_room.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        for variant in ("perch", "stairs"):
            rows = data["supports"] + data["variants"][variant]["supports"]
            for row in rows:
                if row["id"] not in ("tree_play", "toy"):
                    continue
                contact = row["playContact"]
                self.assertTrue(contact["mirror"])
                self.assertEqual(contact["frame"], 4)
                self.assertTrue(contact["sourceAlphaVerified"])
                x, depth, elevation = row["point"]
                paw_x, paw_y = contact["pawNative"]
                pivot_x, pivot_y = contact["pivotNative"]
                scale = contact["scale"]
                target_x, target_y = contact["targetScreen"]
                self.assertAlmostEqual(x - (paw_x - pivot_x) * scale, target_x)
                self.assertAlmostEqual(
                    188 + depth - elevation + (paw_y - pivot_y) * scale,
                    target_y,
                )
                self.assertIn(contact["targetKind"], (
                    "toy_body", "base_front_edge", "lowest_step_front",
                ))


if __name__ == "__main__":
    unittest.main()
