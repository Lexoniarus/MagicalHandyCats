"""Compose one cat session without a renderer, background process or Aiko assets."""

from __future__ import annotations

import random
from pathlib import Path
from threading import get_ident

from ..application.active_time import ActiveSessionClock, SessionInputs
from ..application.commands import CareCommand
from ..application.controller import CareController, CareOutcome
from ..application.read_snapshot import snapshot_pet
from ..application.router import ApplicationRouter
from ..application.session import PetSessionRestorer
from ..application.session_time import SessionTimeProgression
from ..character.animation import CatIntent
from ..character.profile import CatProfile
from ..infrastructure.sqlite.store import SqliteStateStore
from ..pet.care_result import CareEffect
from ..pet.interaction_events import SocialCompletion
from ..pet.mind.object_memory import ObjectMemory
from ..presentation.care_text import format_care_response
from ..world.state import WorldState
from .clock import SessionClock, SystemClock
from .contracts import CareReply, CatSnapshot, PendingSaveError


class CatSession:
    """Own composition and persistence; existing owners retain all domain rules.

    The initial host exposes petting, dialogue and manual sleep. Feeding and game
    presentation await their explicit cat interaction designs. Their core rules
    remain available in the retained packages.
    """

    def __init__(
        self, store: SqliteStateStore, profile: CatProfile, clock: SessionClock,
        *, rng: random.Random,
    ) -> None:
        self._owner_thread = get_ident()
        self._store, self._profile, self._clock = store, profile, clock
        self._time = ActiveSessionClock(
            clock.elapsed_time, wall_time=clock.wall_time,
        )
        restored = PetSessionRestorer(
            store, wall_time=clock.wall_time, clock=self._time,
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
            if restored.world is not None else None
        )
        if self._world is not None and restored.world is not None:
            self._world.restore_snapshot(restored.world)
        self._memory = ObjectMemory(restored.object_memory)
        progression = (
            SessionTimeProgression(self._world, self._memory)
            if self._world is not None else None
        )
        self._mind = profile.create_mind(
            started_at=clock.monotonic_time(), rng=rng,
        )
        self._router = ApplicationRouter(CareController(
            self._state, self._mind, self._adaptive, clock=self._time,
            progression=progression,
        ))
        self._save_pending = False
        self._pending_outcome: CareOutcome | None = None
        self._dialogue_receipts: dict[str, SocialCompletion] = {}

    @classmethod
    def open(
        cls, path: Path, *, clock: SessionClock | None = None,
        profile: CatProfile | None = None, rng: random.Random | None = None,
    ) -> CatSession:
        """Use only the explicit destination; never discover a personal Aiko save."""
        return cls(
            SqliteStateStore(path), profile or CatProfile.load(),
            clock or SystemClock(), rng=rng or random.Random(),
        )

    def _require_owner(self) -> None:
        if get_ident() != self._owner_thread:
            raise RuntimeError("Cat session operations require the owner thread")

    def _require_ready(self) -> None:
        self._require_owner()
        if self._save_pending:
            raise PendingSaveError("Retry the pending save before another action")

    def _inputs(self) -> SessionInputs:
        return SessionInputs(
            self._clock.wall_time(), self._clock.monotonic_time(),
            self._settings.auto_routine, None, False, False, None,
            sleep_context=self._adaptive.sleep_context(),
        )

    def snapshot(self) -> CatSnapshot:
        """Read detached values; reading does not advance time or write a save."""
        self._require_owner()
        return CatSnapshot(
            snapshot_pet(self._state), self._revision.value, self._save_pending,
        )

    def perform_care(self, action: str) -> CareReply:
        self._require_ready()
        if action not in ("pet", "talk", "sleep"):
            raise ValueError("This care action needs a defined cat interaction")
        outcome = self._router.dispatch(
            CareCommand.from_action(action), inputs=self._inputs(),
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
        self._save_pending = True
        self.retry_save()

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
        world = self._world.snapshot() if self._world is not None else None
        revision = self._store.save(
            self._state, self._settings, expected_revision=self._revision,
            adaptive=self._adaptive.memory, social_history=self._social,
            horoscope=self._horoscope, world=world,
            object_memory=(
                self._memory.export(now=self._clock.monotonic_time())
                if world is not None else None
            ),
        )
        self._revision = revision
        self._save_pending = False
        self._pending_outcome = None
        return self._present(outcome) if outcome is not None else None

    def acknowledge_dialogue(self, receipt: str) -> bool:
        """Only presented dialogue can complete the core's social experience."""
        self._require_ready()
        completion = self._dialogue_receipts.get(receipt)
        if completion is None:
            return False
        self._router.complete_social(
            completion, arrangement_ready=True, inputs=self._inputs(),
        )
        del self._dialogue_receipts[receipt]
        self._save_pending = True
        self.retry_save()
        return True

    def _present(self, outcome: CareOutcome) -> CareReply:
        result, reaction = outcome.result, outcome.reaction
        text = (
            reaction.text if reaction is not None else format_care_response(result)
        )
        intent: CatIntent | None = None
        if self._state.sleeping:
            intent = CatIntent.SLEEP
        elif result.affection_accepted:
            intent = CatIntent.PETTING
        elif result.effect in (CareEffect.SLEEP_ENDED, CareEffect.CONVERSATION):
            intent = CatIntent.IDLE
        completion = reaction.completed_social if reaction is not None else None
        receipt = completion.sequence_id if completion is not None else None
        if receipt is not None and completion is not None:
            self._dialogue_receipts[receipt] = completion
        return CareReply(
            result, self.snapshot(), text,
            self._profile.animations.resolve(intent) if intent is not None else None,
            reaction.beats if reaction is not None else (),
            receipt,
        )
