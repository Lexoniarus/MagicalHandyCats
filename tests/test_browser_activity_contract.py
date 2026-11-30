"""Reject forged activity categories and unbounded game-resume payloads."""

from __future__ import annotations

import unittest

from magical_handy_cats.browser.endpoint import COMMANDS, STREAMS
from magical_handy_cats.browser.validation import validate_arguments


class BrowserActivityContractTests(unittest.TestCase):
    def test_only_real_input_and_presentation_pause_are_admitted(self) -> None:
        self.assertIn("frontend_activity", COMMANDS)
        self.assertIn("frontend_activity", STREAMS)
        for kind in ("input", "presentation_pause", "presentation_resume"):
            validate_arguments("frontend_activity", {"kind": kind})
        for args in ({}, {"kind": "poll"}, {"kind": True},
                     {"kind": "input", "elapsed": 900}, {"kind": "tick"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate_arguments("frontend_activity", args)

    def test_resume_cannot_supply_private_game_or_elapsed_state(self) -> None:
        self.assertIn("game_resume", COMMANDS)
        validate_arguments("game_resume", {})
        for args in ({"elapsed": 500}, {"state": {}}, {"reward": 12}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate_arguments("game_resume", args)
