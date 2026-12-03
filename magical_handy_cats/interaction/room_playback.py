"""Drive the existing reaction/animation contracts without Tk or browser APIs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..pet.animation.expression import Expression
from ..pet.interaction_events import SocialCompletion
from ..pet.mind.catalog import Reaction
from .playback import ReactionPlayer
from .room_communication import COMMUNICATION_ACTIONS, communication_reaction


@dataclass(frozen=True, slots=True)
class SpeechSnapshot:
    text: str
    emote: str
    id: int
    active: bool
    story: bool
    accent: str = ""


class InteractionPlayback:
    """One serial timer queue; unread/unshown dialogue cannot earn completion."""

    def __init__(
        self,
        *,
        social_completed: Callable[[SocialCompletion], None],
        mark_spoken: Callable[[], None],
        text_presented: Callable[[str], None] = lambda _event: None,
        wish_presented: Callable[[int], None] = lambda _wish: None,
    ) -> None:
        self._ports: dict[str, Any] = dict(
            social_completed=social_completed,
            mark_spoken=mark_spoken,
            text_presented=text_presented,
            wish_presented=wish_presented,
        )
        self._timers: dict[str, tuple[float, Callable[[], None]]] = {}
        self._speech_timers: dict[str, tuple[float, Callable[[], None]]] = {}
        self._sequence = 0
        self._now = 0.0
        self._speech_now = 0.0
        self._text = self._emote = ""
        self._text_id = 0
        self._receipt_offset = 0
        self._unshown = False
        self._cue_started = 0.0
        self._cue_duration = 0.0
        self._require_text_ack = True
        self._pending_event: str | None = None
        self._pending_wish: int | None = None
        self._text_presented, self._wish_presented = text_presented, wish_presented
        self.animation = "idle"
        self.expression: Expression | None = None
        self._expression_id = 0
        self._emote_id = 0
        self._accent = ""
        self._accent_id = 0
        self.can_express: Callable[[], bool] = lambda: False
        self.action_id = 0
        self.action_timings: tuple[int, ...] | None = None
        self.hold_frame: int | None = None
        self._action_timers: list[str] = []
        self.player = ReactionPlayer(
            schedule=self.schedule_speech,
            cancel_timer=self.cancel_timer,
            display_emote=self._display_emote,
            display_text=self._display_text,
            start_action=self.start_action,
            mark_spoken=mark_spoken,
            is_closed=lambda: False,
            hide_speech=self._hide,
            social_completed=social_completed,
            on_text=lambda event: setattr(self, "_pending_event", event),
            on_wish_text=lambda wish: setattr(self, "_pending_wish", wish),
            express=self.express,
        )

    def park(self) -> dict[str, Any]:
        """Keep game callbacks dormant while this same port presents care."""
        saved = self.__dict__.copy()
        InteractionPlayback.__init__(self, **self._ports)
        self.can_express = saved["can_express"]
        self._receipt_offset = saved["_text_id"] + saved["_receipt_offset"] + 1
        return saved

    def unpark(self, saved: dict[str, Any]) -> None:
        """Restore callbacks with their original owner and remaining active time."""
        self.suspend()
        public_id = (
            max(
                self._text_id + self._receipt_offset,
                saved["_text_id"] + saved["_receipt_offset"],
            )
            + 1
        )
        self.__dict__.clear()
        self.__dict__.update(saved)
        # Preserve timer generations; acknowledgments use a separate public epoch.
        self._receipt_offset = public_id - self._text_id

    def schedule(self, milliseconds: int, callback: Callable[[], None]) -> str:
        self._sequence += 1
        token = str(self._sequence)
        self._timers[token] = self._now + milliseconds / 1000, callback
        return token

    def cancel_timer(self, token: str) -> None:
        self._timers.pop(token, None)
        self._speech_timers.pop(token, None)

    def schedule_speech(self, milliseconds: int, callback: Callable[[], None]) -> str:
        self._sequence += 1
        token = str(self._sequence)
        self._speech_timers[token] = self._speech_now + milliseconds / 1000, callback
        return token

    def advance(self, seconds: float, *, callback_budget: int = 512) -> None:
        if type(callback_budget) is not int or not 1 <= callback_budget <= 4096:
            raise ValueError("Invalid callback budget")
        end = self._now + max(0, seconds)
        for _ in range(callback_budget):
            due = [
                (token, value)
                for token, value in self._timers.items()
                if value[0] <= end
            ]
            if not due:
                break
            token, (deadline, callback) = min(due, key=lambda item: item[1][0])
            self._timers.pop(token, None)
            self._now = deadline
            callback()
        if any(deadline <= end for deadline, _callback in self._timers.values()):
            raise RuntimeError("Active-time callback budget exhausted")
        self._now = end
        # A hidden text must not earn completion, but it must not freeze a
        # physical one-shot pose, object markers or game effects either.
        if self._unshown:
            return
        speech_end = self._speech_now + max(0, seconds)
        for _ in range(512):
            due = [
                (token, value)
                for token, value in self._speech_timers.items()
                if value[0] <= speech_end
            ]
            if not due:
                break
            token, (deadline, callback) = min(due, key=lambda item: item[1][0])
            self._speech_timers.pop(token, None)
            self._speech_now = deadline
            callback()
            if self._unshown:
                return
        self._speech_now = speech_end

    def _display_text(self, text: str, milliseconds: int) -> None:
        self._emote_id += 1
        self._text, self._emote = text, ""
        self._text_id += 1
        self._unshown = self._require_text_ack
        self._cue_started = self._now
        self._cue_duration = max(.5, milliseconds / 1000)
        current = self._text_id

        def expire_unread() -> None:
            if current == self._text_id and self._unshown:
                self.player.cancel()
                self._hide()

        # A dropped presentation receipt cannot pin a cue for the whole session.
        # Expiration cancels the unread interaction without marking it as read.
        self.schedule(max(30000, milliseconds * 3), expire_unread)

    def _display_emote(self, emote: str, milliseconds: int) -> None:
        self._text_id += 1
        self._unshown = False
        self._emote, self._text = emote, ""
        self._emote_id += 1
        self._cue_started = self._now
        self._cue_duration = max(.1, milliseconds / 1000)
        current = self._emote_id

        def clear() -> None:
            if current == self._emote_id:
                self._emote = ""

        self.schedule(milliseconds, clear)

    @property
    def expression_id(self) -> int:
        return self._expression_id

    def express(self, value: Expression | None) -> None:
        self._expression_id += 1
        self.expression = value if self.can_express() else None

    def _hide(self) -> None:
        self._text = self._emote = ""
        self._unshown = False
        self._pending_event = None
        self._pending_wish = None
        self.express(None)

    def cue(self, actor_id: str, generation: str) -> dict[str, Any] | None:
        """One bounded actor-bound speech or emoji surface, never a face fallback."""
        if not self._text and not self._emote:
            return None
        return {
            "id": f"{generation}:{self._text_id + self._receipt_offset}",
            "actor_id": actor_id,
            "generation": generation,
            "kind": "text" if self._text else "emote",
            "text": self._text,
            "emote": self._emote,
            "elapsed": max(0.0, self._now - self._cue_started),
            "duration": self._cue_duration,
            "requires_ack": self._unshown,
        }

    def inspection_hint(self) -> None:
        """A short concurrent accent never replaces readable dialogue."""
        self._accent_id += 1
        current = self._accent_id
        self._accent = "🔎"

        def clear() -> None:
            if current == self._accent_id:
                self._accent = ""

        self.schedule(650, clear)

    def acknowledge(self, text_id: int) -> None:
        if text_id == self._text_id + self._receipt_offset:
            self._unshown = False
            if self._pending_event is not None:
                self._text_presented(self._pending_event)
                self._pending_event = None
            if self._pending_wish is not None:
                self._wish_presented(self._pending_wish)
                self._pending_wish = None

    def next_text(self) -> None:
        if not self._unshown:
            self.player.advance_story()

    def advance_story(self) -> bool:
        return False if self._unshown else self.player.advance_story()

    def comment(self, text: str, milliseconds: int) -> None:
        """Game commentary has its own expiry and never owns gameplay input."""
        self._pending_event = None
        self._pending_wish = None
        self._display_text(text, milliseconds)
        # Optional game commentary must not freeze movement, dealing, drops or
        # input while Katze is outside the independently controlled camera.
        self._unshown = False
        current = self._text_id
        self.schedule(
            milliseconds, lambda: self._hide() if self._text_id == current else None
        )

    def emote(self, name: str, milliseconds: int) -> None:
        self._display_emote(name, milliseconds)

    def silence(self) -> None:
        self._hide()

    def snapshot(self) -> SpeechSnapshot:
        return SpeechSnapshot(
            self._text,
            self._emote,
            self._text_id + self._receipt_offset,
            self.player.active,
            self.player.story_active,
            self._accent,
        )

    def speak(
        self,
        reaction: Reaction | None,
        *,
        completed: Callable[[bool], None] | None = None,
        subject: str | None = None,
        progress: Callable[[int], bool] | None = None,
        animate: bool = True,
        require_presentation: bool = True,
        incidental: bool = False,
    ) -> None:
        reaction = communication_reaction(reaction)
        if reaction is not None and self.animation in COMMUNICATION_ACTIONS:
            self.stop_animation()
        self._require_text_ack = require_presentation
        self.player.play(
            reaction,
            on_complete=completed,
            subject=subject,
            on_progress=progress,
            animate=animate,
            incidental=incidental,
        )

    def stop_animation(self) -> None:
        self.action_id += 1
        self._accent_id += 1
        self._accent = ""
        for token in self._action_timers:
            self.cancel_timer(token)
        self._action_timers.clear()
        self.animation = "idle"
        self.action_timings = None
        self.hold_frame = None

    @property
    def now(self) -> float:
        return self._now

    @property
    def presentation_id(self) -> int:
        """Restart repeated expressions without invalidating physical actions."""
        return -self._expression_id if self.expression is not None else self.action_id

    def start_action(self, name: str, duration: float) -> None:
        """Own one bounded body reaction independently of unread dialogue."""
        self.stop_animation()
        self.animation = name
        identity = self.action_id

        def finish() -> None:
            if self.action_id == identity:
                self.stop_animation()

        self._action_timers.append(
            self.schedule(round(max(.1, duration) * 1000), finish)
        )

    def suspend(self) -> None:
        self.player.cancel()
        self.stop_animation()
        self._timers.clear()
        self._speech_timers.clear()
        self._hide()
