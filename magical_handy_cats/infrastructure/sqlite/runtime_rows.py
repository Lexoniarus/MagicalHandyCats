"""Private typed-owner payloads written inside the complete snapshot transaction."""

from __future__ import annotations

import json
import sqlite3
from typing import Any


def read_runtime(connection: sqlite3.Connection) -> dict[str, Any]:
    row = connection.execute(
        "SELECT payload FROM runtime_extension WHERE key='host'",
    ).fetchone()
    if row is None:
        return {}
    data = json.loads(row[0])
    if not isinstance(data, dict):
        raise ValueError("Invalid private runtime checkpoint")
    return data


def write_runtime(connection: sqlite3.Connection, data: dict[str, Any]) -> None:
    payload = json.dumps(data, allow_nan=False, separators=(",", ":"))
    if len(payload) > 8 * 1024 * 1024:
        raise ValueError("Private runtime checkpoint is too large")
    connection.execute(
        "INSERT INTO runtime_extension(key,payload) VALUES('host',?) "
        "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload",
        (payload,),
    )
