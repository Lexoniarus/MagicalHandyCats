"""Compose source social selection and offline daily readings without a room UI."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from ..application.active_time import SessionInputs
from ..application.commands import CareCommand
from ..application.horoscope_coordinator import HoroscopeCoordinator
from ..application.horoscope_models import (
    HoroscopeDay,
    HoroscopeHistory,
    SkyCalculator,
)
from ..application.router import ApplicationRouter
from ..application.settings import PetSettings
from ..application.social_content import PreparedSocialContent, SocialCategory
from ..application.social_coordinator import SocialContentCoordinator
from ..application.social_fetch import SocialContentWorker
from ..application.social_history import SocialContentHistory
from ..application.storage_contracts import StorageError
from ..infrastructure.horoscope_catalogue import load_horoscope_catalogue
from ..infrastructure.local_jokes import load_local_jokes
from ..interaction.book import HoroscopePlayback
from ..interaction.room_playback import InteractionPlayback
from ..interaction.social import SocialConversationRuntime, SocialRuntimePorts
from ..pet.horoscope import HoroscopeEntry
from ..pet.mind import PetMind
from ..pet.mind.catalog import Reaction
from ..pet.needs import NeedCondition
from ..pet.routine import context_at
from ..pet.state import PetState
from ..world.contracts import ObjectState, WorldObjectSnapshot
from ..world.state import WorldState


class CatContent:
    """Keep history, admission, reading progress and provider caps in source owners."""

    def __init__(
        self,
        *,
        state: PetState,
        settings: PetSettings,
        mind: PetMind,
        router: ApplicationRouter,
        playback: InteractionPlayback,
        world: WorldState,
        inputs: Callable[[], SessionInputs],
        worker: SocialContentWorker,
        calculator: SkyCalculator,
        social_history: SocialContentHistory,
        horoscope_history: HoroscopeHistory,
        persist_social: Callable[[], StorageError | None],
        persist_reading: Callable[[], bool],
        can_start: Callable[[], bool],
        place_book: Callable[[], WorldObjectSnapshot],
        settle_book: Callable[[str], None],
    ) -> None:
        self._state, self._settings, self._mind = state, settings, mind
        self._router, self._playback, self._world = router, playback, world
        self._inputs, self._persist_social = inputs, persist_social
        self._place_book, self._settle_book = place_book, settle_book
        self.social = SocialContentCoordinator(
            worker,
            history=social_history,
            wall_time=lambda: inputs().wall_time,
            local_content=load_local_jokes(),
            persist_requests=persist_social,
        )
        self.runtime = SocialConversationRuntime(
            self.social,
            SocialRuntimePorts(
                can_start=can_start,
                can_wait=can_start,
                defer=lambda callback: callback(),
                start=self._start_social,
                show_wait=playback.speak,
                clear_wait=playback.player.cancel,
                persist_admission=self._persist_admission,
                show_status=lambda text: playback.comment(text, 4000),
            ),
        )
        self.horoscope = HoroscopeCoordinator(
            load_horoscope_catalogue(),
            calculator,
            sign=lambda: settings.zodiac_sign,
            reactions=self._reactions,
            credit=self._credit,
            persist=persist_reading,
            history=horoscope_history,
            wall_time=lambda: inputs().wall_time,
            expire_at=self._expire,
        )
        self._active_book: str | None = None
        self.book = HoroscopePlayback(
            self.horoscope,
            playback.player,
            lambda _pose: None,
            schedule=playback.schedule_speech,
            cancel_timer=playback.cancel_timer,
        )

    def activate(self) -> None:
        """Opening/snapshotting a session never fetches or writes a save."""
        if self.social.enabled != self._settings.online_social:
            self.runtime.set_enabled(self._settings.online_social)

    def _persist_admission(self) -> None:
        error = self._persist_social()
        if error is not None:
            raise error

    def _start_social(self, content: PreparedSocialContent) -> bool:
        outcome = self._router.dispatch(
            CareCommand("talk", conversation=content),
            inputs=self._inputs(),
        )
        self._playback.speak(outcome.reaction)
        return outcome.reaction is not None

    def _reactions(
        self,
        entry: HoroscopeEntry,
    ) -> tuple[Reaction, Reaction | None, Reaction]:
        inputs = self._inputs()
        context, now = context_at(inputs.wall_time), inputs.monotonic_time
        dialogue = replace(
            self._mind.dialogue_context(self._state, context, now),
            horoscope_comment_key=next(
                (p.comment_key for p in entry.passages if p.comment_key),
                None,
            ),
        )
        opening, closing = (
            self._mind.select_reaction(
                event,
                self._state,
                context,
                now,
                dialogue=dialogue,
            )
            for event in ("horoscope_opening", "horoscope_closing")
        )
        if opening is None or closing is None:
            raise ValueError("Missing cat horoscope framing")
        comment = (
            self._mind.select_reaction(
                "horoscope_comment",
                self._state,
                context,
                now,
                dialogue=dialogue,
            )
            if NeedCondition.LOW_ENERGY not in dialogue.need_conditions
            else None
        )
        return opening, comment, closing

    def _credit(self, day: HoroscopeDay) -> Callable[[], None]:
        checkpoint = self._state.capture_checkpoint()
        self._router.dispatch(
            CareCommand("talk", book_reading=day.reading),
            inputs=self._inputs(),
        )
        return lambda: self._state.restore_checkpoint(checkpoint)

    def _expire(self, book: str, deadline: float) -> Callable[[], None]:
        previous = self._world.snapshot()
        self._world.set_book_expiry(book, deadline)
        return lambda: self._world.restore_snapshot(previous)

    def select(self, category: str) -> None:
        selected = SocialCategory(category)
        self.activate()
        self.runtime.select(selected)

    def read(self) -> bool:
        existing = next(
            (
                item
                for item in self._world.snapshot().objects
                if item.definition_id == "horoscope_book"
                and item.state not in (ObjectState.CONSUMED, ObjectState.REMOVED)
            ),
            None,
        )
        status = self.horoscope.availability(
            existing.instance_id if existing else None,
        )
        if status not in ("ready", "resume", "replay"):
            return False
        before = self._world.snapshot()
        if existing is None:
            existing = self._place_book()
        else:
            self._settle_book(existing.instance_id)
        try:
            book_id = existing.instance_id
            accepted = self.book.start(
                book_id,
                lambda success: self._finished_book(book_id, success),
            )
        except Exception:
            self._world.restore_snapshot(before)
            raise
        if accepted:
            self._active_book = existing.instance_id
        else:
            self._world.restore_snapshot(before)
        return accepted

    def _finished_book(self, book: str, success: bool) -> None:
        self._active_book = None
        self._settle_book(book)
        if success:
            self.horoscope.put_down(book)

    def update(self) -> None:
        self.activate()
        self.runtime.poll()
        now = self._inputs().wall_time
        objects = {item.instance_id: item for item in self._world.snapshot().objects}
        for book in self.horoscope.obsolete_books():
            item = objects.get(book)
            # Saved reading history may retain a legitimately retired identity.
            if (
                item is not None
                and item.expires_at is None
                and item.state
                not in (
                    ObjectState.CONSUMED,
                    ObjectState.REMOVED,
                )
            ):
                self._world.set_book_expiry(book, now)
        for book in self._world.expire_books(now):
            self.book.expire(book)

    def suspend(self) -> None:
        active = self._active_book
        self.runtime.cancel()
        self.book.stop()
        if active is not None:
            day = self.horoscope.for_book(active)
            if day is not None and day.completed:
                self.horoscope.put_down(active)

    def close(self) -> None:
        self.suspend()
        self.runtime.close()
