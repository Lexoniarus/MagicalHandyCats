# Cat behavior and presentation

The Cat host composes the retained gameplay owners into a continuous portrait
pet simulation. Python owns needs, action admission, movement, timers and effects.
Pixi renders admitted movement phases; DOM controls report actual input and
visible presentation. Purchased originals remain outside Git.

## Action admission and continuity

Unread speech cannot prevent necessary station visits. A visible-text receipt
still refers to one fully shown cue; it does not grant credit for hidden text.
Covering physical play cancels its unconfirmed unit and releases the station.
Already confirmed units remain credited exactly once. Old unit receipts cannot
complete a replacement episode.

Safe landing takes priority over interruption. Critical needs precede optional
activities. Within the same need class, relative urgency and waiting time decide
the next destination. Optional mouse and scratching-tree play alternate rather
than permanently preferring the mouse. Voluntary roaming starts after ten idle
seconds and uses 25--50-second dwell intervals. The exploration setting does not
disable necessary food or water intake.

## Game readiness and care pauses

The initial centrally configured admission gates are:

| Need | Block at or below | Release |
|---|---:|---:|
| Satiety | 70 | Above 70 |
| Hydration | 60 | Above 60 |
| Energy | 25 | At least 40 |
| Hygiene | 70 | Above 70 |

Low fun, social or affection do not prevent games. Refusal explains the actual
remaining care reasons. All blocked reasons must be resolved before resuming.

An existing game enters `care_pause` without settlement or a replacement episode.
Its private checkpoint, secrets, random state and remaining waits stay parked.
Room care, refilling and autonomous station visits remain available. Care speech
cannot advance or destroy the parked game player. `game_resume` explicitly
returns to the same game only after readiness has recovered.

## Cat naps

The Cat profile has no fixed human night window. Energy at or below 25 after
900 seconds without real input requests a nap; energy at or below 10 requests
rest immediately. Fatigue during a game care pause also requests rest. Menus and
game inputs count as real activity; polling and presentation receipts do not.

The cat lands safely and reaches the bed before entering sleep. A checked floor
point is the fallback. Tree platforms remain chill places unless a full sleeping
pose and transition are separately admitted. Automatic waking requires at least
4500 actually slept seconds and energy at least 40. At the retained 7.5 energy
per hour, recovery from 25 to 40 takes approximately two hours. Manual waking
keeps the existing 1800-second protection, without bypassing game readiness.

New saves enable the nap routine. Existing disabled settings remain disabled.
Migrated human main-sleep episodes retain slept time and manual protection but
lose their old clock-time wake target. Offline time uses the same thresholds,
real supplies and chronological boundaries; it grants no play reward.

## Movement and supports

The November 30 source/runtime audit found unnatural corridor travel, skipped
short playback beats and an unsuitable landing tail in this implementation.
[POCHI_ANIMATION_PLAN.md](POCHI_ANIMATION_PLAN.md) records the reviewed source
coverage and proposed replacement. The policy below describes the current code;
it is not visual acceptance of those movements.

The fixed floor remains 180 by 132, with projection
`screen = (x, 188 + depth - elevation)`. Body height never becomes floor depth.

Movement exports a versioned phase with an identity and authoritative path
samples. Jump preparation lasts 0.09 seconds. Frames 0--5 cover 0.54 seconds of
flight; frame 6 marks contact, and frames 6--11 cover 0.54 seconds of landing.
The original 64-pixel cells, pivot, silhouette and native sprite lift remain
unchanged. Rendering adds no second parabolic lift and cannot predict a phase
change before Python confirms it.

Admission checks the whole swept silhouette, platform slabs, ceilings and return
route. A resting pose fitting inside a narrow shelf does not prove a jump fits.
Unsafe narrow perch levels retain explicit metadata and an unavailable reason.
Every admitted level is available without progression locks. Both variants must
offer a visually checked upper chill destination with a reversible jump route.

Cancellation finishes an admitted airborne leg before selecting a new route.
Furniture changes wait for safe descent. Versioned checkpoints retain movement
phase, pending interruption and confirmed effects. Restart cannot replay an
effect or teleport an airborne cat to an unrelated support.

Legacy occupants of newly excluded niches receive a one-time checked exit in
the existing low resting pose, followed by an admitted exterior jump. An old
airborne position with no provable exit keeps its exact location and progress
and exposes an explicit recovery control. Only that user action may relocate
the cat to a checked floor point; it does not reset supplies, needs or rewards.

## Presentation and evidence

Speech follows the rendered alpha bounds after bowl, bed, mirror and platform
transforms. Text, emote and accent are independent of sequence ownership.
The original fifteen Aiko/Kenney emotes are byte-preserved. Their existing frame
and tail are not wrapped in a second bubble. Body actions, persistent mood and
temporary expression remain distinct.

CatUI ear frames, cat bars, square/paw controls, navigation and the original cat
PLAY button replace the repeated pill treatment. German live labels do not
stretch baked source labels. Touch targets are at least 44 pixels.

Acceptance combines deterministic backend/checkpoint tests, frontend phase and
receipt tests, and actual packaged Chromium/WebKit captures in CI. Local game
services are not started. Physical phone/iPad acceptance remains a separate
device record. The absent game-dev CLI is not installed or claimed as evidence.
CI care/refusal fixtures are synthetic SQLite saves seeded into isolated browser
contexts. They live outside the published site directory and add no runtime
debug command or fixture database to the game distribution.
