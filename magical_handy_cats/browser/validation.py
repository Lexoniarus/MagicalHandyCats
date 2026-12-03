"""Finite typed wire inputs; reject coercions before invoking any owner."""

from __future__ import annotations

import math
from typing import Any

from ..pet.balance import BALANCE

_FIELDS: dict[str, tuple[set[str], set[str]]] = {
    "motion_ready": ({"motion_id", "episode_id", "generation"}, set()),
    "motion_presented": ({"motion_id", "episode_id", "generation"}, set()),
    "snapshot": (set(), set()),
    "tick": (set(), set()),
    "suspend": (set(), set()),
    "resume": (set(), set()),
    "save": (set(), set()),
    "retry_save": (set(), set()),
    "close": (set(), set()),
    "contact": (set(), set()),
    "bowl_water": (set(), set()),
    "absence_ack": (set(), set()),
    "horoscope": (set(), set()),
    "forecast": (set(), {"hours"}),
    "reconcile": ({"key"}, set()),
    "care": ({"action"}, {"food_id"}),
    "station_start": ({"station_id", "action"}, {"food_id", "support_id"}),
    "station_cancel": ({"episode_id"}, set()),
    "play_start": ({"station_id"}, set()),
    "play_unit_complete": ({"episode_id", "unit"}, set()),
    "bowl_stock": ({"food_id"}, {"count"}),
    "room_variant": ({"variant"}, set()),
    "call": ({"x", "depth"}, set()),
    "place": ({"definition_id", "x", "depth"}, set()),
    "move": ({"instance_id", "revision", "x", "depth"}, set()),
    "offer": (set(), {"instance_id", "revision", "definition_id", "x", "depth"}),
    "object_drag_start": (
        {"instance_id", "revision", "x", "depth"},
        {"gesture_id", "drag_id", "height", "offer"},
    ),
    "object_drag_move": ({"x", "depth"}, {"gesture_id", "drag_id", "height", "offer"}),
    "object_drag_drop": ({"x", "depth"}, {"gesture_id", "drag_id", "height", "offer"}),
    "object_drag_cancel": (set(), {"gesture_id", "drag_id", "height", "offer"}),
    "item_inspected": ({"inspection_id"}, {"instance_id"}),
    "object_feedback_ack": ({"feedback_id"}, set()),
    "item_consume": ({"instance_id", "interaction_id"}, set()),
    "item_put_down": ({"instance_id", "revision", "x", "depth"}, set()),
    "game_open": ({"game_id"}, set()),
    "game_action": ({"episode_id", "action"}, {"value"}),
    "game_close": ({"episode_id"}, set()),
    "game_wake": ({"episode_id"}, set()),
    "game_resume": (set(), set()),
    "frontend_activity": ({"kind"}, set()),
    "room_recover": (set(), set()),
    "speech_ack": (set(), {"id", "text_id", "cue_id", "actor_id", "generation"}),
    "speech_next": ({"after_speech_id"}, set()),
    "dialogue_ack": ({"receipt"}, set()),
    "wish_pin": ({"instance_id", "pinned"}, set()),
    "wish_dismiss": ({"instance_id"}, set()),
    "settings": (
        set(),
        {
            "auto_walk",
            "auto_routine",
            "spontaneous_talk",
            "online_social",
            "zodiac_sign",
        },
    ),
    "social": ({"category"}, set()),
}


def validate_arguments(name: str, args: dict[str, Any]) -> None:
    required, optional = _FIELDS[name]
    if required - args.keys() or args.keys() - required - optional:
        raise ValueError("Die Aktion enthält fehlende oder unbekannte Angaben.")
    integer_fields = {
        "revision",
        "count",
        "hours",
        "id",
        "text_id",
        "after_speech_id",
        "unit",
    }
    bool_fields = {
        "pinned",
        "offer",
        "auto_walk",
        "auto_routine",
        "spontaneous_talk",
        "online_social",
    }
    for key, value in args.items():
        if key == "value":
            continue  # Actual game owner validates its finite action/value union.
        if key in ("x", "depth", "height"):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("Raumkoordinaten müssen endliche Zahlen sein.")
        elif key in integer_fields or key == "instance_id" and name.startswith("wish_"):
            if type(value) is not int or not 0 <= value < 2**53:
                raise ValueError("Die Kennung oder Anzahl muss eine ganze Zahl sein.")
        elif key in bool_fields:
            if type(value) is not bool:
                raise ValueError("Eine Einstellung muss ein Wahrheitswert sein.")
        elif key == "zodiac_sign" and value is None:
            continue
        elif not isinstance(value, str) or not 1 <= len(value) <= 256:
            raise ValueError("Die Aktion benötigt eine gültige Textkennung.")
    if "height" in args and args["height"] != 0:
        raise ValueError(
            "Diese Raumansicht verwendet Bodenpositionen für Ziehbewegungen."
        )
    if name == "bowl_stock":
        capacity = BALANCE.integer("stations", "capacity")
        if not 1 <= args.get("count", 1) <= capacity:
            raise ValueError(f"Der Napf fasst {capacity} Portionen.")
    if name == "forecast" and not 1 <= args.get("hours", 24) <= 48:
        raise ValueError("Der Ausblick umfasst eine bis 48 Stunden.")
    if name == "frontend_activity" and args["kind"] not in (
        "input", "presentation_pause", "presentation_resume",
    ):
        raise ValueError("Unbekannte Eingabe- oder Präsentationsmeldung.")
    if name.startswith("object_drag_") and not bool(
        args.get("gesture_id") or args.get("drag_id")
    ):
        raise ValueError("Eine Ziehbewegung benötigt ihre eigene Kennung.")
    if name == "speech_ack" and not bool(args.get("id") or args.get("text_id")):
        raise ValueError("Der gelesene Text benötigt seine eigene Kennung.")
    if name == "offer":
        instance = "instance_id" in args
        definition = "definition_id" in args
        if instance == definition or instance and "revision" not in args:
            raise ValueError(
                "Angeboten wird eine konkrete Instanz oder eine Definition."
            )
