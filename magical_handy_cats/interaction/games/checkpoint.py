"""Finite private game journals; never included in the player projection."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

from ...application.room_contracts import json_value
from ...games.contracts import GameId
from ...games.mastermind import COLORS
from ...games.quiz_catalogue import QuizCatalogue
from ...games.rock_paper_scissors import Move
from .pacing import GAME_PACING

CHECKPOINT_VERSION = 2
ENGINE_REVISION = "cat-game-phase-journal-2"
MAX_ACTIONS = 4096
MAX_LINES = 32768
MAX_BYTES = 4 * 1024 * 1024
MAX_ELAPSED = 365 * 86400


def fingerprint(catalogue: QuizCatalogue) -> str:
    """Bind deterministic content and pacing; rule changes bump the revision."""
    payload = {"engine": ENGINE_REVISION, "quiz": json_value(catalogue),
               "pacing": json_value(GAME_PACING)}
    return hashlib.sha256(json.dumps(payload, sort_keys=True,
                                    ensure_ascii=False).encode()).hexdigest()


def validate_action(game: GameId, action: str, value: Any) -> None:
    allowed = {
        GameId.ROCK_PAPER_SCISSORS: {"choose"},
        GameId.TIC_TAC_TOE: {"choose", "next"},
        GameId.BLACKJACK: {"hit", "stand", "next"},
        GameId.CONNECT_FOUR: {"choose", "next"},
        GameId.MASTERMIND: {"submit", "next"},
        GameId.QUIZ: {"answer", "next"},
    }
    if action not in allowed[game]:
        raise ValueError("Game action does not belong to this game")
    if action in ("next", "hit", "stand") and value is not None:
        raise ValueError("This game action does not accept a value")
    if action == "choose" and game in (GameId.TIC_TAC_TOE, GameId.CONNECT_FOUR):
        limit = 9 if game is GameId.TIC_TAC_TOE else 7
        if type(value) is not int or not 0 <= value < limit:
            raise ValueError("Game position must be an in-range integer")
    if game is GameId.ROCK_PAPER_SCISSORS:
        if not isinstance(value, str):
            raise ValueError("A move must use its canonical identity")
        Move(value)
    if action == "submit":
        if (not isinstance(value, (tuple, list)) or len(value) != 4
                or any(not isinstance(color, str) or color not in COLORS
                       for color in value)):
            raise ValueError("A guess needs four supported colors")
    if action == "answer" and (
        not isinstance(value, str) or not 1 <= len(value) <= 120
    ):
        raise ValueError("Quiz answer must be an answer identity")


@dataclass(frozen=True, slots=True)
class ReplayAction:
    at: float
    action: str
    value: Any


@dataclass(frozen=True, slots=True)
class GameCheckpoint:
    game: GameId
    episode: str
    seed: int
    elapsed: float
    actions: tuple[ReplayAction, ...]
    dialogue: tuple[dict[str, str], ...]
    experience: dict[str, Any]

    @classmethod
    def parse(cls, data: dict[str, Any], expected_fingerprint: str) -> GameCheckpoint:
        fields = {"version", "fingerprint", "game_id", "episode_id", "seed",
                  "elapsed", "actions", "dialogue", "experience"}
        if set(data) != fields:
            raise ValueError("Invalid game checkpoint fields")
        if (type(data.get("version")) is not int
                or data["version"] != CHECKPOINT_VERSION
                or data.get("fingerprint") != expected_fingerprint):
            raise ValueError("Unsupported game checkpoint content or engine revision")
        if len(json.dumps(data).encode()) > MAX_BYTES:
            raise ValueError("Game checkpoint exceeds the bounded journal size")
        game = GameId(data["game_id"])
        seed, episode = data.get("seed"), data.get("episode_id")
        elapsed: Any = data.get("elapsed")
        if (not isinstance(seed, str) or not seed.isascii() or not seed.isdigit()
                or not 1 <= len(seed) <= 39 or int(seed) >= 2**128
                or not isinstance(episode, str) or not 1 <= len(episode) <= 64
                or not episode.isascii()
                or not all(char.isalnum() or char in "_-" for char in episode)
                or type(elapsed) not in (int, float) or not math.isfinite(elapsed)
                or not 0 <= elapsed <= MAX_ELAPSED):
            raise ValueError("Invalid game seed, episode or active-time bound")
        actions, lines = data.get("actions"), data.get("dialogue")
        if (not isinstance(actions, list) or len(actions) > MAX_ACTIONS
                or not isinstance(lines, list) or len(lines) > MAX_LINES
                or not isinstance(data.get("experience"), dict)):
            raise ValueError("Invalid game checkpoint collections")
        parsed = []
        previous = 0.0
        for event in actions:
            if (not isinstance(event, dict)
                    or set(event) != {"at", "action", "value"}
                    or type(event["at"]) not in (int, float)
                    or not math.isfinite(event["at"])
                    or not previous <= event["at"] <= elapsed
                    or not isinstance(event["action"], str)):
                raise ValueError("Invalid or nonmonotonic replay action")
            validate_action(game, event["action"], event["value"])
            previous = float(event["at"])
            parsed.append(ReplayAction(previous, event["action"], event["value"]))
        for line in lines:
            if (not isinstance(line, dict) or set(line) != {"event", "text"}
                    or not isinstance(line["event"], str)
                    or not 1 <= len(line["event"]) <= 120
                    or not isinstance(line["text"], str) or len(line["text"]) > 4000):
                raise ValueError("Invalid captured game dialogue")
        return cls(game, episode, int(seed), float(elapsed), tuple(parsed),
                   tuple(dict(line) for line in lines), dict(data["experience"]))
