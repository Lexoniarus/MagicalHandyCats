"""Logical game transitions without character frames or cosmetic consumption."""

from collections.abc import Callable

from ...games.connect_four import Move
from ...games.playing_cards import Card
from ..room_playback import InteractionPlayback
from .pacing import GAME_PACING


class RoomGameEffects:
    """Complete nonvisual transitions using the source game pacing.

    Character-specific throws, safe opening and snack props belong to the future
    renderer. They neither consume real food nor gate a backend round.
    """

    def __init__(self, playback: InteractionPlayback) -> None:
        self.playback = playback
        self._timers: set[str] = set()

    def later(self, milliseconds: int, done: Callable[[], None]) -> None:
        token = ""

        def run() -> None:
            self._timers.discard(token)
            done()

        token = self.playback.schedule(milliseconds, run)
        self._timers.add(token)

    def card(
        self, kind: str, card: Card | None, index: int,
        done: Callable[[], None],
    ) -> None:
        duration = (
            GAME_PACING.card_flight_ms if kind in ("player", "dealer")
            else GAME_PACING.card_gather_ms if kind == "gather"
            else GAME_PACING.card_shuffle_ms
        )
        self.later(duration, done)

    def throw(self, move: Move, done: Callable[[], None]) -> None:
        self.later(0, done)

    def finale(self, won: bool, done: Callable[[], None]) -> None:
        self.later(0, done)

    def snapshot(self) -> dict[str, object]:
        return {}

    def close(self) -> None:
        for token in self._timers:
            self.playback.cancel_timer(token)
        self._timers.clear()
