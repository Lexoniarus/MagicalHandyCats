"""Available Pochi capabilities and independent, validated character content."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from magical_handy_cats.character.animation import CatIntent, PochiCatalog
from magical_handy_cats.character.profile import CatProfile


class CatProfileTests(unittest.TestCase):
    def test_missing_eating_clip_is_not_replaced_by_an_unrelated_pose(self) -> None:
        catalog = PochiCatalog.load()
        self.assertIsNone(catalog.resolve(CatIntent.FEED))
        self.assertIsNotNone(catalog.resolve(CatIntent.PETTING))
        self.assertIsNotNone(catalog.resolve(CatIntent.SLEEP))

    def test_each_session_has_its_own_dialogue_rotation(self) -> None:
        profile = CatProfile.load()
        first = profile.create_mind(started_at=0, rng=random.Random(1))
        second = profile.create_mind(started_at=0, rng=random.Random(1))
        first.book.recent.append(first.book.lines[0].id)
        self.assertEqual(len(second.book.recent), 0)
        self.assertTrue(all(line.id.startswith("cat-") for line in first.book.lines))
        self.assertTrue(all(line.animation == "idle" for line in first.book.lines))

    def test_bad_sources_or_frame_geometry_prevent_composition(self) -> None:
        source = Path(__file__).resolve().parents[1] / (
            "magical_handy_cats/data/pochi.json"
        )
        original = json.loads(source.read_text("utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "capabilities.json"
            for invalid in ("../outside.png", "/absolute.png", "C:/private.png"):
                raw = json.loads(json.dumps(original))
                raw["clips"]["idle"]["source"] = invalid
                path.write_text(json.dumps(raw), encoding="utf-8")
                with self.subTest(path=invalid), self.assertRaises(ValueError):
                    PochiCatalog.load(path)
            raw = json.loads(json.dumps(original))
            raw["frame_size"] = [32, 32]
            path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ValueError):
                PochiCatalog.load(path)
            raw = json.loads(json.dumps(original))
            raw["intents"]["feed"] = "invented_clip"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ValueError):
                PochiCatalog.load(path)

    def test_capability_maps_are_immutable(self) -> None:
        catalog = PochiCatalog.load()
        with self.assertRaises(TypeError):
            catalog.clips["missing"] = catalog.clips["idle"]  # type: ignore[index]
