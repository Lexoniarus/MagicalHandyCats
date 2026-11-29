"""Version-eight additions; earlier delivered schema statements stay frozen."""

from .interaction_schema import INTERACTION_SCHEMA
from .relationship_schema import RELATIONSHIP_SCHEMA

_OLD_NEEDS = "'satiety','energy','fun','social','affection'"
_ALL_NEEDS = _OLD_NEEDS + ",'hygiene'"

HYGIENE_SCHEMA = (
    "ALTER TABLE pet_state ADD COLUMN hygiene REAL NOT NULL DEFAULT 75 "
    "CHECK(hygiene BETWEEN 0 AND 100)",
    "ALTER TABLE need_exposure_buckets RENAME TO previous_need_exposure_buckets",
    RELATIONSHIP_SCHEMA[2].replace(_OLD_NEEDS, _ALL_NEEDS),
    "INSERT INTO need_exposure_buckets SELECT * "
    "FROM previous_need_exposure_buckets",
    "INSERT INTO need_exposure_buckets "
    "SELECT DISTINCT state_id,'hygiene',start,width,0,0 "
    "FROM previous_need_exposure_buckets",
    "DROP TABLE previous_need_exposure_buckets",
    "ALTER TABLE poor_care_cursors RENAME TO previous_poor_care_cursors",
    INTERACTION_SCHEMA[2].replace(_OLD_NEEDS, _ALL_NEEDS),
    "INSERT INTO poor_care_cursors SELECT * FROM previous_poor_care_cursors",
    "INSERT INTO poor_care_cursors "
    "SELECT 'hygiene',m.id,s.lived_seconds,0,0,s.lived_seconds,0,0,0,0 "
    "FROM moodlet_state m JOIN save_state s ON m.id=s.id "
    "WHERE m.poor_care_baseline IS NOT NULL",
    "DROP TABLE previous_poor_care_cursors",
)
