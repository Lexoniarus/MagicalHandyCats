"""Strict station checkpoint codec; the caller owns the SQLite transaction."""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import asdict
from typing import Any, cast

from ...pet.balance import BALANCE
from ...pet.food_catalog import DEFAULT_CATALOG
from ...pet.station_models import (
    FoodPortion,
    OfflineApproach,
    PhysicalActivity,
    PhysicalPlayEpisode,
    StationSnapshot,
)
from .rows import parse_json


def _number(raw: Any) -> float:
    if type(raw) not in (int, float) or not math.isfinite(raw) or raw < 0:
        raise ValueError("Invalid station elapsed value")
    return float(raw)


def _integer(raw: Any, *, minimum: int = 0) -> int:
    if type(raw) is not int or not minimum <= raw < 2**63:
        raise ValueError("Invalid station counter")
    return raw


def decode_stations(payload: str) -> StationSnapshot:
    raw = parse_json(payload)
    keys = {
        "version",
        "food",
        "water",
        "next_portion_id",
        "play",
        "play_available_at",
        "offline_food",
        "offline_water",
        "starter_granted",
        "approach",
    }
    if not isinstance(raw, dict) or set(raw) != keys or raw["version"] != 1:
        raise ValueError("Unsupported station checkpoint")
    food_raw, water = raw["food"], raw["water"]
    if not isinstance(food_raw, list) or not isinstance(water, list):
        raise ValueError("Station supplies must be finite lists")
    # Reducing tuning must not discard valid stock from the four-portion schema.
    capacity = max(4, BALANCE.integer("stations", "capacity"))
    if len(food_raw) > capacity or len(water) > capacity:
        raise ValueError("Station supplies exceed capacity")
    food = []
    for part in food_raw:
        if (
            not isinstance(part, dict)
            or set(part) != {"portion_id", "food_id"}
            or part["food_id"] not in DEFAULT_CATALOG.menu_order
        ):
            raise ValueError("Invalid station food portion")
        food.append(FoodPortion(part["portion_id"], part["food_id"]))
    identities = [part.portion_id for part in food] + water
    if (
        any(not isinstance(key, str) or not key or len(key) > 128 for key in identities)
        or len(identities) != len(set(identities))
        or type(raw["starter_granted"]) is not bool
        or not raw["starter_granted"]
    ):
        raise ValueError("Invalid station portion identities or starter marker")
    play_raw = raw["play"]
    play = None
    if play_raw is not None:
        maximum_units = max(2, BALANCE.integer("stations", "play_maximum_units"))
        maximum_fun = max(
            20.0,
            BALANCE.number("fun", "maximum_fun_gain_per_session"),
        )
        if (
            not isinstance(play_raw, dict)
            or set(play_raw)
            != {
                "episode_id",
                "activity",
                "joint",
                "phase",
                "unit_started",
                "completed_units",
                "awarded_fun",
            }
            or not isinstance(play_raw["episode_id"], str)
            or not 1 <= len(play_raw["episode_id"]) <= 128
            or play_raw["activity"] not in ("mouse_play", "scratch_post")
            or type(play_raw["joint"]) is not bool
            or play_raw["phase"] not in ("approach", "active")
            or not 0 <= _integer(play_raw["completed_units"]) < maximum_units
            or _number(play_raw["awarded_fun"]) > maximum_fun
        ):
            raise ValueError("Invalid physical play checkpoint")
        play = PhysicalPlayEpisode(
            play_raw["episode_id"],
            cast(PhysicalActivity, play_raw["activity"]),
            play_raw["joint"],
            play_raw["phase"],
            _number(play_raw["unit_started"]),
            play_raw["completed_units"],
            _number(play_raw["awarded_fun"]),
        )
    approach = None
    if raw["approach"] is not None:
        part = raw["approach"]
        if (
            not isinstance(part, dict)
            or set(part) != {"kind", "arrive_at"}
            or part["kind"] not in ("food", "water")
        ):
            raise ValueError("Invalid offline station approach")
        approach = OfflineApproach(part["kind"], _number(part["arrive_at"]))
    return StationSnapshot(
        tuple(food),
        tuple(water),
        _integer(raw["next_portion_id"], minimum=1),
        play,
        _number(raw["play_available_at"]),
        _integer(raw["offline_food"]),
        _integer(raw["offline_water"]),
        True,
        approach,
    )


def encode_stations(snapshot: StationSnapshot) -> str:
    payload = json.dumps({"version": 1, **asdict(snapshot)}, allow_nan=False)
    decode_stations(payload)
    return payload


def read_stations(connection: sqlite3.Connection) -> StationSnapshot | None:
    row = connection.execute("SELECT payload FROM cat_stations WHERE id=1").fetchone()
    return None if row is None else decode_stations(row[0])


def write_stations(
    connection: sqlite3.Connection, snapshot: StationSnapshot | None
) -> None:
    if snapshot is not None:
        connection.execute(
            "INSERT INTO cat_stations(id,payload) VALUES(1,?) "
            "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
            (encode_stations(snapshot),),
        )
