"""Compose one cat session without a renderer, background process or Aiko assets."""

from __future__ import annotations

import random
from pathlib import Path
from threading import get_ident
from typing import Any

from ..application.active_time import ActiveSessionClock, SessionInputs
from ..application.commands import CareCommand
from ..application.contact import (
    ContactCoordinator,
    ContactPorts,
    acknowledge_interaction_text,
)
from ..application.controller import CareController, CareOutcome
from ..application.game_experience import GameExperienceCoordinator
from ..application.horoscope_models import HoroscopeHistory, SkyCalculator
from ..application.read_snapshot import snapshot_pet
from ..application.room_routine import RoomRoutine
from ..application.router import ApplicationRouter
from ..application.session import PetSessionRestorer
from ..application.session_time import SessionTimeProgression
from ..application.social_content import PreparedSocialContent
from ..application.social_fetch import SocialContentWorker
from ..application.storage_contracts import SaveRevision, StorageError
from ..application.wish_context import wish_context_for
from ..application.wish_forecast import (
    ForecastMessage,
    RoomTimeProgression,
    WishForecastService,
)
from ..character.animation import CatIntent
from ..character.profile import CatProfile
from ..games.contracts import GameId
from ..infrastructure.astronomy import AstronomyEngineCalculator
from ..infrastructure.social_api import HttpSocialContentWorker
from ..infrastructure.sqlite.store import SqliteStateStore
from ..infrastructure.world_catalog import build_domain_definitions
from ..interaction.games.session import GameSessionCoordinator
from ..interaction.room_playback import InteractionPlayback, SpeechSnapshot
from ..pet.care_result import CareEffect
from ..pet.food import FoodId
from ..pet.food_catalog import DEFAULT_CATALOG
from ..pet.interaction_events import SocialCompletion
from ..pet.mind.object_memory import ObjectMemory
from ..pet.routine import context_at
from ..pet.state import PetState
from ..pet.wish_catalog import WISH_CATALOG
from ..pet.wishes import WishContext, wish_to_express
from ..presentation.care_text import format_care_response
from ..world.contracts import (
    ObjectFootprint,
    ObjectState,
    WorldObjectSnapshot,
    WorldSnapshot,
    WorldSurface,
)
from ..world.state import WorldState
from .clock import SessionClock, SystemClock
from .content import CatContent
from .contracts import CareReply, CatSnapshot, PendingSaveError
from .items import CatItems


class CatSession:
    """Own composition and persistence; existing owners retain all domain rules.

    Domain owners retain care, time, games, wishes and conversation rules.
    Transient presentation is headless; no renderer or server is started.
    """

    def __init__(
        self,
        store: SqliteStateStore,
        profile: CatProfile,
        clock: SessionClock,
        *,
        rng: random.Random,
        worker: SocialContentWorker | None = None,
        calculator: SkyCalculator | None = None,
    ) -> None:
        self._owner_thread = get_ident()
        self._store, self._profile, self._clock = store, profile, clock
        self._time = ActiveSessionClock(
            clock.elapsed_time,
            wall_time=clock.wall_time,
        )
        restored = PetSessionRestorer(
            store,
            wall_time=clock.wall_time,
            clock=self._time,
            wish_context=lambda state, settings: wish_context_for(
                state,
                online_social=settings.online_social,
            ),
            routine_factory=RoomRoutine,
        ).restore()
        self._state, self._settings = restored.state, restored.settings
        self._adaptive, self._revision = restored.adaptive, restored.revision
        self._social, self._horoscope = restored.social_history, restored.horoscope
        if self._revision.value == 0:
            # The cat routine is undecided; do not impose the old human schedule.
            self._settings.auto_routine = False
        self._settings.observe_computer = False
        self._settings.learn_rhythm = False
        self._settings.follow_cursor = False
        self._world = (
            WorldState(restored.world.surface, restored.world.definitions)
            if restored.world is not None
            else WorldState(
                WorldSurface(180, 320),
                build_domain_definitions(DEFAULT_CATALOG),
            )
        )
        if self._world is not None and restored.world is not None:
            self._world.restore_snapshot(restored.world)
        self._memory = ObjectMemory(
            restored.object_memory,
            now=clock.monotonic_time(),
        )
        self._content: CatContent | None = None
        self._progression = RoomTimeProgression(
            SessionTimeProgression(self._world, self._memory),
            self._wish_context,
        )
        progression = self._progression
        self._mind = profile.create_mind(
            started_at=clock.monotonic_time(),
            rng=rng,
        )
        self._router = ApplicationRouter(
            CareController(
                self._state,
                self._mind,
                self._adaptive,
                clock=self._time,
                progression=progression,
            ),
            game_experience=GameExperienceCoordinator(
                self._state,
                self._mind,
                self._adaptive,
                clock=self._time,
                progression=progression,
                arrangement_ready=lambda: True,
            ),
        )
        self._save_pending = False
        self._pending_outcome: CareOutcome | None = None
        self._dialogue_receipts: dict[str, SocialCompletion] = {}
        self._storage_error: StorageError | None = None
        self._suspended = self._closed = False
        self._last_tick = clock.monotonic_time()
        self._next_comment = self._last_tick + rng.uniform(60, 140)
        self._playback = InteractionPlayback(
            social_completed=self._social_completed,
            mark_spoken=lambda: setattr(
                self._mind,
                "last_spoken",
                clock.monotonic_time(),
            ),
            text_presented=lambda event: acknowledge_interaction_text(
                self._state,
                event,
            ),
            wish_presented=self._state.note_wish_expression,
        )
        self._games = GameSessionCoordinator(
            self._router,
            self._state,
            self._mind,
            self._playback,
            self._inputs,
        )
        self._contact = ContactCoordinator(
            state=self._state,
            mind=self._mind,
            adaptive=self._adaptive,
            wall_time=clock.wall_time,
            monotonic_time=clock.monotonic_time,
            ports=ContactPorts(
                context=lambda: context_at(clock.wall_time()),
                mark_hover=lambda _now: None,
                interrupt_walk=lambda: None,
                show_toolbar=lambda: None,
                game_open=lambda: self._games.game_id is not None,
                cancel_followup=lambda: None,
                hide_speech=self._playback.silence,
                react=lambda reaction, _duration: self._playback.speak(reaction),
                should_greet=lambda _now: True,
                story_active=lambda: self._playback.player.story_active,
                advance_story=self._playback.advance_story,
                foreground_active=lambda: any(
                    item.state == ObjectState.PET_HELD
                    for item in self._world.snapshot().objects
                ),
                playback_active=lambda: self._playback.player.active,
                interruptible_playback=lambda: self._playback.player.interruptible,
                reaction_event=lambda: self._playback.player.event,
                advance_time=lambda: self._router.advance_time(self._inputs()),
                wake_from_clicks=self._wake_from_clicks,
            ),
        )
        self._items = CatItems(
            self._world,
            self._state,
            self._memory,
            self._mind,
            self._adaptive,
            clock=self._time,
            progression=progression,
            inputs=self._inputs,
        )
        self._content = CatContent(
            state=self._state,
            settings=self._settings,
            mind=self._mind,
            router=self._router,
            playback=self._playback,
            world=self._world,
            inputs=self._inputs,
            worker=worker or HttpSocialContentWorker(),
            calculator=calculator or AstronomyEngineCalculator(),
            social_history=self._social,
            horoscope_history=self._horoscope,
            persist_social=self._persist_social,
            persist_reading=self._persist_reading,
            can_start=lambda: not self._state.sleeping
            and self._games.game_id is None
            and not self._suspended,
        )

    @classmethod
    def open(
        cls,
        path: Path,
        *,
        clock: SessionClock | None = None,
        profile: CatProfile | None = None,
        rng: random.Random | None = None,
        worker: SocialContentWorker | None = None,
        calculator: SkyCalculator | None = None,
    ) -> CatSession:
        """Use only the explicit destination; never discover a personal Aiko save."""
        return cls(
            SqliteStateStore(path),
            profile or CatProfile.load(),
            clock or SystemClock(),
            rng=rng or random.Random(),
            worker=worker,
            calculator=calculator,
        )

    def _require_owner(self) -> None:
        if get_ident() != self._owner_thread:
            raise RuntimeError("Cat session operations require the owner thread")

    def _require_ready(self) -> None:
        self._require_owner()
        if self._closed:
            raise RuntimeError("Cat session is closed")
        if self._save_pending:
            raise PendingSaveError("Retry the pending save before another action")
        if self._suspended:
            raise RuntimeError("Resume the suspended session before another action")

    def _inputs(self) -> SessionInputs:
        return SessionInputs(
            self._clock.wall_time(),
            self._clock.monotonic_time(),
            self._settings.auto_routine,
            None,
            False,
            False,
            None,
            sleep_context=self._adaptive.sleep_context(),
        )

    def snapshot(self) -> CatSnapshot:
        """Read detached values; reading does not advance time or write a save."""
        self._require_owner()
        return CatSnapshot(
            snapshot_pet(self._state, wish_context=self._wish_context()),
            self._revision.value,
            self._save_pending,
        )

    def perform_care(
        self,
        action: str,
        *,
        food_id: FoodId | None = None,
    ) -> CareReply:
        self._require_ready()
        if action == "play":
            raise ValueError("Choose a minigame with open_game")
        if self._games.game_id is not None:
            raise RuntimeError("Close the active game before care")
        command = CareCommand.from_action(action, food_id=food_id)
        self._cancel_conversation()
        outcome = self._router.dispatch(
            command,
            inputs=self._inputs(),
        )
        self._pending_outcome = outcome
        self._save_pending = True
        reply = self.retry_save()
        assert reply is not None
        return reply

    def tick(self) -> None:
        """Consume elapsed time once through the original shared clock."""
        self._require_ready()
        self._router.advance_time(self._inputs())
        now = self._clock.monotonic_time()
        assert self._content is not None
        try:
            self._playback.advance(min(max(0.0, now - self._last_tick), 1.0))
            self._content.update()
        except StorageError:
            if not self._save_pending:
                self._content.book.stop()
            raise
        finally:
            self._last_tick = now
        if self._storage_error is not None:
            raise self._storage_error
        self._spontaneous(now)
        self._commit()

    def save(self) -> None:
        """Persist current state; pending command replies use retry_save instead."""
        self._require_ready()
        self._save_pending = True
        self.retry_save()

    def retry_save(self) -> CareReply | None:
        """A storage failure retains one pending mutation and blocks new input."""
        self._require_owner()
        if not self._save_pending:
            return None
        outcome = self._pending_outcome
        revision = self._write()
        self._revision = revision
        self._save_pending = False
        self._pending_outcome = None
        self._storage_error = None
        return self._present(outcome) if outcome is not None else None

    def acknowledge_dialogue(self, receipt: str) -> bool:
        """Only presented dialogue can complete the core's social experience."""
        self._require_ready()
        completion = self._dialogue_receipts.get(receipt)
        if completion is None:
            return False
        self._router.complete_social(
            completion,
            arrangement_ready=True,
            inputs=self._inputs(),
        )
        del self._dialogue_receipts[receipt]
        self._playback.player.cancel()
        self._save_pending = True
        self.retry_save()
        return True

    def _wish_context(self, state: PetState | None = None) -> WishContext:
        return wish_context_for(
            self._state if state is None else state,
            online_social=self._settings.online_social,
            prepared_social=self._content.runtime.prepared_categories
            if self._content is not None
            else frozenset(),
        )

    def _write(self) -> SaveRevision:
        social = self._content.social.history if self._content else self._social
        horoscope = (
            self._content.horoscope.history if self._content else self._horoscope
        )
        return self._store.save(
            self._state,
            self._settings,
            expected_revision=self._revision,
            adaptive=self._adaptive.memory,
            social_history=social,
            horoscope=horoscope,
            world=self._world.snapshot(),
            object_memory=self._memory.export(now=self._clock.monotonic_time()),
        )

    def _commit(self) -> None:
        self._save_pending = True
        self.retry_save()

    def _persist_social(self) -> StorageError | None:
        try:
            self._commit()
        except StorageError as error:
            self._storage_error = error
            return error
        return None

    def _persist_reading(self) -> bool:
        # HoroscopeCoordinator rolls its provisional history and credit back.
        # A failed atomic reading write must not leave a pending rolled-back save.
        self._revision = self._write()
        return True

    def _social_completed(self, completion: SocialCompletion) -> None:
        if completion.sequence_id is not None:
            self._dialogue_receipts.pop(completion.sequence_id, None)
        self._router.complete_social(
            completion,
            arrangement_ready=True,
            inputs=self._inputs(),
        )

    def _cancel_conversation(self) -> None:
        if self._content is not None:
            self._content.suspend()
        self._playback.player.cancel()
        self._dialogue_receipts.clear()
        for item in self._world.snapshot().objects:
            if item.state == ObjectState.PET_HELD:
                self._items.put_down(item.instance_id, 0, item.revision)

    def _wake_from_clicks(self) -> None:
        outcome = self._router.dispatch(
            CareCommand("sleep", wake_from_clicks=True),
            inputs=self._inputs(),
        )
        self._playback.speak(outcome.reaction)

    def contact(self) -> None:
        self._require_ready()
        self._contact.click("left")
        self._commit()

    def _spontaneous(self, now: float) -> None:
        if (
            not self._settings.spontaneous_talk
            or self._state.sleeping
            or self._games.game_id is not None
            or self._playback.player.active
            or now < self._next_comment
        ):
            return
        wish = wish_to_express(
            self._state.wishes,
            elapsed=self._state.lived_seconds,
            sleeping=False,
            friendship_level=self._state.friendship_level,
            mood=self._state.mood,
            context=self._wish_context(),
            definitions=WISH_CATALOG.definitions,
        )
        reaction = (
            self._mind.wish_reaction(wish)
            if wish
            else self._mind.select_spontaneous_reaction(
                self._state,
                context_at(self._clock.wall_time()),
                now,
            )
        )
        self._playback.speak(reaction)
        self._next_comment = now + self._mind.rng.uniform(60, 140)

    def world_snapshot(self) -> WorldSnapshot:
        self._require_owner()
        return self._world.snapshot()

    def place_item(self, definition_id: str, *, x: float = 0) -> WorldObjectSnapshot:
        self._require_ready()
        if definition_id not in {
            d.definition_id for d in self._world.snapshot().definitions
        }:
            raise ValueError("Unknown item definition")
        self._router.advance_time(self._inputs())
        item = self._world.place_resting(definition_id, x, ObjectFootprint(0, 0))
        self._commit()
        return item

    def offer_item(self, instance_id: str, *, revision: int) -> bool:
        self._require_ready()
        if self._games.game_id is not None:
            return False
        accepted = self._items.offer(instance_id, revision)
        self._commit()
        return accepted

    def complete_item_inspection(self, instance_id: str) -> None:
        self._require_ready()
        self._router.advance_time(self._inputs())
        self._items.inspected(instance_id)
        self._commit()

    def consume_item(self, instance_id: str, *, interaction_id: str) -> bool:
        self._require_ready()
        if not isinstance(interaction_id, str) or not 1 <= len(interaction_id) <= 128:
            raise ValueError("Consumption requires a bounded interaction identity")
        outcome = self._items.consume(instance_id, interaction_id)
        self._pending_outcome = outcome.care
        self._commit()
        return outcome.accepted

    def put_down_item(
        self,
        instance_id: str,
        *,
        revision: int,
        x: float = 0,
    ) -> None:
        self._require_ready()
        self._items.put_down(instance_id, x, revision)
        self._commit()

    def open_game(self, game_id: str) -> bool:
        self._require_ready()
        GameId(game_id)  # Reject unknown games before changing any state.
        result = self._router.dispatch(CareCommand("play"), inputs=self._inputs())
        if result.result.effect == CareEffect.PLAY_TIRED:
            self._playback.speak(result.reaction)
            self._commit()
            return False
        self._cancel_conversation()
        self._games.open(game_id)
        self._commit()
        return True

    def game_action(self, action: str, value: Any = None) -> None:
        self._require_ready()
        self._games.action(action, value)
        self._commit()

    def close_game(self) -> None:
        self._require_ready()
        self._games.close()
        self._commit()

    def game_snapshot(self) -> dict[str, Any] | None:
        self._require_owner()
        return self._games.snapshot()

    def speech_snapshot(self) -> SpeechSnapshot:
        self._require_owner()
        return self._playback.snapshot()

    def settings_snapshot(self) -> dict[str, Any]:
        self._require_owner()
        return dict(self._settings.to_dict())

    def social_snapshot(self) -> tuple[str, PreparedSocialContent | None]:
        self._require_owner()
        assert self._content is not None
        return self._content.runtime.snapshot()

    def horoscope_snapshot(self) -> HoroscopeHistory:
        self._require_owner()
        assert self._content is not None
        return self._content.horoscope.history

    def acknowledge_speech(self, text_id: int) -> None:
        self._require_ready()
        if type(text_id) is not int:
            raise ValueError("Speech identity must be an integer")
        self._playback.acknowledge(text_id)
        self._commit()

    def next_speech(self) -> None:
        self._require_ready()
        self._playback.next_text()
        self._commit()

    def select_social(self, category: str) -> None:
        self._require_ready()
        if category not in ("single", "twopart", "fact"):
            raise ValueError("Unknown social category")
        self._cancel_conversation()
        assert self._content is not None
        self._content.select(category)
        if self._storage_error is not None:
            raise self._storage_error
        self._commit()

    def read_horoscope(self) -> bool:
        self._require_ready()
        if self._state.sleeping or self._games.game_id is not None:
            return False
        self._cancel_conversation()
        assert self._content is not None
        accepted = self._content.read()
        return accepted

    def update_settings(self, **changes: Any) -> None:
        self._require_ready()
        boolean = {"online_social", "auto_routine", "spontaneous_talk", "auto_walk"}
        if set(changes) - (boolean | {"zodiac_sign"}):
            raise ValueError("Unsupported backend setting")
        if any(
            type(value) is not bool for key, value in changes.items() if key in boolean
        ):
            raise ValueError("Behavior settings must be booleans")
        from ..pet.horoscope import ZODIAC_SIGNS

        sign = changes.get("zodiac_sign")
        if sign is not None and sign not in ZODIAC_SIGNS:
            raise ValueError("Unknown zodiac sign")
        self._router.advance_time(self._inputs())
        for key, value in changes.items():
            setattr(self._settings, key, value)
        # Persist consent before allowing any provider job to start.
        self._commit()
        assert self._content is not None
        self._content.activate()
        if self._storage_error is not None:
            raise self._storage_error

    def set_wish_pinned(self, instance_id: int, pinned: bool) -> None:
        self._require_ready()
        if type(instance_id) is not int or type(pinned) is not bool:
            raise ValueError("Invalid wish pin request")
        self._router.set_wish_pinned(instance_id, pinned, inputs=self._inputs())
        self._commit()

    def dismiss_wish(self, instance_id: int) -> None:
        self._require_ready()
        if type(instance_id) is not int:
            raise ValueError("Wish identity must be an integer")
        self._router.dismiss_wish(instance_id, inputs=self._inputs())
        self._commit()

    def forecast(self, *, hours: int = 24) -> tuple[ForecastMessage, ...]:
        self._require_owner()
        return WishForecastService().plan(
            self._state,
            self._world,
            self._memory,
            self._inputs(),
            self._wish_context,
            hours=hours,
        )

    def suspend(self) -> None:
        self._require_owner()
        if self._save_pending:
            raise PendingSaveError("Retry the pending save before suspending")
        if self._suspended:
            return
        self._require_ready()
        self.tick()
        self._cancel_conversation()
        self._games.close()
        for item in self._world.snapshot().objects:
            if item.state == ObjectState.PET_HELD:
                self._items.put_down(item.instance_id, 0, item.revision)
        self._playback.suspend()
        self._suspended = True
        self._commit()

    def resume(self) -> None:
        self._require_owner()
        if self._save_pending:
            raise PendingSaveError("Retry the pending save before resuming")
        if self._closed:
            raise RuntimeError("Cat session is closed")
        if not self._suspended:
            return
        inputs = self._inputs()
        anchor = self._time.capture_checkpoint()
        try:
            elapsed = self._time.consume(wall_time=inputs.wall_time)
            self._progression.advance(self._state, inputs, elapsed, reconstruct=True)
        except Exception:
            self._time.restore_checkpoint(anchor)
            raise
        self._last_tick = self._clock.monotonic_time()
        self._suspended = False
        self._commit()

    def close(self) -> None:
        self._require_owner()
        if self._closed:
            return
        if self._save_pending:
            raise PendingSaveError("Retry the pending save before closing")
        self.suspend()
        assert self._content is not None
        self._content.close()
        self._router.close()
        self._closed = True

    def _present(self, outcome: CareOutcome) -> CareReply:
        result, reaction = outcome.result, outcome.reaction
        text = reaction.text if reaction is not None else format_care_response(result)
        intent: CatIntent | None = None
        if self._state.sleeping:
            intent = CatIntent.SLEEP
        elif result.affection_accepted:
            intent = CatIntent.PETTING
        elif result.effect in (CareEffect.SLEEP_ENDED, CareEffect.CONVERSATION):
            intent = CatIntent.IDLE
        completion = reaction.completed_social if reaction is not None else None
        receipt = completion.sequence_id if completion is not None else None
        if reaction is not None:
            self._playback.speak(reaction)
        self._dialogue_receipts.clear()
        if receipt is not None and completion is not None:
            self._dialogue_receipts[receipt] = completion
        return CareReply(
            result,
            self.snapshot(),
            text,
            self._profile.animations.resolve(intent) if intent is not None else None,
            reaction.beats if reaction is not None else (),
            receipt,
        )
