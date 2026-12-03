"""Cat thirst, finite station supplies and atomic runtime extension storage."""

from .interaction_schema import INTERACTION_SCHEMA
from .relationship_schema import RELATIONSHIP_SCHEMA
from .wish_schema import WISH_SCHEMA

_OLD = "'satiety','energy','fun','social','affection'"
_SIX = _OLD + ",'hygiene'"
_SEVEN = _SIX + ",'hydration'"

CAT_STATION_SCHEMA = (
    "ALTER TABLE pet_state ADD COLUMN hydration REAL NOT NULL DEFAULT 75 "
    "CHECK(hydration BETWEEN 0 AND 100)",
    "ALTER TABLE pet_state ADD COLUMN hydration_since REAL DEFAULT NULL "
    "CHECK(hydration_since IS NULL OR hydration_since >= 0)",
    "ALTER TABLE pet_state ADD COLUMN food_intake_available_at REAL "
    "NOT NULL DEFAULT 0 CHECK(food_intake_available_at >= 0)",
    "ALTER TABLE pet_state ADD COLUMN water_intake_available_at REAL "
    "NOT NULL DEFAULT 0 CHECK(water_intake_available_at >= 0)",
    "ALTER TABLE need_exposure_buckets RENAME TO previous_cat_exposure",
    RELATIONSHIP_SCHEMA[2].replace(_OLD, _SEVEN),
    "INSERT INTO need_exposure_buckets SELECT * FROM previous_cat_exposure",
    "INSERT INTO need_exposure_buckets SELECT DISTINCT "
    "state_id,'hydration',start,width,0,0 FROM previous_cat_exposure",
    "DROP TABLE previous_cat_exposure",
    "ALTER TABLE poor_care_cursors RENAME TO previous_cat_cursors",
    INTERACTION_SCHEMA[2].replace(_OLD, _SEVEN),
    "INSERT INTO poor_care_cursors SELECT * FROM previous_cat_cursors",
    "INSERT INTO poor_care_cursors SELECT 'hydration',m.id,s.lived_seconds,"
    "0,0,s.lived_seconds,0,0,0,0 FROM moodlet_state m JOIN save_state s "
    "ON m.id=s.id WHERE m.poor_care_baseline IS NOT NULL",
    "DROP TABLE previous_cat_cursors",
    "CREATE TABLE previous_cat_wishes AS SELECT * FROM wish_instances",
    "CREATE TABLE previous_cat_rounds AS SELECT * FROM wish_round_receipts",
    "DROP TABLE wish_round_receipts",
    "DROP TABLE wish_instances",
    WISH_SCHEMA[1].replace(
        "'food', 'games', 'social', 'affection'",
        "'food', 'games', 'social', 'affection', 'water', 'physical_play'",
    ),
    WISH_SCHEMA[2],
    "INSERT INTO wish_instances SELECT * FROM previous_cat_wishes",
    "INSERT INTO wish_round_receipts SELECT * FROM previous_cat_rounds",
    "DROP TABLE previous_cat_rounds",
    "DROP TABLE previous_cat_wishes",
    "CREATE TABLE cat_stations (id INTEGER PRIMARY KEY CHECK(id = 1), "
    "payload TEXT NOT NULL)",
    "CREATE TABLE runtime_extension (key TEXT PRIMARY KEY, payload TEXT NOT NULL)",
)
