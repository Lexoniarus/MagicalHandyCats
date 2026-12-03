"""Admit nonconsumable toy knowledge without changing legacy domain rows."""

from .world_schema import WORLD_SCHEMA

CAT_ACTOR_SCHEMA = (
    "CREATE TEMP TABLE saved_toy_memory_sources AS "
    "SELECT * FROM object_memory_sources",
    "DROP TABLE object_memory_sources",
    "ALTER TABLE object_memories RENAME TO previous_toy_memories",
    WORLD_SCHEMA[3]
    .replace("('food', 'drink')", "('food', 'drink', 'book', 'toy')")
    .replace(
        "CHECK((identity IS NULL)",
        "depth REAL NOT NULL DEFAULT 0.9 CHECK(depth >= 0), CHECK((identity IS NULL)",
    ),
    "INSERT INTO object_memories SELECT * FROM previous_toy_memories",
    "DROP TABLE previous_toy_memories",
    WORLD_SCHEMA[4],
    "INSERT INTO object_memory_sources SELECT * FROM saved_toy_memory_sources",
    "DROP TABLE saved_toy_memory_sources",
)
