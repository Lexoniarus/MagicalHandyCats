"""Prioritize one cat's safe care, play and room life through existing owners."""

from __future__ import annotations

from collections.abc import Callable

from ..application.cat_context import CatContext, RoomContext
from ..application.settings import PetSettings
from ..interaction.games.session import GameSessionCoordinator
from ..interaction.room_playback import InteractionPlayback
from ..pet.balance import BALANCE
from ..pet.sleep import sleep_setting
from ..world.contracts import ObjectState
from ..world.portrait import PortraitPoint
from .cat_activity import CatActivityCoordinator
from .portrait_items import PortraitItems
from .portrait_session import PortraitSession


class CatBehaviorCoordinator:
    """Select intentions; spatial, care and item owners alone execute effects."""

    def __init__(
        self, cat: CatContext, room: RoomContext, *, settings: PetSettings,
        spatial: PortraitSession, items: PortraitItems,
        games: GameSessionCoordinator, playback: InteractionPlayback,
        floor_point: Callable[[str], PortraitPoint],
        activity: CatActivityCoordinator,
    ) -> None:
        self._state, self._mind, self._behavior = cat.state, cat.mind, cat.behavior
        self._world, self._stations = room.world, room.stations
        self._settings, self._spatial = settings, spatial
        self._portrait_items, self._games, self._playback = items, games, playback
        self._book_floor_point = floor_point
        self._activity = activity

    def nap_due(self) -> bool:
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

    def advance(self, *, optional_allowed: bool = True) -> None:
        if self._state.sleeping:
            return

        stocks = self._stations.snapshot()

        elapsed = self._state.lived_seconds

        nap = self.nap_due()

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
                    item.instance_id, item.revision, point.x, point.depth,
                    origin="safety",
                )

        # Urgent exhaustion gets safe rest; other needs precede an ordinary nap.

        if candidates and not (
            nap and self._state.energy <= sleep_setting("exhaustion_energy")
        ):
            _, station, action = candidates[0]

            if self._activity.active:
                self._activity.interrupt()
                return
            self._spatial.start(station, action, {})

            return

        if nap:
            if self._activity.active:
                self._activity.interrupt()
                return
            target = "bed" if self._spatial.accessible("rest_bed") else "floor"

            self._spatial.start("rest_bed", "auto_sleep", {}, support=target)

            return

        if self._games.care_pause or self._behavior.presentation_paused or critical:
            return
        if not optional_allowed:
            return
        if self._activity.active:
            return

        toy = self._portrait_items.toy
        if toy is not None and (toy.active or toy.pending_return):
            return

        activity = self._stations.autoplay_candidate(self._behavior.last_play)
        if activity is not None and self._settings.auto_walk:
            if activity == "mouse_play" and toy is not None:
                toy.start_resting()
                self._behavior.last_play = activity
                return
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
