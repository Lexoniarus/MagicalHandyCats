"""The retained quiz rules accept explicit product content without Aiko questions."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from magical_handy_cats.games.quiz import QuizSession
from magical_handy_cats.games.quiz_catalogue import QuizCatalogue


class QuizContentTests(unittest.TestCase):
    def test_explicit_catalogue_can_complete_a_whole_core_round(self) -> None:
        rows = [
            {
                "id": f"test_{i}", "revision": 1, "topic": "test",
                "difficulty": "easy", "variety_group": f"group_{i}",
                "editorial_status": "approved", "question": f"Testfrage {i}?",
                "answers": [
                    {"id": f"answer_{i}_{j}", "text": f"Antwort {j}"}
                    for j in range(4)
                ],
                "correct_answer_id": f"answer_{i}_0",
                "explanation": "Eine synthetische Testantwort.",
            }
            for i in range(10)
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "quiz.json"
            path.write_text(
                json.dumps({"version": 1, "questions": rows}), encoding="utf-8",
            )
            session = QuizSession(QuizCatalogue.load(path), random.Random(1))
            while not session.finished:
                self.assertTrue(session.answer(session.current.correct_answer_id))
                if not session.finished:
                    session.advance()
            self.assertEqual(session.correct, 10)
            self.assertEqual(session.rounds_completed, 1)
            with self.assertRaises(ValueError):
                session.answer(session.current.correct_answer_id)
