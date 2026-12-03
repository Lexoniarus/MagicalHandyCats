"""Existing-pixel edits protect source registration and unrelated artwork."""

from __future__ import annotations

import importlib
import unittest
from typing import Any

from tools.prepare_runtime_assets import (
    FLOP_RED,
    assemble_box_reveal,
    assemble_empty_box,
    clean_playful_flop,
    playback_profiles,
)


class PochiDerivativeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.image: Any = importlib.import_module("PIL.Image")

    def test_flop_edit_changes_only_reviewed_red_and_preserves_input(self) -> None:
        source = self.image.new("RGBA", (384, 64), (201, 172, 153, 255))
        positions = [(2 + index * 3, 5) for index in range(109)]
        for index, (x, y) in enumerate(positions):
            source.putpixel((x, y), sorted(FLOP_RED)[index % 4])
            if index < 53:
                source.putpixel((x, y - 1), (0, 0, 0, 0))
        # Ear pink and blush must never be treated as the unwanted effect.
        source.putpixel((30, 30), (219, 127, 127, 255))
        source.putpixel((31, 30), (225, 151, 146, 255))
        before = source.tobytes()
        result, receipt = clean_playful_flop(source)
        self.assertEqual(source.tobytes(), before)
        self.assertEqual(result.size, source.size)
        self.assertEqual(receipt["changedPixelCount"], 109)
        self.assertEqual(receipt["sourceTransparencyBoundaryPixels"], 53)
        changes = set(positions)
        for y in range(64):
            for x in range(384):
                if (x, y) not in changes:
                    self.assertEqual(result.getpixel((x, y)), source.getpixel((x, y)))
        self.assertEqual(result.getpixel(positions[0]), (54, 32, 16, 255))
        self.assertEqual(result.getpixel(positions[-1]), (255, 255, 227, 255))

    def test_flop_rejects_source_with_unreviewed_mask(self) -> None:
        with self.assertRaisesRegex(ValueError, "109 pixels"):
            clean_playful_flop(self.image.new("RGBA", (384, 64)))

    def test_box_preserves_front_and_reveal_ends_at_exact_original(self) -> None:
        source = self.image.new("RGBA", (64, 64))
        for y in range(44, 61):
            for x in range(13, 51):
                source.putpixel((x, y), (227, 162, 102, 255))
        for y in range(22, 40):
            for x in range(20, 42):
                source.putpixel((x, y), (201, 172, 153, 255))
        before = source.tobytes()
        empty, front = assemble_empty_box(source, self.image)
        reveal = assemble_box_reveal(source, empty, front, self.image)
        self.assertEqual(source.tobytes(), before)
        self.assertEqual(empty.size, (64, 64))
        self.assertEqual(reveal.size, (320, 64))
        self.assertEqual(
            empty.crop((0, 44, 64, 61)).tobytes(),
            source.crop((0, 44, 64, 61)).tobytes(),
        )
        self.assertEqual(reveal.crop((256, 0, 320, 64)).tobytes(), before)
        for index in range(5):
            frame = reveal.crop((index * 64, 44, (index + 1) * 64, 61))
            self.assertEqual(frame.tobytes(), source.crop((0, 44, 64, 61)).tobytes())

    def test_profiles_exclude_flash_and_rebound_and_bound_optional_acting(self) -> None:
        profiles = playback_profiles()
        self.assertEqual(profiles["jump_landing"]["sequence"], [6, 7, 8, 9])
        self.assertNotIn(10, profiles["jump"]["sequence"])
        self.assertEqual(profiles["flop_recovery"]["sequence"], [4, 3, 2, 1, 0])
        self.assertEqual(profiles["rest_recovery"]["sequence"], [3, 2, 1, 0])
        self.assertEqual(profiles["happy"]["durationMs"], 120)
        for identity in ("dance", "crying", "surprised", "excited", "hurt", "dead_1"):
            self.assertFalse(profiles[identity]["loop"])
            self.assertEqual(profiles[identity]["maxCycles"], 1)
