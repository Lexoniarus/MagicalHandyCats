"""Compose one cat session without a renderer, background process or Aiko assets."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import replace
from pathlib import Path
from threading import get_ident
from typing import Any
from uuid import uuid4

from ..application.active_time import ActiveSessionClock, SessionInputs
from ..application.care_requests import choose_care_request
from ..application.cat_behavior import CatBehavior
from ..application.cat_context import CatContext, RoomContext, restore_cat_id
from ..application.cat_stations import CatStationCoordinator
from ..application.commands import CareCommand
from ..application.contact import (
    ContactCoordinator,
    ContactPorts,
    acknowledge_interaction_text,
)
from ..application.controller import CareController, CareOutcome
from ..application.deferred_contact import (
    ContactIntent,
    ContactIntentPorts,
    DeferredContactCoordinator,
)
from ..application.game_experience import GameExperienceCoordinator
from ..application.horoscope_models import HoroscopeHistory, SkyCalculator
from ..application.read_snapshot import snapshot_pet
from ..application.room_contracts import json_value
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
from ..infrastructure.horoscope_codec import encode_horoscope
from ..infrastructure.social_api import HttpSocialContentWorker
from ..infrastructure.sqlite.store import SqliteStateStore
from ..infrastructure.world_catalog import build_domain_definitions
from ..interaction.games.session import GameSessionCoordinator
from ..interaction.room_playback import InteractionPlayback, SpeechSnapshot
from ..pet.animation.idle_emote import choose_idle_emote
from ..pet.balance import BALANCE
from ..pet.care_result import CareEffect
from ..pet.content import GERMAN_TEXT
from ..pet.food import FoodId
from ..pet.food_catalog import DEFAULT_CATALOG
from ..pet.interaction_events import SocialCompletion
from ..pet.mind.catalog import render_wish_text
from ..pet.mind.object_memory import ObjectMemory
from ..pet.mind.reaction_sequence import Cue
from ..pet.routine import context_at
from ..pet.state import PetState
from ..pet.wish_catalog import WISH_CATALOG
from ..pet.wishes import WishContext, wish_to_express
from ..presentation.care_text import format_care_response
from ..presentation.object_feedback import format_object_feedback
from ..world.contracts import (
    ObjectFootprint,
    ObjectState,
    WorldObjectSnapshot,
    WorldSnapshot,
    WorldSurface,
)
from ..world.portrait import PortraitPoint
from ..world.portrait_navigation import floor_point_clear
from ..world.state import WorldState
from .autonomy import CatBehaviorCoordinator
from .cat_activity import CatActivityCoordinator
from .clock import SessionClock, SystemClock
from .content import CatContent
from .contracts import CareReply, CatSnapshot, PendingSaveError, UncertainOperationError
from .items import CatItems
from .offline_portrait import OfflinePortraitAccess, PreparedPortraitReader
from .portrait_items import PortraitItems
from .portrait_session import PortraitSession
from .room_commands import ObjectCommandHandler, RoomCommandHandler, parse_room_command
from .toy_use import ToyUseExecutor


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
        self._runtime = store.load_runtime()
        self._actor_id = restore_cat_id(self._runtime.get("actor_id"))
        self._presentation_generation = uuid4().hex
        self._behavior = CatBehavior.restore(self._runtime.get("behavior", {}), 0)
        saved_spatial = self._runtime.setdefault("spatial", {})
        offline_access = self._offline_access = OfflinePortraitAccess(
            saved_spatial, self._runtime.setdefault("items", {})
        )
        self._operation: dict[str, Any] | None = None
        self._executing_operation = False
        self._operation_dirty = False
        self._operation_uncertain = False
        self._operation_before = ""
        self._operation_result_before = "null"
        self._journal: list[dict[str, Any]] = self._runtime.get("journal", [])
        self._last_result: Any = self._restored_result(self._runtime.get("last_result"))
        self._forecast_rows: list[Any] = []
        self._care_pose: tuple[str, float] | None = None
        self._item_consumption_id: str | None = None
        self._time = ActiveSessionClock(
            clock.elapsed_time,
            wall_time=clock.wall_time,
        )
        restored = PetSessionRestorer(
            PreparedPortraitReader(store, offline_access),
            wall_time=clock.wall_time,
            clock=self._time,
            wish_context=lambda state, settings: wish_context_for(
                state,
                online_social=settings.online_social,
            ),
            behavior=self._behavior,
            routine_factory=lambda memory: RoomRoutine(
                memory,
                last_input_elapsed=float(
                    self._runtime.get("behavior", {}).get("last_input", 0)
                ),
            ),
            station_accessible=offline_access.accessible,
            station_travel_seconds=offline_access.travel,
            station_arrive=offline_access.arrive,
        ).restore()
        self._state, self._settings = restored.state, restored.settings
        self._behavior.initialize_attention_clocks(
            self._runtime.get("behavior", {}), self._state.lived_seconds
        )
        self._adaptive, self._revision = restored.adaptive, restored.revision
        self._social, self._horoscope = restored.social_history, restored.horoscope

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
        self._spatial = PortraitSession(
            self._world, self._station_effect, saved_spatial
        )
        self._stations = CatStationCoordinator(
            self._state,
            restored.stations,
            accessible=self._spatial.accessible,
            travel_seconds=lambda station: offline_access.travel(
                self._state, self._world, station
            ),
            arrive=lambda station: offline_access.arrive(
                self._state, self._world, station
            ),
        )
        if (
            self._spatial.episode is not None
            and self._spatial.episode.action == "physical_play"
        ):
            self._spatial.cancel()
        if (
            self._spatial.episode is not None
            and self._spatial.episode.action == "physical_play"
        ):
            self._spatial.cancel()
        self._progression = RoomTimeProgression(
            SessionTimeProgression(
                self._world,
                self._memory,
                stations=self._stations,
                behavior=self._behavior,
            ),
            self._wish_context,
        )
        progression = self._progression
        self._mind = profile.create_mind(
            started_at=clock.monotonic_time(),
            rng=rng,
        )
        self.cat = CatContext(
            self._actor_id, self._state, self._mind, self._memory, self._behavior
        )
        self.room = RoomContext(self._world, self._stations)
        self._toy = ToyUseExecutor(
            self._world, self._state, self._spatial, self._stations,
            saved=self._runtime.get("toy"),
            memory=self._memory, now=clock.monotonic_time,
        )
        self._activity = CatActivityCoordinator(
            self.cat, self.room, self._spatial, saved=self._runtime.get("activity")
        )
        self._toy.react = self._body_reaction
        self._toy.body_busy = lambda: self._activity.episode is not None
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
            mark_spoken=self._mark_spoken,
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
                interrupt_walk=self._interrupt_contact,
                show_toolbar=lambda: None,
                game_open=lambda: self._games.game_id is not None
                and not self._games.care_pause,
                cancel_followup=lambda: self._playback.player.cancel(),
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
        self._portrait_items = PortraitItems(
            self._world,
            self._items,
            self._state,
            self._memory,
            self._spatial,
            inputs=self._inputs,
            saved=self._runtime.get("items"),
            toy=self._toy,
            busy=lambda: (
                self._games.game_id is not None and not self._games.care_pause
            )
            or self._behavior.presentation_paused
            or (
                self._spatial.episode is not None
                and self._spatial.episode.action != "call"
            ),
        )
        self._room_commands = RoomCommandHandler(
            self.cat, self.room, self._spatial,
            ObjectCommandHandler(self._portrait_items), self._toy,
            game_active=lambda: self._games.game_id is not None,
        )
        self._autonomy = CatBehaviorCoordinator(
            self.cat, self.room, settings=self._settings, spatial=self._spatial,
            items=self._portrait_items, games=self._games, playback=self._playback,
            floor_point=self._book_floor_point,
            activity=self._activity,
        )
        self._deferred_contact = DeferredContactCoordinator(ContactIntentPorts(
            supported_idle=self._contact_supported_idle,
            sleeping=lambda: self._state.sleeping,
            critical_care=self._contact_care_priority,
            visible=lambda: not self._behavior.presentation_paused,
            prepare_stop=self._prepare_contact_stop,
            deliver=self._deliver_contact,
        ))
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
            and (self._games.game_id is None or self._games.care_pause)
            and not self._suspended,
            place_book=self._place_read_book,
            settle_book=self._settle_read_book,
        )
        saved_game = self._runtime.get("game")
        if saved_game is not None:
            self._games.restore_checkpoint(saved_game)

            if self._runtime.get("care_pause"):
                self._games.pause_for_care()
        self._playback.can_express = lambda: True
        content = self._content
        self._portrait_items.awareness.readable = lambda book: (
            content.horoscope.availability(book) in ("ready", "resume", "replay")
        )
        self._portrait_items.interaction.can_read = lambda book, _personal: (
            not self._state.sleeping
            and (self._games.game_id is None or self._games.care_pause)
            and content.horoscope.availability(book) in ("ready", "resume", "replay")
        )
        self._portrait_items.interaction.read_book = content.book.start
        self._portrait_items.interaction.cancel_reading = content.book.stop
        self._portrait_items.interaction.book_put_down = self._put_down_read_book

    def _put_down_read_book(self, instance_id: str) -> None:
        assert self._content is not None
        self._settle_read_book(instance_id)
        self._content.horoscope.put_down(instance_id)

    def _book_floor_point(self, instance_id: str | None = None) -> PortraitPoint:
        geometry = self._spatial.geometry
        obstacles = tuple(
            box for box in self._spatial.obstacles() if box.id != instance_id
        )
        room = self._world.snapshot().room
        assert room is not None
        item = self._world.get(instance_id) if instance_id else None
        candidates = []
        if item is not None and item.position is not None:
            candidates.append(
                PortraitPoint(item.position.x, room.depth_for(item.instance_id))
            )
        candidates.extend(
            support.point
            for support in geometry.supports
            if support.point.elevation == 0
        )
        candidates.extend(
            PortraitPoint(x, depth)
            for depth in range(30, 125, 10)
            for x in range(20, 165, 10)
        )
        target = next(
            (
                point
                for point in candidates
                if floor_point_clear(geometry, point, obstacles)
                and self._portrait_items.can_place(
                    point.x, point.depth, exclude=instance_id
                )
            ),
            None,
        )
        if target is None:
            raise ValueError("Im Raum ist keine freie Ablage für das Buch.")
        return target

    def _place_read_book(self) -> WorldObjectSnapshot:
        point = self._book_floor_point()
        return self._portrait_items.place("horoscope_book", point.x, point.depth)

    def _settle_read_book(self, instance_id: str) -> None:
        item = self._world.get(instance_id)
        if item.state not in (ObjectState.RESTING, ObjectState.PET_HELD):
            return
        point = self._book_floor_point(instance_id)
        room = self._world.snapshot().room
        assert room is not None
        if item.state == ObjectState.PET_HELD:
            self._portrait_items.put_down(
                instance_id, item.revision, point.x, point.depth
            )
        elif item.position is not None and (
            item.position.x != point.x or room.depth_for(instance_id) != point.depth
        ):
            self._portrait_items.move(instance_id, item.revision, point.x, point.depth)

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
        if self._operation_uncertain:
            raise UncertainOperationError(
                "Bitte den gespeicherten Stand neu laden; "
                "diese Aktion ist nicht sicher abgeschlossen."
            )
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
            sleep_context=replace(
                self._adaptive.sleep_context(),
                last_input_elapsed=self._behavior.last_input,
                blocked=not self._state.sleeping,
            ),
        )

    def snapshot(self) -> CatSnapshot:
        """Read detached values; reading does not advance time or write a save."""
        self._require_owner()
        return CatSnapshot(
            snapshot_pet(self._state, wish_context=self._wish_context()),
            self._revision.value,
            self._save_pending,
        )

    def _runtime_checkpoint(self) -> dict[str, Any]:
        remaining = self._mind.care_quiet_remaining(self._clock.monotonic_time())
        if remaining > 0:
            self._behavior.care_quiet_until = max(
                self._behavior.care_quiet_until, self._state.lived_seconds + remaining
            )
        if self._operation is not None:
            result = self._operation.get("result")
            if self._pending_outcome is not None:
                outcome = self._pending_outcome
                result = {
                    "care": json_value(outcome.result),
                    "text": outcome.reaction.text
                    if outcome.reaction
                    else format_care_response(outcome.result),
                }
            self._operation["result"] = result
            self._operation["revision"] = self._revision.value + 1
        return {
            "version": 1,
            "actor_id": self._actor_id,
            "spatial": self._spatial.export(),
            "game": self._games.export_checkpoint(),
            "behavior": self._behavior.export(),
            "care_pause": self._games.care_pause,
            "journal": self._journal,
            "last_result": json_value(self._last_result),
            "items": self._portrait_items.export(),
            "toy": self._toy.export(),
            "activity": self._activity.export(),
        }

    def begin_operation(
        self, key: str, digest: str, name: str, *, retained: bool = True
    ) -> dict[str, Any] | None:
        self._require_owner()
        if self._operation_uncertain:
            raise UncertainOperationError("Bitte den gespeicherten Stand neu laden.")
        if self._save_pending:
            raise PendingSaveError("Retry the retained write before another operation")
        self._operation_before = self._mutation_fingerprint()
        self._operation_result_before = json.dumps(
            json_value(self._last_result), sort_keys=True
        )
        for record in self._journal:
            if record["key"] == key:
                if record["hash"] != digest:
                    raise ValueError(
                        "Aktionskennung wurde mit anderen Daten wiederverwendet."
                    )
                return dict(record)
        if self._save_pending:
            raise PendingSaveError("Retry the retained write before another operation")
        self._operation = {
            "key": key,
            "retained": retained,
            "hash": digest,
            "name": name,
            "phase": "pending",
            "result": None,
            "revision": self._revision.value,
        }
        self._executing_operation = True
        self._operation_dirty = False
        if retained:
            self._journal.append(self._operation)
            self._journal = self._journal[-256:]
        return None

    def finish_operation(self, result: Any) -> Any:
        if self._operation is None:
            return self._browser_result(result)
        self._executing_operation = False
        selected_result = self._browser_result(result)
        if (
            selected_result is None
            and json.dumps(json_value(self._last_result), sort_keys=True)
            != self._operation_result_before
        ):
            selected_result = self._last_result
        if isinstance(selected_result, dict):
            selected_result = {
                **selected_result,
                "event_id": selected_result.get("event_id") or uuid4().hex,
            }
        if selected_result is not None:
            self._last_result = selected_result
        self._operation.update(phase="complete", result=selected_result)
        self._commit()
        self._operation = None
        self._operation_dirty = False
        return selected_result

    @staticmethod
    def _browser_result(result: Any) -> Any:
        if isinstance(result, CareReply):
            return {
                "kind": "care",
                "care": json_value(result.result),
                "text": result.text,
                "dialogue_receipt": result.dialogue_receipt,
                "dialogue": json_value(result.dialogue),
            }
        return json_value(result)

    @staticmethod
    def _restored_result(value: Any) -> Any:
        """Restore bounded detached feedback, never a live callback or new event."""
        try:
            encoded = json.dumps(json_value(value), allow_nan=False)
            if len(encoded) > 65536:
                return None
            if isinstance(value, dict) and (
                not isinstance(value.get("event_id"), str)
                or not 1 <= len(value["event_id"]) <= 128
            ):
                return None
            return json.loads(encoded)
        except (TypeError, ValueError, OverflowError, RecursionError):
            return None

    def abandon_operation(self) -> None:
        if (
            self._operation is not None
            and not self._save_pending
            and not self._operation_uncertain
        ):
            self._journal = [row for row in self._journal if row is not self._operation]
            self._operation = None
            self._executing_operation = False
            self._operation_dirty = False

    def operation_record(self, key: str) -> dict[str, Any] | None:
        return next((dict(row) for row in self._journal if row["key"] == key), None)

    def _mutation_fingerprint(self) -> str:
        """Compare owning checkpoints, never infer rollback from exception class."""
        values = {
            "pet": json_value(self._state.capture_checkpoint()),
            "world": json_value(self._world.snapshot()),
            "settings": self.settings_snapshot(),
            "stations": json_value(self._stations.snapshot()),
            "spatial": self._spatial.export(),
            "items": self._portrait_items.export(),
            "game": self._games.export_checkpoint(),
            "behavior": self._behavior.export(),
            "care_pause": self._games.care_pause,
            "adaptive": json_value(self._adaptive.memory),
            "toy": self._toy.export(),
            "activity": self._activity.export(),
            "social": json_value(self._content.social.history)
            if self._content
            else None,
            "horoscope": encode_horoscope(self._content.horoscope.history)
            if self._content
            else None,
        }
        return hashlib.sha256(
            json.dumps(values, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()

    def fail_operation(self) -> str:
        """Reject only proven unchanged execution; unexpected changes stay blocked."""
        if self._operation_uncertain:
            return "uncertain"
        if self._operation is None:
            return "rejected"
        if (
            not self._operation_dirty
            and self._mutation_fingerprint() == self._operation_before
        ):
            self.abandon_operation()
            return "rejected"
        self._executing_operation = False
        self._operation_uncertain = True
        return "uncertain"

    def retry_operation(self) -> Any:
        """Write the captured complete result once; never rerun its command."""
        if self._operation_uncertain:
            raise UncertainOperationError("Bitte den gespeicherten Stand neu laden.")
        operation = self._operation
        reply = self.retry_save()
        if operation is not None:
            result = operation.get("result")
            self._operation = None
            self._operation_dirty = False
            return result
        return json_value(reply) if reply is not None else self._last_result

    def execute_browser(self, name: str, args: dict[str, Any]) -> Any:
        """Finite command application; neither names nor payloads evaluate code."""
        result: Any

        command = parse_room_command(name, args)
        if command is not None:
            self._require_ready()
            result = self._room_commands.execute(command)
            if name in ("call", "station_cancel", "play_start", "room_variant"):
                self._deferred_contact.cancel()
            self._commit()
            return result

        if name == "frontend_activity":
            self._router.advance_time(self._inputs())
            if args["kind"] == "input":
                self._behavior.input(self._state.lived_seconds)

            elif args["kind"] == "presentation_resume":
                self._behavior.presentation_paused = False
                self._spatial.presentation_visibility(True)
            else:
                self._deferred_contact.cancel()
                self._behavior.presentation_paused = True
                self._spatial.presentation_visibility(False)
                self._portrait_items.suspend()
                self._activity.interrupt()
                if (
                    self._spatial.episode is not None
                    and self._spatial.episode.action == "physical_play"
                ):
                    self._spatial.cancel()

            self._commit()

            return None

        if name == "game_resume":
            return self.resume_game()
        if name == "snapshot":
            return None
        if name == "forecast":
            self._forecast_rows = json_value(
                self.forecast(hours=int(args.get("hours", 24)))
            )
            return self._forecast_rows
        if name == "care":
            action = str(args["action"])
            if action == "talk" and (
                not self._contact_supported_idle() or self._behavior.presentation_paused
            ):
                self._require_ready()
                self._behavior.input(self._state.lived_seconds)
                self._deferred_contact.request("talk", self._state.lived_seconds)
                self._commit()
                return {
                    "queued": True,
                    "text": "Pochi wartet, bis der Raum wieder sichtbar ist."
                    if self._behavior.presentation_paused
                    else "Pochi kommt erst sicher zur Ruhe.",
                }
            self._deferred_contact.cancel()
            if action == "sleep" and self._state.sleeping:
                return self.perform_care("sleep")
            if action in ("feed", "sleep", "groom"):
                station = {
                    "feed": "food_bowl",
                    "sleep": "rest_bed",
                    "groom": "care_contact",
                }[action]
                return self.station_start({**args, "station_id": station})
            if action in ("drink", "water"):
                return self.station_start({
                    **args,
                    "action": "drink",
                    "station_id": "water_bowl",
                })
            if action == "pet" and self._spatial.elevation:
                return self.station_start({**args, "station_id": "care_contact"})
            return self.perform_care(action, food_id=args.get("food_id"))
        if name == "station_start":
            return self.station_start(args)
        if name == "item_consume":
            self.consume_item(str(args["instance_id"]),
                              interaction_id=str(args["interaction_id"]))
            return self._last_result
        if name == "game_open":
            if self._state.sleeping:
                raise ValueError("Bitte die Katze zuerst aufwecken.")
            if self._spatial.episode is not None:
                raise ValueError("Bitte den aktuellen Ablauf zuerst beenden.")
            return self.open_game(str(args["game_id"]))
        if name == "game_action":
            episode = args.get("episode_id")
            current = self.game_snapshot()
            if episode is not None and (
                current is None or current["episode_id"] != episode
            ):
                raise ValueError("Diese Spielaktion gehört zu einer älteren Partie.")
            return self.game_action(str(args["action"]), args.get("value"))
        if name == "game_wake":
            return self.wake_for_game(str(args["episode_id"]))
        if name == "game_close":
            current = self.game_snapshot()
            if current is None or args["episode_id"] != current["episode_id"]:
                raise ValueError("Diese Spielaktion gehört zu einer älteren Partie.")
            return self.close_game()
        if name == "speech_ack":
            cue = self._playback.cue(self._actor_id, self._presentation_generation)
            if any(key in args for key in ("cue_id", "actor_id", "generation")):
                if cue is None or any(
                    args.get(key) != cue[field]
                    for key, field in (("cue_id", "id"), ("actor_id", "actor_id"),
                                       ("generation", "generation"))
                ):
                    return False
            return self.acknowledge_speech(int(args.get("text_id", args.get("id", 0))))
        if name == "speech_next":
            if args["after_speech_id"] != self.speech_snapshot().id:
                raise ValueError("Dieser Text ist nicht mehr aktuell.")
            return self.next_speech()
        if name == "dialogue_ack":
            return self.acknowledge_dialogue(str(args["receipt"]))
        if name == "wish_pin":
            return self.set_wish_pinned(int(args["instance_id"]), args["pinned"])
        if name == "wish_dismiss":
            return self.dismiss_wish(int(args["instance_id"]))
        if name == "settings":
            return self.update_settings(**args)
        if name == "social":
            return self.select_social(str(args["category"]))
        if name == "horoscope":
            return self.read_horoscope()
        if name == "contact":
            return self.contact()
        if name == "tick":
            return self.tick()
        if name == "suspend":
            return self.suspend()
        if name == "resume":
            return self.resume()
        if name == "save":
            return self.save()
        if name == "close":
            return self.close()
        raise ValueError("Unbekannte Katzen-Aktion.")

    def configure_presentation(self) -> None:
        """Activate foreground receipts only at the browser adapter boundary."""
        self._spatial.configure_presentation(self._presentation_generation)

    def _body_reaction(self, purpose: str) -> bool:
        profiles = {
            "notice_moving_toy": ("surprised",),
            "play_anticipation": ("excited",),
            "missed_toy_catch": ("crying",),
            "play_brake": ("hurt",),
            "completed_play": ("dance",),
        }
        return self._activity.trigger(purpose, *profiles.get(purpose, ()))

    def _interrupt_contact(self) -> None:
        self._activity.interrupt()
        self._spatial.cancel()

        self._behavior.input(self._state.lived_seconds)

    def _contact_supported_idle(self) -> bool:
        spatial = self._spatial
        if not spatial.idle_ready or self._activity.active:
            return False
        if spatial.elevation == 0:
            # A completed floor station remains real walkable ground even when
            # its contact-pose whitelist contains only Happy or Attack.
            return floor_point_clear(spatial.geometry, spatial.point,
                                      spatial.obstacles())
        # Elevated coordinates still need a native-pose/clearance-admitted
        # support. A free floor point is never permission to stand in midair.
        resting = spatial.resting_support
        if resting is None:
            return False
        support = spatial.geometry.support(resting)
        return support.admitted and support.point == spatial.point

    def _contact_care_priority(self) -> bool:
        critical = BALANCE.number("cat_behavior", "critical_need")
        return (self._autonomy.nap_due() or any(
            getattr(self._state, need) <= critical
            for need in ("satiety", "hydration", "energy")
        ))

    def _prepare_contact_stop(self) -> None:
        self._activity.interrupt()
        if self._activity.box_phase == "idle":
            self._spatial.cancel()

    def _deliver_contact(self, intent: ContactIntent) -> None:
        if intent == "contact":
            self._contact.click("left")
        else:
            self.perform_care("talk")

    def _update_game_pause(self) -> None:
        readiness = self._behavior.readiness(self._state)

        if self._games.game_id is not None and not readiness["ready"]:
            newly_paused = not self._games.care_pause
            self._games.pause_for_care()
            if newly_paused:
                self._playback.comment(
                    " ".join(row["text"] for row in readiness["reasons"])
                    or "Pochi braucht eine Ruhepause.",
                    4500,
                )

    def resume_game(self) -> dict[str, Any]:
        self._require_ready()

        self._router.advance_time(self._inputs())

        readiness = self._behavior.readiness(self._state)

        accepted = (
            self._games.care_pause
            and readiness["ready"]
            and self._spatial.episode is None
            and not self._spatial.route
        )

        if accepted:
            self._games.resume_after_care()

        self._last_result = {
            "accepted": accepted,
            "text": (
                "Weiter geht's!"
                if accepted
                else " ".join(row["text"] for row in readiness["reasons"])
                or "Bitte den aktuellen Pflegeablauf zuerst abschließen."
            ),
        }

        self._commit()

        return dict(self._last_result)

    def _station_effect(self, action: str, args: dict[str, Any]) -> Any:
        result: Any

        if action == "auto_sleep":
            self._state.begin_cat_nap()

            return {"sleeping": True}
        if action == "cancel_play":
            self._stations.cancel_play()
            return None
        if action == "physical_play":
            stocks = self._stations.snapshot()
            if (
                self._state.sleeping
                or self._state.energy
                < BALANCE.number("stations", "play_minimum_energy")
                or self._state.lived_seconds < stocks.play_available_at
            ):
                self._last_result = {
                    "accepted": False,
                    "text": "Pochi braucht erst eine kleine Spielpause.",
                }
                return self._last_result
            self._spatial.facing = -1
            self._stations.start_play(
                args["activity"],
                joint=bool(args["joint"]),
                episode_id=str(args["episode_id"]),
            )
            self._stations.mark_play_contact(str(args["episode_id"]))

            self._behavior.last_play = str(args["activity"])
            return True
        if action == "play_unit":
            result = self._stations.complete_play_unit(
                str(args["episode_id"]),
                int(args["unit"]),
                visible=True,
            )
            self._last_result = json_value(result)
            return result
        if action in ("autofeed", "autodrink", "drink"):
            result = self._stations.consume_bowl(
                "food" if action == "autofeed" else "water",
                personal=action == "drink",
            )
            self._last_result = {
                "accepted": result is not None,
                "care": json_value(result),
                "text": format_care_response(result)
                if result is not None
                else "Im Moment ist keine Portion verfügbar "
                "oder Pochi hat gerade keinen Bedarf.",
            }
            return self._last_result
        if action == "sleep" and self._state.sleeping:
            return {"sleeping": True}
        reply = self.perform_care(action, food_id=args.get("food_id"))
        self._last_result = self._browser_result(reply)
        return reply

    def station_start(self, args: dict[str, Any]) -> str:
        self._require_ready()

        if self._games.game_id is not None and not self._games.care_pause:
            raise ValueError("Bitte zuerst das Spiel beenden.")
        if self._state.sleeping:
            raise ValueError("Bitte die Katze zuerst aufwecken.")
        station = str(args.get("station_id", "floor"))
        action = str(args.get("action", "chill"))
        if action not in ("chill", "feed", "drink", "sleep", "groom", "pet", "talk"):
            raise ValueError("Unbekannte Stationsaktion.")
        expected = {
            "feed": ("food_bowl", "food"),
            "drink": ("water_bowl", "water"),
            "groom": ("care_contact", "brush"),
            "pet": ("care_contact", "brush"),
            "talk": ("care_contact", "brush"),
        }
        if action in expected and station not in expected[action]:
            raise ValueError("Diese Pflegeaktion gehört an einen anderen Platz.")
        if (
            action == "feed"
            and args.get("food_id", DEFAULT_CATALOG.default_food_id)
            not in DEFAULT_CATALOG.menu_order
        ):
            raise ValueError("Bitte ein vorhandenes Katzenfutter wählen.")
        support_id = args.get("support_id") or self._spatial.station_support(station)
        support = self._spatial.geometry.support(support_id)
        if action in expected and support_id != self._spatial.station_support(station):
            raise ValueError("Die Aktion benötigt den Kontaktpunkt ihrer Station.")
        if action == "sleep" and "sleeping" not in support.poses:
            raise ValueError("Dieser Platz trägt keine sichere Schlafhaltung.")
        if action == "chill" and not set(support.poses) & {
            "idle",
            "chilling",
            "lying",
            "sleeping",
        }:
            raise ValueError("Dieser Platz ist kein sicherer Ruheplatz.")
        result = self._spatial.start(
            station, action, args, support=args.get("support_id")
        )
        self._commit()
        return result

    def public_projection(self) -> dict[str, Any]:
        """Only detached, filtered, player-facing reads cross the worker boundary."""
        pet = json_value(self.snapshot().pet)
        active = {wish.instance_id: wish for wish in self._state.wishes.active}
        for moodlet in pet["moodlets"]:
            identity = moodlet["definition_id"]
            moodlet["label"] = GERMAN_TEXT.format(f"moodlet.{identity}.label")
            moodlet["description"] = GERMAN_TEXT.format(
                f"moodlet.{identity}.description"
            )
        for wish in pet["wishes"]:
            actual = active.get(wish["instance_id"])
            wish["title"] = render_wish_text(actual, "label") if actual else "Wunsch"
            wish["text"] = render_wish_text(actual) if actual else ""
            wish["description"] = (
                render_wish_text(actual, "description") if actual else ""
            )
            wish["text"] = wish["title"]
            wish["restriction_text"] = {
                "sleeping": "Die Katze schläft gerade.",
                "unavailable": "Gerade nicht verfügbar.",
            }.get(wish.get("restriction"), "")
        world = self.world_snapshot()
        objects = json_value(world.objects)
        for item in objects:
            if item["position"] is not None:
                item["position"]["depth"] = (
                    world.room.depth_for(item["instance_id"]) if world.room else 50
                )
        catalog = []
        for definition in world.definitions:
            key = definition.definition_id
            if key not in (*DEFAULT_CATALOG.menu_order, "water", "horoscope_book"):
                continue
            row = json_value(definition)
            row["display_name"] = (
                DEFAULT_CATALOG.foods[key].display_name
                if key in DEFAULT_CATALOG.foods
                else "Wasser"
                if key == "water"
                else "Horoskopbuch"
            )
            catalog.append(row)
        social_status, prepared = self.social_snapshot()
        spatial = self._spatial.snapshot()
        clip, frame = "sleeping" if self._state.sleeping else "idle", None
        station = spatial["station"]
        motion = self._spatial.motion_snapshot()
        if spatial["moving"]:
            if motion is not None and motion.get("pose_locked"):
                clip, frame = motion["hold_pose"], motion.get("hold_frame", 4)
            elif motion is not None and motion["kind"] == "jump":
                if motion["phase"] == "prepare":
                    clip = motion["hold_pose"]
                    frame = 4 if clip == "dead_2" else None
                else:
                    clip, frame = "jump", motion["frame"]
            else:
                clip = "running"
        elif (
            spatial["phase"] == "active"
            and spatial["accepted"]
            and spatial["activity"] in ("feed", "drink", "autofeed", "autodrink")
        ):
            clip, frame = "happy", None
        elif (
            spatial["phase"] == "active"
            and spatial["accepted"]
            and spatial["activity"] == "groom"
        ):
            clip = "chilling"
        elif (
            spatial["phase"] == "reaction"
            and spatial["accepted"]
            and spatial["activity"] == "groom"
        ):
            clip = "tickle"
        elif (
            spatial["phase"] == "active"
            and spatial["accepted"]
            and spatial["activity"] == "physical_play"
        ):
            clip = "attack"
        elif self._spatial.support_id == "tree_play":
            clip, frame = "attack", 0
        elif self._spatial.support_id.startswith("tree_"):
            support = self._spatial.geometry.support(self._spatial.support_id)
            clip = "chilling" if "chilling" in support.poses else "dead_2"
            if clip == "dead_2":
                frame = 4
        elif self._playback.animation in (
            "tickle",
            "happy",
            "dance",
            "excited",
            "chilling",
            "surprised",
        ):
            clip = self._playback.animation
        stocks = self._stations.snapshot()
        item_presentation = self._portrait_items.presentation()
        feedback = item_presentation["feedback"]
        if feedback is not None:
            feedback["text"] = format_object_feedback(
                feedback["event"],
                feedback.get("identity"),
            )
        if (
            not spatial["moving"]
            and spatial["activity"] is None
            and item_presentation["phase"] != "idle"
        ):
            clip = (
                "chilling"
                if item_presentation["phase"] in ("inspect", "recognize")
                else "idle"
            )
        if (
            not spatial["moving"]
            and spatial["activity"] is None
            and self._care_pose
            and self._clock.monotonic_time() < self._care_pose[1]
        ):
            clip = self._care_pose[0]
        if not spatial["moving"] and self._toy.phase in ("paw", "autoplay"):
            clip, frame = "attack", None
        activity = self._activity.presentation()
        if (not spatial["moving"] and spatial["activity"] is None
                and activity["profile"] is not None):
            clip, frame = activity["clip"], None
            if clip in ("box_reveal", "box_hide"):
                clip = "box_1"
        return {
            "actor_id": self._actor_id,
            "revision": self._revision.value,
            "pet": pet,
            "readiness": self._behavior.readiness(self._state, update=False),
            "room": spatial,
            "objects": objects,
            "catalog": catalog,
            "speech": json_value(self.speech_snapshot()),
            "presentation": {
                "generation": self._presentation_generation,
                "profile": activity["profile"],
                "profile_id": activity["profile_id"],
                "profile_elapsed": activity["profile_elapsed"],
                "box": activity["box"],
                "cue": self._playback.cue(
                    self._actor_id, self._presentation_generation
                ),
                "clip": clip,
                "motion": motion,
                "frame": frame,
                "serial": self._spatial.generation + self._playback.action_id,
                "timings": self._playback.action_timings,
                "mirror": (self._spatial.facing < 0 and clip in ("running", "jump"))
                or (clip == "attack" and self._toy.phase in ("paw", "autoplay")
                    and self._spatial.facing < 0)
                or (
                    clip == "attack"
                    and (
                        spatial["activity"] == "physical_play"
                        or self._spatial.support_id == "tree_play"
                    )
                ),
                "station_id": station,
                "expression": json_value(self._playback.expression),
                "expression_id": self._playback.expression_id,
                "physical_play": (self._toy.physical_presentation()
                                  or self._spatial.physical_presentation()),
                "toy": self._toy.presentation(),
                "inspection": item_presentation["inspection"],
                "feedback": item_presentation["feedback"],
                "object_phase": item_presentation["phase"],
                "object_elapsed": item_presentation["elapsed"],
            },
            "game": self.game_snapshot(),
            "settings": self.settings_snapshot(),
            "social": {"status": social_status, "prepared": json_value(prepared)},
            "horoscope": encode_horoscope(self.horoscope_snapshot()),
            "bowls": {
                **json_value(stocks),
                "capacity": BALANCE.integer("stations", "capacity"),
            },
            "forecast": self._forecast_rows,
            "durability": {
                "phase": "uncertain"
                if self._operation_uncertain
                else "python_save_pending"
                if self._save_pending
                else "ready",
                "error": None,
                "pendingRequestId": None,
            },
            "capabilities": {
                "games": [game.value for game in GameId],
                "physical_play": True,
                "water": True,
                "stocked_bowls": True,
            },
            "last_result": json_value(self._last_result),
            "absence": {"food": stocks.offline_food, "water": stocks.offline_water}
            if stocks.offline_food or stocks.offline_water
            else None,
        }

    def perform_care(
        self,
        action: str,
        *,
        food_id: FoodId | None = None,
    ) -> CareReply:
        self._require_ready()
        if action == "talk" and not self._contact_supported_idle():
            raise ValueError("Pochi braucht zum Reden zuerst einen sicheren Stand.")
        if action == "play":
            raise ValueError("Choose a minigame with open_game")

        if self._games.game_id is not None and not self._games.care_pause:
            raise RuntimeError("Pause the active game before care")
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
            step = min(max(0.0, now - self._last_tick), 1.0)

            self._update_game_pause()

            if not self._state.sleeping or self._games.care_pause:
                self._games.advance(step)

            if self._games.game_id is None or self._games.care_pause:
                self._spatial.advance(step)
                delivered_contact = self._deferred_contact.advance(
                    self._state.lived_seconds
                )
                optional = not self._deferred_contact.pending and not delivered_contact
                self._autonomy.advance(optional_allowed=optional)
                self._portrait_items.advance(step)
                self._activity.advance(
                    step,
                    available=not self._behavior.presentation_paused
                    and (not self._portrait_items.interaction.active
                         or self._portrait_items.interaction.phase == "play"),
                    idle_allowed=not self._toy.active
                    and not self._portrait_items.interaction.active
                    and not self._deferred_contact.pending,
                )
                consumed = self._portrait_items.last_consumption
                consumed_id = self._portrait_items.consumption_id
                if consumed is not None and consumed_id != self._item_consumption_id:
                    self._item_consumption_id = consumed_id
                    self._pending_outcome = consumed.care
                    self._last_result = {
                        "accepted": consumed.accepted,
                        "care": json_value(consumed.care.result)
                        if consumed.care
                        else None,
                        "text": format_care_response(consumed.care.result)
                        if consumed.care
                        else "",
                    }
                delivered_contact = (
                    self._deferred_contact.advance(self._state.lived_seconds)
                    or delivered_contact
                )
                optional = not self._deferred_contact.pending and not delivered_contact
                self._autonomy.advance(optional_allowed=optional)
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
        self._idle_emote()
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
        if self._executing_operation:
            self._operation_dirty = True
            return self._revision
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
            stations=self._stations.snapshot(),
            runtime=self._runtime_checkpoint(),
        )

    def _commit(self) -> CareReply | None:
        self._save_pending = True
        return self.retry_save()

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
        self._deferred_contact.cancel()
        if self._content is not None:
            self._content.suspend()
        self._playback.player.cancel()
        self._dialogue_receipts.clear()
        for item in self._world.snapshot().objects:
            if item.state == ObjectState.PET_HELD:
                point = self._book_floor_point(item.instance_id)
                self._portrait_items.put_down(
                    item.instance_id, item.revision, point.x, point.depth,
                    origin="safety",
                )

    def _wake_from_clicks(self) -> None:
        outcome = self._router.dispatch(
            CareCommand("sleep", wake_from_clicks=True),
            inputs=self._inputs(),
        )
        self._playback.speak(outcome.reaction)

    def contact(self) -> None:
        self._require_ready()

        self._behavior.input(self._state.lived_seconds)
        if not self._contact_supported_idle():
            self._deferred_contact.request("contact", self._state.lived_seconds)
        else:
            self._contact.click("left")
        self._commit()

    def _mark_spoken(self) -> None:
        self._behavior.next_spoken = self._state.lived_seconds + BALANCE.number(
            "attention", "comment_minimum_quiet_seconds"
        )

    def _spontaneous(self, now: float) -> None:
        elapsed = self._state.lived_seconds
        speech = self._playback.snapshot()
        if (
            not self._settings.spontaneous_talk
            or self._state.sleeping
            or self._behavior.presentation_paused
            or self._games.game_id is not None
            or self._playback.player.active
            or speech.text
            or speech.emote
            or elapsed < self._behavior.next_spoken
            or elapsed < self._behavior.care_quiet_until
            or self._mind.recently_cared_for(now)
        ):
            return
        # The retained policy ranks actual needs; it grants no care or reward.
        request = choose_care_request(self._state)
        if request is not None and elapsed >= self._behavior.next_care_request:
            reaction = self._mind.select_reaction(
                request, self._state, context_at(self._clock.wall_time()), now
            )
            if reaction is not None:
                self._behavior.next_care_request = elapsed + BALANCE.number(
                    "care_requests", "interval_seconds"
                )
                self._playback.speak(
                    reaction, require_presentation=False, incidental=True
                )
                return
        if now < self._next_comment:
            return
        wish = wish_to_express(
            self._state.wishes,
            elapsed=elapsed,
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
                self._state, context_at(self._clock.wall_time()), now
            )
        )
        self._playback.speak(
            reaction, require_presentation=False, incidental=True
        )
        self._next_comment = now + self._mind.rng.uniform(60, 140)

    def _idle_emote(self) -> None:
        elapsed = self._state.lived_seconds
        speech = self._playback.snapshot()
        if (
            elapsed < self._behavior.next_idle_emote
            or elapsed < self._behavior.next_spoken
            or elapsed < self._behavior.care_quiet_until
            or self._mind.recently_cared_for(self._clock.monotonic_time())
            or self._state.sleeping
            or not self._spatial.idle_ready
            or self._games.game_id is not None
            or self._behavior.presentation_paused
            or self._playback.player.active
            or self._playback.animation != "idle"
            or speech.text
            or speech.emote
            or self._portrait_items.interaction.active
            or any(
                item.state == ObjectState.PET_HELD
                for item in self._world.snapshot().objects
            )
            or (
                self._care_pose is not None
                and self._clock.monotonic_time() < self._care_pose[1]
            )
        ):
            return
        emote = choose_idle_emote(
            energy=self._state.energy,
            satiety=self._state.satiety,
            mood=self._state.mood,
            affection=self._state.affection,
            emotions=self._mind.emotional_state(self._state),
        )
        self._playback.emote(emote, 1100)
        self._behavior.next_idle_emote = elapsed + self._mind.rng.uniform(
            BALANCE.number("attention", "idle_repeat_minimum_seconds"),
            BALANCE.number("attention", "idle_repeat_maximum_seconds"),
        )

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
        reply = self._commit()
        self._last_result = {
            "accepted": outcome.accepted,
            "care": json_value(outcome.care.result) if outcome.care else None,
            "text": reply.text
            if reply
            else format_care_response(outcome.care.result)
            if outcome.care
            else "",
            "dialogue_receipt": reply.dialogue_receipt if reply else None,
        }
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
        if self._games.game_id is not None:
            raise ValueError(
                "Bitte die laufende Partie zuerst beenden oder fortsetzen."
            )
        if not self._spatial.idle_ready:
            raise ValueError("Bitte den aktuellen Ablauf zuerst beenden.")

        self._router.advance_time(self._inputs())

        readiness = self._behavior.readiness(self._state)

        if not readiness["ready"]:
            self._last_result = {
                "accepted": False,
                "text": " ".join(row["text"] for row in readiness["reasons"]),
            }
            self._playback.comment(self._last_result["text"], 4500)

            self._commit()

            return False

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
        if self._state.sleeping:
            raise ValueError(
                "Bitte Pochi zuerst aufwecken; die Partie bleibt erhalten."
            )

        self._update_game_pause()
        self._games.action(action, value)
        self._commit()

    def wake_for_game(self, episode_id: str) -> dict[str, Any]:
        """Wake without replacing the game-owned player, timers or episode."""
        self._require_ready()
        current = self.game_snapshot()
        if current is None or current["episode_id"] != episode_id:
            raise ValueError("Diese Aufweckaktion gehört zu einer älteren Partie.")
        if not self._state.sleeping:
            raise ValueError("Pochi ist bereits wach.")
        outcome = self._router.dispatch(
            CareCommand("sleep", wake_from_clicks=True), inputs=self._inputs()
        )
        # _present/speak would cancel the shared player's pending game reaction.
        result = {
            "kind": "care",
            "care": json_value(outcome.result),
            "text": format_care_response(outcome.result),
            "dialogue_receipt": None,
            "dialogue": [],
        }
        self._last_result = result
        self._commit()
        return result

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
        if self._games.game_id is not None and self._state.sleeping:
            raise ValueError("Bitte Pochi zuerst aufwecken.")
        if type(text_id) is not int:
            raise ValueError("Speech identity must be an integer")
        self._playback.acknowledge(text_id)
        self._commit()

    def next_speech(self) -> None:
        self._require_ready()
        if self._games.game_id is not None and self._state.sleeping:
            raise ValueError("Bitte Pochi zuerst aufwecken.")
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
        self._deferred_contact.cancel()
        self.tick()
        self._cancel_conversation()
        self._stations.cancel_play()
        self._spatial.cancel()
        self._portrait_items.suspend()
        for item in self._world.snapshot().objects:
            if item.state == ObjectState.PET_HELD:
                point = self._book_floor_point(item.instance_id)
                self._portrait_items.put_down(
                    item.instance_id, item.revision, point.x, point.depth,
                    origin="safety",
                )
        if self._games.game_id is None:
            self._playback.suspend()
        else:
            self._playback.silence()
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
        self._offline_access.saved.update(self._spatial.export())
        self._stations.set_accessible(
            lambda station: self._offline_access.accessible(
                self._state, self._world, station
            )
        )
        anchor = self._time.capture_checkpoint()
        try:
            elapsed = self._time.consume(wall_time=inputs.wall_time)
            self._progression.advance(self._state, inputs, elapsed, reconstruct=True)
        except Exception:
            self._time.restore_checkpoint(anchor)
            self._stations.set_accessible(self._spatial.accessible)
            raise
        PortraitSession.__init__(
            self._spatial, self._world, self._station_effect, self._offline_access.saved
        )
        self._stations.set_accessible(self._spatial.accessible)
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
        if result.affection_accepted and reaction is not None:
            reaction = replace(
                reaction, beats=(Cue("emote", "heart", 1000), *reaction.beats)
            )
        text = reaction.text if reaction is not None else format_care_response(result)
        intent: CatIntent | None = None
        if self._state.sleeping:
            intent = CatIntent.SLEEP
        elif result.affection_accepted or result.effect == CareEffect.GROOMED:
            intent = CatIntent.PETTING
        elif result.effect in (CareEffect.SLEEP_ENDED, CareEffect.CONVERSATION):
            intent = CatIntent.IDLE
        completion = reaction.completed_social if reaction is not None else None
        receipt = completion.sequence_id if completion is not None else None
        if intent is not None:
            pose = self._profile.animations.resolve(intent)
            if pose is not None:
                self._care_pose = pose.id, self._clock.monotonic_time() + 1.5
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
