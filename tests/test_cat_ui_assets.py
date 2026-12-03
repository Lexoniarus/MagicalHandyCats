"""Source-fragment assembly preserves corners and removes only the baked notch."""

from __future__ import annotations

import importlib
import unittest

from tools.prepare_runtime_assets import assemble_speech_body


class CatUiAssetTests(unittest.TestCase):
    def test_speech_body_tiles_only_original_strip_and_preserves_all_other_pixels(
        self,
    ) -> None:
        image = importlib.import_module("PIL.Image")
        source = image.new("RGBA", (512, 944))
        for y in range(663, 681):
            for x in range(215, 247):
                source.putpixel((x, y), (x % 256, y % 256, (x + y) % 256, 255))
        before = source.tobytes()
        result = assemble_speech_body(source)
        self.assertEqual(result.size, (32, 16))
        for y in range(16):
            for x in range(32):
                original = (
                    (219 + (x - 4) % 19, 678)
                    if y == 15 and 4 <= x < 29
                    else (215 + x, 663 + y)
                )
                self.assertEqual(result.getpixel((x, y)), source.getpixel(original))
        self.assertEqual(source.tobytes(), before)
