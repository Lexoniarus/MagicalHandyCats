"""Compose all existing game timelines with web effects and canonical rewards."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from ...application.active_time import SessionInputs
from ...application.game_experience import (
    experience_from_rock_paper_scissors,
    experience_from_session,
)
from ...application.room_contracts import json_value
from ...application.router import ApplicationRouter
from ...games.blackjack import Blackjack
from ...games.contracts import GameId, GameRoundEvent
from ...games.mastermind import COLORS, MastermindSession
from ...games.playing_cards import Card
from ...games.quiz import QuizSession
from ...games.quiz_catalogue import QuizCatalogue
from ...games.rock_paper_scissors import Move, RockPaperScissors
from ...games.tic_tac_toe import TicTacToe
from ...pet.animation.expression import event_expression
from ...pet.mind import PetMind
from ...pet.routine import context_at
from ...pet.state import PetState
from ..room_communication import COMMUNICATION_ACTIONS
from ..room_playback import InteractionPlayback
from ..view_models.mastermind_models import CodeView
from .blackjack_sequence import BlackjackSequence
from .checkpoint import (
    CHECKPOINT_VERSION,
    MAX_ACTIONS,
    GameCheckpoint,
    fingerprint,
    validate_action,
)
from .connect_four_sequence import ConnectFourSequence
from .deferred_executor import DeferredSearchExecutor
from .mastermind_sequence import MastermindSequence
from .quiz_sequence import QuizSequence
from .rock_paper_scissors_sequence import RockPaperScissorsSequence
from .room_effects import RoomGameEffects
from .tic_tac_toe_sequence import TicTacToeSequence


class GameSessionCoordinator:
    """One transient game; the existing coordinator alone grants pet effects."""

    def __init__(
        self,
        router: ApplicationRouter,
        state: PetState,
        mind: PetMind,
        playback: InteractionPlayback,
        inputs: Callable[[], SessionInputs],
        quiz_catalogue: QuizCatalogue | None = None,
    ) -> None:
        self._quiz_catalogue = quiz_catalogue or QuizCatalogue.load(
            Path(__file__).resolve().parents[2] / "data/quiz.de.json"
        )
        self.router, self.state, self.mind = router, state, mind
        self.playback, self.inputs = playback, inputs
        self.sequence: Any = None
        self.game_id: GameId | None = None
        self.visible: dict[str, Any] = {}
        self._busy = False
        self.effects: RoomGameEffects | None = None
        self._seed = random.SystemRandom().getrandbits(128)
        self._rng = random.Random(self._seed)
        self._episode = ""
        self._elapsed = 0.0
        self._actions: list[dict[str, Any]] = []
        self._lines: list[dict[str, str]] = []
        self._replaying = False
        self._line_cursor = 0
        self._parked: dict[str, Any] | None = None
        self._parked_checkpoint: dict[str, Any] | None = None

    @property
    def care_pause(self) -> bool:
        return self._parked is not None

    def pause_for_care(self) -> None:
        if self.game_id is not None and not self.care_pause:
            self._parked_checkpoint = self.export_checkpoint()
            self._parked = self.playback.park()

    def resume_after_care(self) -> None:
        if self._parked is not None:
            self.playback.unpark(self._parked)
            self._parked = self._parked_checkpoint = None

    def _dialogue(self, event: str) -> str:
        if self._replaying:
            if self._line_cursor >= len(self._lines):
                raise ValueError("Game checkpoint is missing captured dialogue")
            line = self._lines[self._line_cursor]
            self._line_cursor += 1
            if line["event"] != event:
                raise ValueError("Game checkpoint dialogue phase mismatch")
            return line["text"]
        reaction = self.mind.select_reaction(
            event,
            self.state,
            context_at(self.inputs().wall_time),
            self.inputs().monotonic_time,
        )
        text = reaction.text if reaction is not None else ""
        self._lines.append({"event": event, "text": text})
        return text

    def _round(self, event: GameRoundEvent) -> None:
        if not self._replaying:
            self.router.observe_game_round(event, inputs=self.inputs())

    def _present(self, **data: Any) -> None:
        self.visible.update({key: json_value(value) for key, value in data.items()})

    def _animate(self, name: str) -> None:
        """Speech owns V3 expressions; other gestures have a bounded lifetime."""
        if name == "idle" or name in COMMUNICATION_ACTIONS:
            self.playback.stop_animation()
            self.playback.express(None)
        else:
            self.playback.start_action(name, 0.0)

    def open(
        self,
        game_id: str,
        *,
        seed: int | None = None,
        episode: str | None = None,
    ) -> None:
        selected = GameId(game_id)
        if seed is not None and (type(seed) is not int or not 0 <= seed < 2**128):
            raise ValueError("Game seed must be an unsigned 128-bit integer")
        if episode is not None and (
            not isinstance(episode, str)
            or not 1 <= len(episode) <= 64
            or not episode.isascii()
            or not all(char.isalnum() or char in "_-" for char in episode)
        ):
            raise ValueError("Invalid game episode identity")
        self.close()
        self._seed = random.SystemRandom().getrandbits(128) if seed is None else seed
        self._rng = random.Random(self._seed)
        self._episode = episode or uuid4().hex
        self._elapsed = 0.0
        self._actions = []
        if not self._replaying:
            self._lines = []
        self.game_id = selected
        self.effects = RoomGameEffects(self.playback)
        common: dict[str, Any] = dict(
            schedule=self.playback.schedule,
            cancel=self.playback.cancel_timer,
            say=self.playback.comment,
            animate=self._animate,
            dialogue=self._dialogue,
            round_event=self._round,
            session_id=self._episode,
            express_event=lambda event: self.playback.express(event_expression(event)),
        )
        emote = self.playback.emote
        if self.game_id == GameId.ROCK_PAPER_SCISSORS:
            self.sequence = RockPaperScissorsSequence(
                **common,
                show_emote=emote,
                show_companion_hand=lambda move, _ms: self._present(companion=move),
                reveal_player=lambda move, score: self._present(
                    player=move, score=score
                ),
                set_busy=self._set_busy,
                clear_hand=lambda: self._present(companion=None, player=None),
                presentation=None,
                game=RockPaperScissors(random_index=self._rng.randrange),
            )
        elif self.game_id == GameId.TIC_TAC_TOE:
            self.sequence = TicTacToeSequence(
                **common,
                emote=emote,
                present=lambda board, score: self._present(board=board, score=score),
                game=TicTacToe(random_index=self._rng.randrange),
            )
        elif self.game_id == GameId.BLACKJACK:
            self.sequence = BlackjackSequence(
                **common,
                emote=emote,
                present=lambda table, score: self._present(table=table, score=score),
                hand=lambda hand, flip: self._present(hand=hand, flip=flip),
                motion=self._card_motion,
                silence=self.playback.silence,
                game=Blackjack(shuffle_deck=self._rng.shuffle),
            )
        elif self.game_id == GameId.CONNECT_FOUR:
            self.sequence = ConnectFourSequence(
                **common,
                emote=emote,
                executor=DeferredSearchExecutor(self.playback.schedule),
                present=lambda board, score, busy, drop: self._present(
                    board=board,
                    score=score,
                    busy=busy,
                    drop=drop,
                ),
                throw=self.effects.throw,
                random_index=self._rng.randrange,
            )
        elif self.game_id == GameId.MASTERMIND:
            self.visible["colors"] = list(COLORS)
            self.sequence = MastermindSequence(
                **common,
                emote=emote,
                present=lambda view, score, busy, count: self._present(
                    view=view,
                    score=score,
                    busy=busy,
                    feedback_count=count,
                ),
                show_code=self._show_code,
                hide_code=lambda: self._present(code=None),
                finale=self.effects.finale,
                game=MastermindSession(
                    lambda: tuple(self._rng.choice(COLORS) for _ in range(4)),
                ),
            )
        else:
            self.sequence = QuizSequence(
                QuizSession(self._quiz_catalogue, self._rng),
                **common,
                emote=emote,
                present=lambda: None,
            )
        self.sequence.greet()

    def _show_code(self, code: CodeView) -> None:
        self._present(code=code)

    def _card_motion(
        self, kind: str, card: Card | None, index: int, done: Callable[[], None]
    ) -> None:
        assert self.effects is not None
        # Never send a hole-card face to the renderer during its dealing flight.
        visible = kind != "dealer" or index == 0 or self.sequence.dealer_revealed
        self.effects.card(kind, card if visible else None, index, done)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy

    def action(self, action: str, value: Any = None) -> None:
        if self.care_pause:
            raise ValueError("Pochi braucht zuerst Pflege; die Partie bleibt erhalten.")
        if self.sequence is None or self.game_id is None:
            raise ValueError("Kein Spiel geöffnet.")
        flow = self.sequence
        validate_action(self.game_id, action, value)
        if len(self._actions) >= MAX_ACTIONS:
            raise ValueError("Please finish this game session before continuing")
        if self.game_id == GameId.ROCK_PAPER_SCISSORS and action == "choose":
            flow.choose(Move(value))
        elif self.game_id == GameId.TIC_TAC_TOE:
            flow.choose(cast(int, value)) if action == "choose" else flow.next_round()
        elif self.game_id == GameId.BLACKJACK:
            if action == "hit":
                flow.hit()
            elif action == "stand":
                flow.stand()
            elif action == "next":
                flow.advance()
            else:
                raise ValueError("Unbekannte Kartenaktion.")
        elif self.game_id == GameId.CONNECT_FOUR:
            flow.choose(cast(int, value)) if action == "choose" else flow.next_round()
        elif self.game_id == GameId.MASTERMIND:
            flow.submit(
                tuple(cast(list[str] | tuple[str, ...], value))
            ) if action == "submit" else flow.next_round()
        elif self.game_id == GameId.QUIZ:
            flow.answer(str(value)) if action == "answer" else flow.advance()
        else:
            raise ValueError("Unbekannte Spielaktion.")
        if not self._replaying:
            self._actions.append({
                "at": self._elapsed,
                "action": action,
                "value": json_value(value),
            })

    def advance(self, seconds: float) -> None:
        """Only visible active time advances game phases; offline time is separate."""
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Active game time must be finite and nonnegative")
        duration = min(max(0.0, seconds), 1.0)
        self.playback.advance(duration)
        if self.care_pause:
            return
        if self.game_id is not None:
            self._elapsed += duration

    def export_checkpoint(self) -> dict[str, Any] | None:
        """A private deterministic phase journal reconstructs callback closures.

        Only validated finite game actions, active-time boundaries and selected
        dialogue are encoded. No executable callback, pickle or secret is sent
        in the public projection. Rebuilding suppresses all domain effects.
        """
        if self._parked_checkpoint is not None:
            return deepcopy(self._parked_checkpoint)
        if self.game_id is None:
            return None
        return deepcopy({
            "version": CHECKPOINT_VERSION,
            "fingerprint": fingerprint(self._quiz_catalogue),
            "game_id": self.game_id.value,
            "episode_id": self._episode,
            "seed": str(self._seed),
            "elapsed": self._elapsed,
            "actions": list(self._actions),
            "dialogue": list(self._lines),
            "experience": self.router.export_game_checkpoint(),
        })

    def restore_checkpoint(self, data: dict[str, Any]) -> None:
        """Recreate the last durable phase without rewards, greetings or new RNG."""
        checkpoint = GameCheckpoint.parse(data, fingerprint(self._quiz_catalogue))
        self.router.validate_game_checkpoint(checkpoint.experience)
        pending = checkpoint.experience.get("round")
        if pending is not None and (
            pending["start"]["game_id"] != checkpoint.game.value
            or pending["start"]["session_id"] != checkpoint.episode
        ):
            raise ValueError("Pending game assignment belongs to another episode")
        previous = self.export_checkpoint()
        self._replaying = True
        try:
            self._reconstruct(checkpoint, data["actions"])
        except Exception:
            # A validly shaped but impossible journal must not discard an already
            # open game. Rebuild its own known-good finite journal without credit.
            if previous is not None:
                self._reconstruct(
                    GameCheckpoint.parse(
                        previous,
                        fingerprint(self._quiz_catalogue),
                    ),
                    previous["actions"],
                )
            else:
                self.close()
            raise
        finally:
            self._replaying = False

    def _reconstruct(
        self, checkpoint: GameCheckpoint, actions: list[dict[str, Any]]
    ) -> None:
        self._lines = list(checkpoint.dialogue)
        self._line_cursor = 0
        self.open(
            checkpoint.game.value, seed=checkpoint.seed, episode=checkpoint.episode
        )
        for event in checkpoint.actions:
            self._advance_to(event.at)
            self.action(event.action, event.value)
        self._advance_to(checkpoint.elapsed)
        if self._line_cursor != len(checkpoint.dialogue):
            raise ValueError("Incomplete game checkpoint phase reconstruction")
        self._actions = deepcopy(actions)
        self.router.restore_game_checkpoint(checkpoint.experience)

    def _advance_to(self, target: float) -> None:
        difference = target - self._elapsed
        if difference > 1e-8:
            self.playback.advance(difference, callback_budget=4096)
            self._elapsed = target

    def snapshot(self) -> dict[str, Any] | None:
        if self.sequence is None or self.game_id is None:
            return None
        data = deepcopy({"id": self.game_id.value, **self.visible})
        data["episode_id"] = self._episode
        data["care_pause"] = self.care_pause
        data["props"] = self.effects.snapshot() if self.effects else {}
        flow = self.sequence
        data["busy"] = getattr(flow, "busy", self._busy)
        if self.game_id == GameId.TIC_TAC_TOE:
            data["busy"] = flow.game.board.turn == "O" and (
                flow.game.board.winner is None
            )
        if self.game_id == GameId.QUIZ:
            game = flow.game
            question = game.current
            data.update(
                question=question.text if flow.question_visible else "",
                answers=json_value(question.answers[: flow.visible_answers]),
                correct=question.correct_answer_id if flow.revealed else None,
                explanation=question.explanation if flow.revealed else "",
                selected=game.selected,
                finished=game.finished,
                index=game.index,
                score=flow.visible_correct,
                revealed=flow.revealed,
            )
        elif self.game_id == GameId.ROCK_PAPER_SCISSORS:
            data["score"] = json_value(flow.score)
            data["result"] = json_value(flow.revealed_result)
        elif self.game_id == GameId.MASTERMIND:
            # Already evaluated rule truth remains private until each cue. The
            # renderer receives only the revealed prefix, not hidden total counts.
            view = cast(dict[str, Any], data.get("view", {}))
            guesses = view.get("guesses", [])
            count = min(4, max(0, int(data.get("feedback_count", 0))))
            if guesses:
                latest = guesses[-1]["feedback"]
                exact = min(latest["exact"], count)
                latest["exact"] = exact
                latest["misplaced"] = min(latest["misplaced"], max(0, count - exact))
            if count < 4:
                view["result"] = None
        return cast(dict[str, Any], json_value(data))

    def close(self) -> None:
        self.resume_after_care()
        if self.sequence is None:
            return
        flow, game_id = self.sequence, self.game_id
        self.sequence = None
        summary = flow.close()
        if self.effects is not None:
            self.effects.close()
            self.effects = None
        if not self._replaying and game_id == GameId.ROCK_PAPER_SCISSORS:
            self.router.complete_game(
                experience_from_rock_paper_scissors(flow.score), inputs=self.inputs()
            )
        elif not self._replaying and game_id != GameId.QUIZ:
            self.router.complete_game(
                experience_from_session(summary), inputs=self.inputs()
            )
        self.game_id = None
        self.visible.clear()
        self._busy = False
        self.playback.stop_animation()
        self.playback.express(None)
