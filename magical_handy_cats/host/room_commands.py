"""Typed room commands and focused handlers around the existing World owners."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, TypeAlias, cast

from ..application.cat_context import CatContext, RoomContext
from ..pet.balance import BALANCE
from ..world.contracts import WorldObjectSnapshot
from .portrait_items import PortraitItems
from .portrait_session import PortraitSession
from .toy_use import ToyUseExecutor

ObjectAction = Literal[
    "place",
    "move",
    "offer",
    "object_drag_start",
    "object_drag_move",
    "object_drag_drop",
    "object_drag_cancel",
    "item_inspected",
    "object_feedback_ack",
    "item_put_down",
]
OBJECT_ACTIONS = frozenset({
    "place",
    "move",
    "offer",
    "object_drag_start",
    "object_drag_move",
    "object_drag_drop",
    "object_drag_cancel",
    "item_inspected",
    "object_feedback_ack",
    "item_put_down",
})


@dataclass(frozen=True, slots=True)
class ObjectCommand:
    action: ObjectAction
    instance_id: str = ""
    revision: int = 0
    definition_id: str = ""
    x: float = 84
    depth: float = 50
    gesture_id: str = ""
    offer: bool = False
    receipt: str = ""


@dataclass(frozen=True, slots=True)
class PlayCommand:
    action: Literal["start", "complete"]
    station_id: str = "play_mouse"
    episode_id: str = ""
    unit: int = 0


@dataclass(frozen=True, slots=True)
class MotionReceipt:
    kind: Literal["motion_ready", "motion_presented"]
    motion_id: str
    episode_id: str
    generation: str


@dataclass(frozen=True, slots=True)
class RoomLocationCommand:
    action: Literal["call", "variant", "cancel", "recover"]
    value: str = ""
    x: float = 0
    depth: float = 0


@dataclass(frozen=True, slots=True)
class BowlCommand:
    action: Literal["stock", "water", "ack_absence"]
    food_id: str = ""
    count: int = 1


RoomCommand: TypeAlias = (
    ObjectCommand | PlayCommand | MotionReceipt | RoomLocationCommand | BowlCommand
)


def parse_room_command(name: str, args: dict[str, Any]) -> RoomCommand | None:
    """Convert already validated wire fields to immutable application intents."""
    if name in OBJECT_ACTIONS:
        return ObjectCommand(
            cast(ObjectAction, name),
            str(args.get("instance_id", "")),
            int(args.get("revision", 0)),
            str(args.get("definition_id", "")),
            float(args.get("x", 84)),
            float(args.get("depth", 50)),
            str(args.get("gesture_id", args.get("drag_id", ""))),
            bool(args.get("offer", False)),
            str(args.get("inspection_id", args.get("feedback_id", ""))),
        )
    if name == "play_start":
        return PlayCommand(
            "start", station_id=str(args.get("station_id", "play_mouse"))
        )
    if name == "play_unit_complete":
        return PlayCommand("complete", episode_id=args["episode_id"], unit=args["unit"])
    if name in ("motion_ready", "motion_presented"):
        return MotionReceipt(
            cast(Literal["motion_ready", "motion_presented"], name),
            args["motion_id"],
            args["episode_id"],
            args["generation"],
        )
    if name == "call":
        return RoomLocationCommand(
            "call", x=float(args["x"]), depth=float(args["depth"])
        )
    if name == "room_variant":
        return RoomLocationCommand("variant", str(args["variant"]))
    if name == "station_cancel":
        return RoomLocationCommand("cancel", str(args["episode_id"]))
    if name == "room_recover":
        return RoomLocationCommand("recover")
    if name == "bowl_stock":
        return BowlCommand("stock", str(args["food_id"]), int(args.get("count", 1)))
    if name == "bowl_water":
        return BowlCommand("water")
    if name == "absence_ack":
        return BowlCommand("ack_absence")
    return None


class ObjectCommandHandler:
    """Map object intents to perception/custody owners; never change pet rules."""

    def __init__(self, items: PortraitItems) -> None:
        self.items = items

    def execute(self, command: ObjectCommand) -> WorldObjectSnapshot | bool | None:
        items = self.items
        if command.action == "place":
            return items.place(command.definition_id, command.x, command.depth)
        if command.action == "move":
            return items.move(
                command.instance_id, command.revision, command.x, command.depth
            )
        if command.action == "offer":
            instance, revision = command.instance_id, command.revision
            if not instance:
                item = items.place(command.definition_id, command.x, command.depth)
                instance, revision = item.instance_id, item.revision
            return items.offer(instance, revision)
        if command.action == "object_drag_start":
            return items.drag_start(
                command.instance_id,
                command.revision,
                command.gesture_id,
                command.x,
                command.depth,
            )
        if command.action == "object_drag_move":
            return items.drag_move(command.gesture_id, command.x, command.depth)
        if command.action == "object_drag_drop":
            return items.drag_drop(
                command.gesture_id, command.x, command.depth, offer=command.offer
            )
        if command.action == "object_drag_cancel":
            items.drag_cancel(command.gesture_id)
        elif command.action == "item_inspected":
            return items.complete_inspection(command.receipt)
        elif command.action == "object_feedback_ack":
            return items.acknowledge_feedback(command.receipt)
        else:
            items.put_down(
                command.instance_id, command.revision, command.x, command.depth
            )
        return None


class RoomCommandHandler:
    """Admit room and play intentions independently of persistence/transport."""

    def __init__(
        self,
        cat: CatContext,
        room: RoomContext,
        spatial: PortraitSession,
        objects: ObjectCommandHandler,
        toy: ToyUseExecutor,
        *,
        game_active: Callable[[], bool],
    ) -> None:
        self.cat, self.room, self.spatial = cat, room, spatial
        self.objects, self.toy, self.game_active = objects, toy, game_active

    def execute(self, command: RoomCommand) -> Any:
        if isinstance(command, ObjectCommand):
            return self.objects.execute(command)
        if isinstance(command, MotionReceipt):
            return self.spatial.receive_motion(
                command.kind, command.motion_id, command.episode_id, command.generation
            )
        if isinstance(command, BowlCommand):
            if command.action == "stock":
                return self.room.stations.stock_food(command.food_id, command.count)
            if command.action == "water":
                return self.room.stations.refill_water()
            self.room.stations.clear_summary()
            return True
        if isinstance(command, PlayCommand):
            return self._play(command)
        if command.action == "call":
            if self.cat.state.sleeping or self.game_active():
                raise ValueError("Die Katze kann gerade nicht herkommen.")
            return self.spatial.call(command.x, command.depth)
        if command.action == "variant":
            self.spatial.change_variant(command.value)
        elif command.action == "recover":
            self.spatial.recover_legacy()
        else:
            if command.value.startswith("toy-"):
                play = self.room.stations.snapshot().play
                if play is None or play.episode_id != command.value:
                    raise ValueError("Diese Aktion gehört zu einem älteren Ablauf.")
                self.toy.suspend()
                return True
            episode = self.spatial.episode
            if episode is None or episode.id != command.value:
                raise ValueError("Diese Aktion gehört zu einem älteren Ablauf.")
            self.spatial.cancel()
        return True

    def _play(self, command: PlayCommand) -> Any:
        if command.action == "complete":
            if command.episode_id.startswith("toy-"):
                return self.toy.complete_unit(command.episode_id, command.unit)
            return self.spatial.complete_play_unit(command.episode_id, command.unit)
        if self.cat.state.sleeping or self.game_active():
            raise ValueError("Spielen ist gerade nicht möglich.")
        if command.station_id in ("mouse", "play_mouse", "toy"):
            return self.toy.start_resting()
        if command.station_id not in ("play_tree", "tree"):
            raise ValueError("An diesem Platz ist kein physisches Spiel verfügbar.")
        stocks = self.room.stations.snapshot()
        if (
            stocks.play is not None
            or self.cat.state.lived_seconds < stocks.play_available_at
            or self.cat.state.energy < BALANCE.number("stations", "play_minimum_energy")
        ):
            raise ValueError("Pochi braucht erst eine kleine Spielpause.")
        return self.spatial.start(
            command.station_id,
            "physical_play",
            {"joint": True, "activity": "scratch_post"},
        )
