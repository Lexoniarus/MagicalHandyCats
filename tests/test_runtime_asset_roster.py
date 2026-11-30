"""Public admitted art matches the exact selected source-byte receipts."""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from magical_handy_cats.games.playing_cards import STANDARD_DECK

ROOT = Path(__file__).resolve().parents[1]


class RuntimeAssetRosterTests(unittest.TestCase):
    def test_selected_generated_parts_match_hashes_without_raw_or_rejected_art(self):
        receipt = json.loads((ROOT / "web/assets/provenance.json").read_text())
        expected = receipt["generated"]
        self.assertEqual(len(expected), 33)
        actual = {path.relative_to(ROOT).as_posix()
                  for path in (ROOT / "web/assets/generated").rglob("*.png")}
        self.assertEqual(actual, set(expected))
        for relative, row in expected.items():
            self.assertEqual(hashlib.sha256((ROOT / relative).read_bytes()).hexdigest(),
                             row["sha256"])

    def test_cards_cover_exact_domain_deck_and_back_with_original_bytes(self):
        receipt = json.loads((ROOT / "web/assets/provenance.json").read_text())
        expected = {card.asset_name for card in STANDARD_DECK} | {"card_back.png"}
        self.assertEqual(set(receipt["cards"]), expected)
        directory = ROOT / "web/assets/cards"
        self.assertEqual({path.name for path in directory.glob("*.png")}, expected)
        for name, row in receipt["cards"].items():
            self.assertEqual(row["license"], "CC0-1.0")
            actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
            self.assertEqual(actual, row["sha256"])


if __name__ == "__main__":
    unittest.main()
