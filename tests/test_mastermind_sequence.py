"""Reading time, serial code reveal, cancellation and real round evidence."""

import unittest

from magical_handy_cats.games.mastermind import MastermindSession
from magical_handy_cats.interaction.games.mastermind_sequence import MastermindSequence
from tests.sequence_support import FakeScheduler

SECRET = ("red", "red", "blue", "green")


class MastermindSequenceTests(unittest.TestCase):
    def setUp(self):
        self.scheduler = FakeScheduler()
        self.tasks = self.scheduler.callbacks
        self.codes, self.events, self.lines, self.emotes = [], [], [], []
        self.hidden = 0
        self.flow = MastermindSequence(
            schedule=self.scheduler.schedule,
            cancel=self.scheduler.cancel,
            present=lambda *_view: None,
            show_code=self.codes.append,
            hide_code=self.hide,
            say=lambda *line: self.lines.append(line),
            animate=lambda _clip: None,
            emote=lambda *emote: self.emotes.append(emote),
            dialogue=lambda event: event,
            round_event=self.events.append,
            game=MastermindSession(lambda: SECRET),
        )
        self.addCleanup(self.flow.close)

    def hide(self):
        self.hidden += 1

    def advance_callback(self):
        self.scheduler.fire(next(iter(self.tasks)))

    def drain(self):
        for _ in range(32):
            if not self.tasks:
                return
            self.advance_callback()
        self.fail("Mastermind sequence did not finish within 32 callbacks")

    def test_greeting_blocks_input_then_reveals_only_after_terminal_guess(self):
        self.flow.greet()
        self.assertFalse(self.flow.submit(SECRET))
        self.assertLessEqual(self.lines[-1][1], 3200)
        self.assertEqual(self.codes[0].slots, (None,) * 4)
        self.advance_callback()
        self.assertTrue(self.flow.submit(SECRET))
        self.assertFalse(self.flow.submit(SECRET))
        for _ in range(4):
            self.assertEqual(next(iter(self.tasks.values()))[0], 90)
            self.assertEqual(self.codes[-1].slots, (None,) * 4)
            self.advance_callback()
        for count in range(1, 5):
            self.assertEqual(next(iter(self.tasks.values()))[0], 180)
            self.advance_callback()
            self.assertEqual(
                self.codes[-1].slots, SECRET[:count] + (None,) * (4 - count)
            )
        self.assertEqual(self.emotes[-1], ("star", 450))
        self.flow.next_round()
        self.assertEqual(self.flow.game.score.games, 1)
        self.drain()
        self.assertFalse(self.flow.busy)
        self.assertEqual([e.outcome for e in self.events], [None, "win"])
        self.flow.next_round()
        self.assertEqual(self.codes[-1].slots, (None,) * 4)
        self.assertEqual(self.flow.game.view.guesses, ())

    def test_close_during_reveal_retains_completed_result_and_cancels_stale_step(self):
        self.flow.greet()
        self.drain()
        self.flow.submit(SECRET)
        for _ in range(4):
            self.advance_callback()
        stale = next(iter(self.tasks.values()))[1]
        count = len(self.codes)
        score = self.flow.close()
        stale()
        self.assertEqual(score.wins, 1)
        self.assertEqual(len(self.codes), count)
        self.assertEqual(self.hidden, 1)
        self.assertFalse(self.tasks)
        self.flow.close()
        self.assertEqual(self.hidden, 1)

    def test_last_attempt_line_and_loss_do_not_leak_secret(self):
        self.flow.greet()
        self.drain()
        for attempt in range(10):
            self.assertTrue(self.flow.submit(("white",) * 4))
            for _ in range(4):
                self.advance_callback()
            if attempt == 8:
                self.assertEqual(self.lines[-1][0], "game_mm_last")
            if attempt < 9:
                self.assertEqual(self.codes[-1].slots, (None,) * 4)
            self.drain()
        self.assertEqual(self.flow.game.score.losses, 1)
        self.assertEqual(self.codes[-1].slots, SECRET)
        self.assertEqual([e.outcome for e in self.events], [None, "loss"])

    def test_interrupted_unfinished_round_has_no_completed_units(self):
        self.flow.greet()
        self.drain()
        self.flow.submit(("white",) * 4)
        self.assertEqual(self.flow.close().games, 0)
        self.assertFalse(self.tasks)

    def test_close_during_feedback_does_not_award_a_pending_result(self):
        self.flow.greet()
        self.drain()
        self.flow.submit(SECRET)
        stale = next(iter(self.tasks.values()))[1]
        self.assertEqual(self.flow.close().games, 0)
        stale()
        self.assertEqual([e.outcome for e in self.events], [None])
        self.assertEqual(self.codes[-1].slots, (None,) * 4)
