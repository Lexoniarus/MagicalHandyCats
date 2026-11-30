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
from ..application.cat_stations import CatStationCoordinator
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
from ..pet.routine import context_at
from ..pet.sleep import sleep_setting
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
from .clock import SessionClock, SystemClock
from .content import CatContent
from .contracts import CareReply, CatSnapshot, PendingSaveError, UncertainOperationError
from .items import CatItems
from .offline_portrait import OfflinePortraitAccess, PreparedPortraitReader
from .portrait_items import PortraitItems
from .portrait_session import PortraitSession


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
            busy=lambda: (
                self._games.game_id is not None and not self._games.care_pause
            )
            or (
                self._spatial.episode is not None
                and self._spatial.episode.action != "call"
            ),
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
            "spatial": self._spatial.export(),
            "game": self._games.export_checkpoint(),
            "behavior": self._behavior.export(),
            "care_pause": self._games.care_pause,
            "journal": self._journal,
            "last_result": json_value(self._last_result),
            "items": self._portrait_items.export(),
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

        if name == "frontend_activity":
            self._router.advance_time(self._inputs())
            if args["kind"] == "input":
                self._behavior.input(self._state.lived_seconds)

            elif args["kind"] == "presentation_resume":
                self._behavior.presentation_paused = False
            else:
                self._behavior.presentation_paused = True
                if (
                    self._spatial.episode is not None
                    and self._spatial.episode.action == "physical_play"
                ):
                    self._spatial.cancel()

            self._commit()

            return None

        if name == "game_resume":
            return self.resume_game()
        if name == "room_recover":
            self._spatial.recover_legacy()
            self._commit()
            return None
        if name == "snapshot":
            return None
        if name == "forecast":
            self._forecast_rows = json_value(
                self.forecast(hours=int(args.get("hours", 24)))
            )
            return self._forecast_rows
        if name == "care":
            action = str(args["action"])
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
        if name == "station_cancel":
            self._require_ready()
            station_episode = self._spatial.episode
            if station_episode is None or station_episode.id != args["episode_id"]:
                raise ValueError("Diese Aktion gehört zu einem älteren Ablauf.")
            self._spatial.cancel()
            self._commit()
            return True
        if name == "play_start":
            self._require_ready()
            station = str(args.get("station_id", "play_mouse"))
            if self._state.sleeping or self._games.game_id is not None:
                raise ValueError("Spielen ist gerade nicht möglich.")
            if station not in ("mouse", "play_mouse", "toy", "play_tree", "tree"):
                raise ValueError("An diesem Platz ist kein physisches Spiel verfügbar.")
            stocks = self._stations.snapshot()
            if (
                stocks.play is not None
                or self._state.lived_seconds < stocks.play_available_at
                or self._state.energy
                < BALANCE.number("stations", "play_minimum_energy")
            ):
                raise ValueError("Pochi braucht erst eine kleine Spielpause.")
            activity = (
                "mouse_play"
                if station in ("mouse", "play_mouse", "toy")
                else "scratch_post"
            )
            result = self._spatial.start(
                station,
                "physical_play",
                {
                    "joint": True,
                    "activity": activity,
                },
            )
            self._commit()
            return result
        if name == "play_unit_complete":
            self._require_ready()
            result = self._spatial.complete_play_unit(args["episode_id"], args["unit"])
            self._commit()
            return result
        if name == "bowl_stock":
            self._require_ready()
            result = self._stations.stock_food(
                str(args["food_id"]), int(args.get("count", 1))
            )
            self._commit()
            return result
        if name == "bowl_water":
            self._require_ready()
            result = self._stations.refill_water()
            self._commit()
            return result
        if name == "absence_ack":
            self._require_ready()
            self._stations.clear_summary()
            self._commit()
            return True
        if name == "room_variant":
            self._require_ready()
            self._spatial.change_variant(str(args["variant"]))
            self._commit()
            return True
        if name == "call":
            self._require_ready()
            if self._state.sleeping or self._games.game_id is not None:
                raise ValueError("Die Katze kann gerade nicht herkommen.")
            result = self._spatial.call(float(args["x"]), float(args["depth"]))
            self._commit()
            return result
        if name in (
            "place",
            "move",
            "offer",
            "object_drag_start",
            "object_drag_move",
            "object_drag_drop",
            "object_drag_cancel",
            "item_inspected",
            "object_feedback_ack",
            "item_consume",
            "item_put_down",
        ):
            self._require_ready()
            items = self._portrait_items
            instance = str(args.get("instance_id", ""))
            revision = int(args.get("revision", 0))
            x, depth = float(args.get("x", 84)), float(args.get("depth", 50))
            gesture = str(args.get("gesture_id", args.get("drag_id", "")))
            if name == "place":
                result = items.place(str(args["definition_id"]), x, depth)
            elif name == "move":
                result = items.move(instance, revision, x, depth)
            elif name == "offer":
                if not instance:
                    placed = items.place(str(args["definition_id"]), x, depth)
                    instance, revision = placed.instance_id, placed.revision
                result = items.offer(instance, revision)
            elif name == "object_drag_start":
                result = items.drag_start(instance, revision, gesture, x, depth)
            elif name == "object_drag_move":
                result = items.drag_move(gesture, x, depth)
            elif name == "object_drag_drop":
                result = items.drag_drop(
                    gesture, x, depth, offer=bool(args.get("offer", False))
                )
            elif name == "object_drag_cancel":
                items.drag_cancel(gesture)
                result = None
            elif name == "item_inspected":
                result = items.complete_inspection(str(args["inspection_id"]))
            elif name == "object_feedback_ack":
                result = items.acknowledge_feedback(str(args["feedback_id"]))
            elif name == "item_consume":
                self.consume_item(instance, interaction_id=str(args["interaction_id"]))
                return self._last_result
            else:
                items.put_down(instance, revision, x, depth)
                result = None
            self._commit()
            return result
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

    def _interrupt_contact(self) -> None:
        self._spatial.cancel()

        self._behavior.input(self._state.lived_seconds)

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

    def _nap_due(self) -> bool:
        if not self._settings.auto_routine:
            return False

        if self._state.lived_seconds < self._state.sleep_episode.protect_until:
            return False

        return self._state.energy <= sleep_setting("exhaustion_energy") or (
            self._state.energy <= sleep_setting("nap_energy")
            and (
                self._state.lived_seconds - self._behavior.last_input
                >= sleep_setting("quiet_seconds")
                or self._games.care_pause
            )
        )

    def _autonomous_station(self) -> None:
        if self._state.sleeping:
            return

        stocks = self._stations.snapshot()

        elapsed = self._state.lived_seconds

        nap = self._nap_due()

        candidates: list[tuple[float, str, str]] = []

        for available, value, threshold, cooldown, station, action in (
            (
                stocks.water,
                self._state.hydration,
                BALANCE.number("stations", "seek_hydration"),
                self._state.water_intake_available_at,
                "water_bowl",
                "autodrink",
            ),
            (
                stocks.food,
                self._state.satiety,
                BALANCE.number("object_behavior", "seek_food_satiety"),
                self._state.food_intake_available_at,
                "food_bowl",
                "autofeed",
            ),
        ):
            if available and value <= threshold and elapsed >= cooldown:
                if self._spatial.accessible(station):
                    candidates.append((value / max(threshold, 1), station, action))

        candidates.sort()
        critical = any(
            getattr(self._state, key) <= BALANCE.number("cat_behavior", "critical_need")
            for key in ("satiety", "hydration")
        )

        episode = self._spatial.episode

        if episode is not None:
            if episode.action in ("physical_play", "chill", "call") and (
                nap
                or (
                    critical
                    and (
                        candidates
                        or episode.action == "physical_play"
                        or self._behavior.roaming
                    )
                )
            ):
                self._spatial.cancel()
            return

        if self._spatial.route:
            return

        if self._behavior.roaming:
            self._behavior.roaming = False

            self._behavior.next_roam = elapsed + self._mind.rng.uniform(
                BALANCE.number("cat_behavior", "roam_minimum_seconds"),
                BALANCE.number("cat_behavior", "roam_maximum_seconds"),
            )
        if self._portrait_items.interaction.active:
            if not (nap or (critical and candidates)):
                return
            self._portrait_items.suspend()
        held = [
            item
            for item in self._world.snapshot().objects
            if item.state == ObjectState.PET_HELD
        ]
        if held:
            if not (nap or (critical and candidates)):
                return
            for item in held:
                point = self._book_floor_point(item.instance_id)
                self._portrait_items.put_down(
                    item.instance_id, item.revision, point.x, point.depth
                )

        # Urgent exhaustion gets safe rest; other needs precede an ordinary nap.

        if candidates and not (
            nap and self._state.energy <= sleep_setting("exhaustion_energy")
        ):
            _, station, action = candidates[0]

            self._spatial.start(station, action, {})

            return

        if nap:
            target = "bed" if self._spatial.accessible("rest_bed") else "floor"

            self._spatial.start("rest_bed", "auto_sleep", {}, support=target)

            return

        if self._games.care_pause or self._behavior.presentation_paused or critical:
            return

        activity = self._stations.autoplay_candidate(self._behavior.last_play)
        if activity is not None and self._settings.auto_walk:
            station = "play_mouse" if activity == "mouse_play" else "play_tree"
            self._spatial.start(
                station, "physical_play", {"joint": False, "activity": activity}
            )

            return

        if (
            not self._settings.auto_walk
            or elapsed < self._behavior.next_roam
            or self._playback.player.story_active
        ):
            return

        geometry = self._spatial.geometry

        # Alternate elevated quiet places and small floor outings.

        targets = [
            support
            for support in geometry.supports
            if support.id.startswith("tree_")
            and support.point.elevation > 0
            and set(support.poses) & {"chilling", "lying", "dead_2"}
            and support.id != self._behavior.last_chill
        ]

        if self._behavior.last_chill == "floor":
            for support in reversed(targets):
                try:
                    self._spatial.start("tree", "chill", {}, support=support.id)

                except ValueError:
                    continue

                self._behavior.last_chill = support.id

                self._behavior.roaming = True

                return

        for _ in range(12):
            x, depth = self._mind.rng.uniform(20, 160), self._mind.rng.uniform(25, 110)

            try:
                self._spatial.call(x, depth)

            except ValueError:
                continue

            self._behavior.last_chill = "floor"

            self._behavior.roaming = True

            return

        self._behavior.next_roam = elapsed + BALANCE.number(
            "cat_behavior", "roam_minimum_seconds"
        )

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
            clip, frame = "happy", 5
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
        return {
            "revision": self._revision.value,
            "pet": pet,
            "readiness": self._behavior.readiness(self._state, update=False),
            "room": spatial,
            "objects": objects,
            "catalog": catalog,
            "speech": json_value(self.speech_snapshot()),
            "presentation": {
                "clip": clip,
                "motion": motion,
                "frame": frame,
                "serial": self._spatial.generation + self._playback.action_id,
                "timings": self._playback.action_timings,
                "mirror": (self._spatial.facing < 0 and clip in ("running", "jump"))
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
                "physical_play": self._spatial.physical_presentation(),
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
                self._autonomous_station()
                self._portrait_items.advance(step)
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
                self._autonomous_station()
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

        self._behavior.input(self._state.lived_seconds)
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
        self.tick()
        self._cancel_conversation()
        self._stations.cancel_play()
        self._spatial.cancel()
        self._portrait_items.suspend()
        for item in self._world.snapshot().objects:
            if item.state == ObjectState.PET_HELD:
                self._items.put_down(item.instance_id, 0, item.revision)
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
