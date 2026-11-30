# Pochi animation audit and proposed revision

Status: planning, November 30, 2026. The two independent reviews inspected the
original Pochi pixels and the actual runtime paths. This document does not admit
new movement edges, change playback, or claim visual acceptance. Existing local
contact/attention fixes are separate work. This proposal uses existing art only;
none was generated.

The subsequent user decision requires meaningful uses for all 19 clips and
interactive mouse pursuit based on Aiko's object behavior. The current binding
proposal is [CAT_EVERYDAY_AND_TOY_PLAN.md](CAT_EVERYDAY_AND_TOY_PLAN.md), including
explicitly purposed existing-art edits. Earlier reserve/exclusion recommendations
are superseded; the source observations and jump defects below remain valid.

## Evidence and current gaps

The selected sources are the 19 brown Pochi strips, comprising 126 unchanged
64-by-64 cells. See [ASSET_SOURCES.md](ASSET_SOURCES.md) for their provenance and
the distinction from the smaller Mochi family. In particular, Mochi bathtub
artwork is not a missing Pochi clip that can simply be enabled.

Nine clips have runtime uses, six are exported without a normal trigger, and
four are reserved or excluded. An exported asset or manifest disposition does
not prove a reachable action. All 158 current authored dialogue reactions select
`idle`; station/motion projection accounts for most other visible clips.

| Source clip | Cells | Current reachable use |
|---|---:|---|
| Idle | 6 | Neutral room pose |
| Running | 6 | Floor routes |
| Jump | 12 | Bed/tree transitions |
| Sleeping | 4 | Confirmed sleep |
| Happy | 10 | Bowl contact, fixed frame 5 |
| Tickle | 4 | Accepted affection and grooming reaction |
| Chilling | 8 | Tree rest; grooming holds frame 0 |
| Attack | 7 | Mouse/tree play uses 0--4 |
| Dead2 | 5 | Low lying hold, mainly frame 4, and legacy exits |
| Excited | 3 | Exported, no normal trigger |
| Dance | 4 | Exported, no normal trigger |
| Surprised | 4 | Exported, no normal trigger |
| Box1 | 12 | Exported, no station |
| Box2 | 10 | Exported, no station |
| Box3 | 12 | Exported, no station |
| Crying | 4 | Reserved, not exported |
| Hurt | 8 | Excluded |
| Dead1 | 6 | Excluded |
| Dead | 1 | Excluded |

The source contains no authored frame timings, contact events or pivots.
Current timings and registration are implementation choices, not vendor facts.
Local diagnostic sheets were made only from existing pixels and remain outside
Git under `E:/MagicalHandyCats/lokale-daten/pochi-animation-audit-2026-11-30/`.

Verified source/code facts:

- Jump frames 0--4 already depict flight; there is no separate takeoff crouch.
  Frame 5 descends. Frame 6 first reaches the cell's bottom row, making it a
  first-contact candidate. Frames 7--9 compress/recover. Frames 10--11 rise
  again; frame 11 ends five native pixels above the 64-pixel baseline.
- Happy rows 56--63 are identical across all ten frames. The reviewed paw/rim
  pixels can therefore remain registered while face and tail animate. This is
  a relaxed bowl composition, not a newly discovered chewing/drinking clip.
- There is no dedicated climbing or grab-and-pull animation in these sources.
- The dialogue validator does not admit the new reaction clip names.
  `RoomPlayback.start_action()` ignores its duration argument, and the renderer
  does not enforce manifest `maxCycles`. Wiring extra names alone is insufficient.

## Why current tree travel looks wrong

`world/portrait_motion.py` currently constructs three straight segments:
horizontal departure, vertical lift, horizontal arrival. Velocity changes
instantly at 25% and 75%. Perch ascent projects through
`(73,277) -> (75.95,277) -> (75.95,168.6) -> (31.75,168.6)`.
This is an exterior clearance corridor, not an airborne arc. The sideways
velocities on one stair transition approach 487 logical pixels/second, compared
with the floor speed of 32. Segment-dependent facing also flips the cat in air.

Two independent playback problems compound this:

1. The 250 ms worker snapshot interval exceeds the 90 ms source-frame interval.
   Rendering is clamped to the current phase, so takeoff/contact can be skipped
   and the last flight image held while awaiting a landing snapshot.
2. Frames 6--11 are treated as stationary landing, although 10--11 lift again.

Whole-tree foreground overrides and phase-switched masks are an additional
code-supported risk. The current slab checks do not model every vertical post
or prove correct visible occlusion. The supplied CI `tree-flight` stills missed
the short flight; their filenames and passed phase assertions are not motion
acceptance evidence.

## Proposed movement contract

### Ground travel and supported turns

Keep the existing floor polygon, obstacle expansion, `x/depth/elevation` model
and fixed projection. Preserve the original Running pixels and one fixed pivot
per clip. A transition from standing to Running must keep the measured contact
location continuous; do not re-center individual cells or stretch the cat.

Running supports side/three-quarter travel, not new front/back views. Depth
travel uses the same admitted artwork. A required turn occurs while supported,
before launch; facing is fixed throughout each airborne leg. Floor corner
handling must stay inside the collision-free route rather than smoothing
through furniture.

### Directed jump recipes

Each direction needs its own measured launch/contact regions, permissible
poses, duration, silhouette envelope and return proof. A low bed hop, ascent
to the high perch and descent must not share one fixed-speed recipe.
Replace the currently undirected support adjacency with directed recipe
admission. A valid ascent must not automatically admit its reverse.

The intended visible sequence is:

1. Reach a checked launch point and orient while supported.
2. Briefly hold an existing supported pose; do not claim an authored crouch.
3. Play Jump 0--5 over a continuous trajectory with at most one apex and downward
   velocity at contact. A descent may have its apex at launch; do not force a
   preliminary upward hop. Horizontal/depth progression must not reverse in air.
4. Align the candidate contact frame 6 to the actual target surface.
5. Play 6--9 for contact/compression/recovery, then use a permitted stable pose.
6. Complete the station transition once, after the required safe settle.

Frames 10--11 remain out of the ordinary landing recipe. They may be used only
for an explicitly reviewed rebound. The trajectory must account for the native
pose's existing vertical movement without adding a blind second bob or
per-frame registration corrections. Timing values remain provisional until
the complete rendered sequences are reviewed at device scale.

### Tree geometry and route choices

The current stair lower/top supports share the same center and footprint. A
center-to-center ballistic ascent crosses the upper slab; the current outward
and inward detour avoids that slab by an unnatural in-air reversal. Replacing
the corridor with one parabola cannot preserve every existing edge.

Use this conservative evaluation order with the existing furniture:

| Destination/edge | First candidate to evaluate | Admission condition |
|---|---|---|
| Bed entry/exit | Independent low hop in each direction | Full entry, exit, rim mask and sleeping-pose transition |
| Perch top | Exterior floor launch to existing top contact, and separate descent | One continuous arc, no post/slab crossing, safe return |
| Stairs lower/top direct link | Re-measure valid edge contacts before retaining link | Both directions fit without aerial reversal or underside crossing |
| Stairs lower and top individually | Separate floor-to-platform arcs if direct link fails | Every directed leg independently proves contact and clearance |
| Stairs step | Dedicated transit recipe, or bypass on routes to larger platforms | Transit footprint, support and departure fit; no unsupported idle pose |
| Excluded perch base/lower/middle | Remain excluded from new visits | A separate low-entry/exit recipe would be needed |

An external floor hub at `(105,95,0)` is a concrete candidate for both trees.
Current floor-only checks confirm the point and the entry-to-hub walk segment
are clear. They do **not** prove any jump from that hub. Retain the measured
platform contacts first; change them only within proven existing surfaces.

Routing through the floor is the preferred fallback for an unconvincing direct
stacked-platform link, conditional on proving the separate arcs. No destination
may be silently removed, made progression-locked, or declared safe from its
static pose alone. If a required chill destination cannot be reached naturally
with the existing art/geometry, report that explicit remaining gap before
changing the product scope. Do not imitate climbing by sliding Running up a post.

### Timeline, rendering and effects

Python remains the sole owner of admission, world time, location, supplies,
contact effects and completion. Publish a versioned complete admitted leg,
not only its current phase: identity, directed supports, geometry, monotonic
elapsed time, phase boundaries, frame schedule, locked facing, contact/settle
events and spatial occlusion information.

The renderer can sample across boundaries of that already-admitted leg. It
cannot invent a subsequent route, grant care, finish a game or release furniture.
The proposed foreground lifecycle is:

1. **Planned:** Python validates the complete directed leg and assigns motion
   and episode identities.
2. **Armed:** The foreground renderer confirms the exact plan and textures are
   installed and the room is actually visible. Python has not yet authorized
   its movement clock to run.
3. **Running:** Python authorizes the start. The renderer uses one clock per
   motion identity over the full admitted timeline; repeated snapshots cannot
   restart a phase. Define clock synchronization and a bounded jitter budget
   before implementation, including how a delayed start response is handled.
4. **Awaiting visible settle:** Python has reached the checked destination and
   required settle time, but retains the leg until that foreground presentation
   reports its matching visible completion. Retaining the identity does not
   replay the completed trajectory. Interruption ends this receipt wait through
   the explicit safe cancellation/recovery policy.
5. **Complete:** Python checks both its own conditions and the fresh receipt,
   applies any pending visible-action effect once, and may select the next leg.

Receipts are scoped to the motion, action episode and presentation session;
duplicate, replaced or pre-reload receipts cannot complete another episode.
An acknowledgment alone never moves the world or grants an effect. Needs and
world time keep progressing while movement waits for presentation readiness.
Room visibility is stricter than document visibility: a covering DOM modal or
full-screen game also prevents a visible-completion receipt. Such coverage must
trigger the explicit presentation interruption/background policy, not leave a
leg waiting indefinitely while the user is in settings. Necessary backend care
and finite food/water consumption continue without hidden physical-play credit.

This start/finish protocol addresses late initial delivery and replacement by a
following leg. It cannot promise to display every frame after an arbitrary
browser stall. Foreground frame coverage requires an installed plan, visible
document, frame gaps below the shortest scheduled image duration and corrections
within the reviewed jitter budget. A clock correction must not cross an
unpresented scheduled beat. On violation, mark presentation interrupted;
do not fast-play missed poses, rewind the root or claim a complete viewing.

After hide/stall/reload, retain the authoritative checkpoint, invalidate old
visible receipts and finish only the remaining committed safe leg. The proposed
default cancels an unfinished visible care/play intention and settles safely,
without retroactive credit. Preserve every already-confirmed effect. Resume
from the actual checkpoint rather than replaying the jump from its beginning.

The existing chronological offline food/water owner remains separate from
foreground viewing receipts: it can consume real supplies while absent under
the approved rules. Offline travel uses the same intrinsic movement and settle
durations, excluding unbounded readiness/visible-receipt waits. It bypasses
foreground receipt gates, reconciles or cancels the old foreground episode once,
and retains effect identities without replaying its pending effect.
Offline physical play still grants no reward.

Reserve source and target occupancy through settle. New contact/talk requests
wait for a safe supported interruption point. A confirmed airborne leg finishes
safely; cancellation cannot teleport or grant an unconfirmed station effect.
Persist the new recipe version and interruption state, and migrate old motion
checkpoints without inventing an exit or repeating an effect.

Use spatial platform-front and post masks at actual crossings. Do not substitute
putting the entire cat above the entire tree for measured occlusion.

## Proposed action and reaction bindings

The canonical all-19-clip matrix and everyday/toy state machine are now in
[CAT_EVERYDAY_AND_TOY_PLAN.md](CAT_EVERYDAY_AND_TOY_PLAN.md). Those bindings replace
the former reserved surprise/box/injury-file policy through concrete fitting
uses, selected unchanged frames and explicitly reviewed editorial cleanup.
They do not assert that the currently excluded runtime assets are already used.

Retain these existing care/contact constraints during that work:

- Tap/talk occurs at a safe supported location with actor-bound speech; it does
  not walk to the brush.
- Brush contact keeps its measured Chilling pose; accepted affection is a
  separate bounded Tickle action without a brush object.
- Bowl contact preserves the reviewed complete silhouette and paw/rim pixels.
- Actual sleep follows committed sleep state, not merely an idle tired pose.
- Body reactions respect the support's exact permitted pose and held object.

Extend the existing `RoomPlayback` body-action owner with a bounded reaction
lifetime before adding dialogue bindings. Each episode needs its own ID, start,
selected sequence, cycle limit, expiration, interruption rule and permitted
return pose. Python owns this lifetime; the renderer samples its presentation
without a second completion/reward owner. Do not restart on each poll.
At the current provisional manifest timings, initial preview candidates are
Excited once for 420 ms, Dance once for 560 ms and Tickle once for 640 ms.
These are presentation durations, not additional rewards or cooldowns.

Use actual cat-context result semantics, not a generic player-win flag: a
competitive loss and a cooperative success are different. Suppress or expire
hidden reactions; do not accumulate celebrations behind a full-screen game or
delay the next user action to show them. Body reactions yield to locomotion,
sleep, station contact and held-object constraints. The six expression states,
17 mood states and authored emotes remain separate from body clips; do not
force a one-to-one mapping. The all-clip goal requires meaningful reachable
behaviors, not arbitrary clip rotation.
Reduced-motion mode suppresses optional body celebration and anticipation;
essential travel still needs a clear continuous safe arrival, not a teleport.

## Implementation order and acceptance

The following work is proposed, not completed by this audit:

1. Add behavioral regression cases for the observed corridor, timing, facing
   and reaction-lifetime gaps; preserve current saves and confirmed effects.
2. Define the complete-leg/start protocol, delayed update policy, bounded
   reaction contract and checkpoint migration. Review these before changing
   the renderer or admitting replacement edges.
3. Measure launch/contact candidates; prove directed geometry using the full
   original silhouette and furniture volumes. Keep collision and visual proof
   separate. Replace one tree's complete up/down sequence first.
4. Render that complete sequence, review it independently, then apply the same
   process to every admitted bed/tree direction. No blanket edge admission.
5. Enable Happy's complete sequence with unchanged bowl alignment; then wire
   the bounded everyday/play behaviors in CAT_EVERYDAY_AND_TOY_PLAN.md. Review
   every reinterpretation, box transition and selected-frame sequence explicitly.
6. Run persistence/interruption, browser and device acceptance before publishing
   a replacement candidate. This plan alone does not authorize claiming it live.

Required evidence includes:

- Complete ascent **and** descent for every admitted direction, including bed
  entry/exit and any step transit; continuous video at actual phone/iPad scale.
- Deterministic actual-renderer captures at preparation, launch, rising flight,
  apex, descending flight, first contact, compression and final pose. Capture
  from the rendering frame or a controlled timeline, not an asynchronous
  screenshot after observing a short-lived phase.
- Variable worker tick offsets and delayed replies, plus separate suspension,
  reload and cancellation scenarios. No phase-boundary hold caused by polling,
  midair facing flip, unexplained root jump or duplicate effect.
- Full silhouette clearance and visible platform/post overlap through the
  entire movement; a standing/lying still is insufficient.
- All ten Happy frames against both bowl variants with unchanged paw/rim pixels;
  accepted/refused care and reaction preemption; no buried or stale celebration.
- Final review by an agent other than the author and user visual review of the
  complete motion sequences. Green automated checks are separate evidence.

No local application service was started for this audit. The `game-dev` CLI and
`.game-dev/adapter.json` are absent, so no sealed Game Development Studio harness
run is claimed. CI or the published HTTPS candidate will provide browser runtime
evidence; local original-pixel inspection is not a substitute for that.

## Source entry points

- [Clip inventory](../magical_handy_cats/data/pochi.json) and
  [export policy](../tools/prepare_runtime_assets.py): selected native sources,
  provisional timing, exported frames, disposition and unused cycle metadata.
- [Dialogue validator](../magical_handy_cats/pet/mind/catalog.py),
  [dialogue data](../magical_handy_cats/data/dialogues/de/index.json) and
  [playback owner](../magical_handy_cats/interaction/room_playback.py): actual
  body reaction admission and lifetime gaps.
- [Spatial projection](../magical_handy_cats/host/session.py),
  [motion planning](../magical_handy_cats/world/portrait_motion.py) and
  [support geometry](../magical_handy_cats/data/portrait_room.json): currently
  selected station clips, corridor, contact/landing policy and measured supports.
- [Navigation](../magical_handy_cats/world/portrait_navigation.py),
  [spatial coordinator](../magical_handy_cats/host/portrait_session.py) and
  [offline route owner](../magical_handy_cats/host/offline_portrait.py): directed
  adjacency, leg handoff and shared route-duration work for the proposed change.
- [Motion sampling](../web/src/room/motion.ts),
  [renderer](../web/src/room/PortraitRoom.ts) and
  [worker client](../web/src/bridge/CatRoomClient.ts): phase clamping, facing,
  masking, cycle playback and snapshot cadence.

The current implementation remains described in
[CAT_BEHAVIOR.md](CAT_BEHAVIOR.md). Its old motion policy is the subject of this
revision, not an additional accepted target for the new implementation.

## Observed landing gap during update regression testing

The [November 30 push run](https://github.com/Lexoniarus/MagicalHandyCats/actions/runs/46422000543)
exposed a real presentation gap in the existing WebKit perch-ascent case. Its
continuous pre-click animation-frame sampler observed preparation and flight,
then the stationary tree-top pose without a landing phase. Endpoint/contact
checks passed; the same test passed on retry. That retry does not establish
reliable landing playback.

The renderer currently derives its phase directly from the latest worker
snapshot. Delayed or coalesced snapshots can replace flight with rest before an
intermediate landing is rendered. Preserve this observation as a regression for
the planned motion handoff above. The update/startup increment does not implement
that motion revision and must not claim complete visual jump acceptance.
