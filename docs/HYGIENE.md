# Hygiene and grooming

Implemented as the sixth backend need on November 29, 2026. This is an explicit
MagicalHandyCats extension of the retained Shared Room core.

## Initial balance

The values below are initial tuning parameters in `data/balance.json`.

| Parameter | Value |
|---|---|
| Range | 0–100; higher means cleaner |
| New pet / missing legacy value | 75 |
| Awake loss | 2 points per elapsed hour |
| Sleeping loss | 0.5 points per elapsed hour |
| Low-hygiene condition | 30 or below |
| Grooming gain | 35 points, clamped to 100 |
| Grooming energy cost | 2 points, clamped at zero |
| Already sufficiently clean | 90 or above |

The balance parser rejects impossible gains, invalid thresholds and sleep decay
above awake decay. Values can be tuned independently of presentation or assets.

## State and care ownership

`PetState` remains the only mutable pet aggregate. `PetValues`, `NeedLevels` and
the immutable read snapshot carry hygiene. Checkpoints, cloning, forecasts,
consumption preparation and care transitions preserve the sixth value.

```python
reply = session.perform_care("groom")
print(reply.snapshot.pet.hygiene)
```

`plan_care_action` calculates the change; the aggregate commits it through the
existing care controller/router. The semantic outcomes are `groomed`,
`groom_satisfied` and `groom_sleeping`.

Successful personal grooming spends energy, renews accepted contact and records
one pleasant grooming experience in the existing bounded care evidence. It gives
no instant numerical mood or friendship bonus. Repeating grooming at 90 or above
changes no needs, spends no energy and creates no further accepted-care evidence.
Sleeping cats refuse grooming without waking or losing energy.

The German cat replies and care-request wording have their own content entries.
The action does not select a Pochi clip: `CareReply.animation` is `None` for
accepted grooming. A future presentation adapter must map the actual available
assets and milestones separately.

## Time, mood and care quality

Hygiene decays inside the existing chronological need progression. Care, games,
ticks, sleep, suspended time and closed-app restoration use the same elapsed
clock. No additional hygiene timer, background process or mutable state exists.
The existing boundary solver handles hygiene reaching zero and crossing care
recovery thresholds.

Hygiene participates in mood targets and shortage ceilings alongside the other
five needs. The per-need weight changes from 0.16 to 0.8/6, preserving the existing
maximum need-only mood contribution of 80 and the all-75 target of 60. Mood still
approaches its target over time; grooming does not create an instant mood jump.

Prolonged critical/zero hygiene enters the same bounded exposure history as the
other needs. It can qualify the negative `unkempt` Moodlet, with irritated
direction and the existing three-stage poor-care/recovery rules. Grooming is a
helpful interaction for that family; stable recovery still requires sufficient
hygiene over time. Care-quality and emotional contributions continue through
the existing relationship policy and caps.

Low hygiene also appears as `LOW_HYGIENE`, the `NEEDS_GROOMING` status hint and a
gentle `care_request_groom` request. The isolated forecast includes hygiene and
returns at most four care warnings, retaining the existing food/rest/social
messages as well. Grounded conversation can refer to an actual
unkempt episode. Dedicated wish types and their selection rules are unchanged
in this increment.

## Persistence and migration

The independent MagicalHandyCats SQLite application ID stays `0x4D484353`.
Schema version 8 adds the bounded non-null hygiene column and rebuilds the two
per-need evidence tables to support six named needs. Earlier migrations and
their five-need DDL remain unchanged.

Upgrading a version-seven save initializes hygiene to 75 at its stored
checkpoint. The normal closed-time calculation then applies when a session is
restored. Existing five-need exposure amounts are retained; historical hygiene
critical/zero amounts are initialized to zero. The new poor-care processing
cursor starts at the stored elapsed endpoint without a handled or exposed claim.

The existing migration owner creates a version-seven backup before upgrading.
DDL, rows, migration history and schema version change in one transaction. A
failure rolls back to the old database. Save revisions and other session owners
are preserved; normal later writes retain optimistic conflict protection.

Relationship JSON now writes version 2 with six duration values. Version 1 with
five values remains readable and adds a zero hygiene history. Old poor-care JSON
can omit its hygiene cursor; current SQLite rows must contain all six cursors
when evidence is initialized. The strict legacy importer defaults missing
hygiene while rejecting invalid present values. Present invalid current saved
values cannot silently replace valid progress.

Failed grooming saves retain one pending state. `retry_save()` writes it without
repeating the hygiene gain, energy cost or care experience. Reopening does not
replay that action or consume elapsed hygiene twice.

## Verification

Hygiene tests exercise pure decisions, six-need snapshots, limits, sleep refusal,
elapsed decay, mood/advice, care exposure/recovery, accepted-care evidence,
legacy defaults, actual SQLite migration/backup/rollback, corrupted cursors,
invalid writes, save retry and closed-time restoration. The inherited regression
fixtures now explicitly model six needs and retain old-format migration cases.

The portrait frontend, visual care interaction, actual animation mapping and
device acceptance remain future work.
