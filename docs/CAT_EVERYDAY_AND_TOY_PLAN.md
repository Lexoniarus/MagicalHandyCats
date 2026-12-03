# Pochi everyday animation and interactive toy plan

Status: implemented candidate, December 3, 2026. Backend owners and existing-art
derivatives now follow this design; native rendering and physical-device acceptance
are recorded separately in OOP_REFACTOR_STATUS.md and DELIVERY_STATUS.md.
The user requires meaningful uses for all 19 Pochi clips, including everyday
behavior. This replaces the earlier reserve/exclusion target in
[POCHI_ANIMATION_PLAN.md](POCHI_ANIMATION_PLAN.md). That audit's source facts and
movement defects remain valid.

The user permits editing an existing clip when a concrete useful function is
identified. Specifically, Dead1 is proposed as a playful side-flop after mouse
play; its red trace may be cleaned for that purpose. If the result does not
support that function convincingly, report the failed candidate rather than
importing it merely to complete a roster. No AI asset generation is planned.

## All 19 clips: meaningful, reachable bindings

Clip names describe vendor files, not gameplay health states. A meaningful
binding needs a real trigger, visible playback, measured support, exit and
interruption policy. An exported file or a token single-frame reference is not
completion. Using all clips does not require playing unsuitable frames in every
context. Preserve selected source pixels and full cell registration, except for
explicitly documented approved editorial cleanup.

All timing below is an initial preview proposal, not an artist-provided value.
Ordinary non-looping reactions end through the existing RoomPlayback owner,
not by leaving their last frame active indefinitely. Confirmed body-contact
actions and motion have priority over decorative reactions.

| Clip | Concrete everyday/game function | Source sequence and initial bound | Placement, entry and exit |
|---|---|---|---|
| Idle | Waiting, neutral contact and conversation | 0--5, loop while supported | Existing permitted standing/sitting support; actor-bound speech remains independent |
| Running | Walking, chasing the moving toy, retrieval and carrying it home | 0--5, tied to actual route; current 90 ms/frame is provisional | Floor path only, fixed foot registration and supported turns |
| Jump | Real ascent/descent between floor, bed and admitted tree platforms | 0--5 flight, 6--9 contact/settle; 10--11 only for a separately proved rebound | Directed measured trajectories; lock facing before launch; no vertical Running |
| Sleeping | Actual naps | 0--3, loop only while sleep is committed | Reach bed/checked sleep support, settle, sleep; wake into a permitted pose |
| Happy | Accepted eating/drinking with a moving face and tail | 0--9, initially 120 ms/frame for the existing 1.2-second intake | Existing reviewed bowl composition; identical bottom rows retain paw/rim registration |
| Tickle | Accepted belly rub/petting and brief relaxed play on the back | 0--3, initially one 640 ms cycle; held belly invitation is a separate episode | Wide checked floor patch; no brush required; measured transition into/out of belly-up pose |
| Chilling | Resting on the tree, watching the room, attentive inspection | 0--7, initially 260 ms/frame loop; brush contact continues to hold frame 0 | Only a support admitting the exact pose; no upright posture on lying-only niches |
| Attack | Pawing at the actual mouse and scratching the post | 0--4 at existing provisional 100 ms/frame, repeat only during qualified play | Target-relative measured paw contact; keep impact-mark frames 5--6 out of ordinary play |
| Excited | Anticipating an accepted play invitation or asking for play | 0--2 once, initial 420 ms | Awake clear floor pose before chase starts; skip if necessary care/motion takes priority |
| Surprised | First noticing an unexpectedly moving nearby toy or its reappearance | 0--3 once, initial 720 ms | Real sensory novelty, not every direction change; supported pause before following |
| Dance | Brief celebration after a genuinely positive completed play/game result | 0--3 once, initial 560 ms | Clear floor, room visible; cat-context result semantics; expire hidden/stale celebrations |
| Crying | Short theatrical disappointment after a visible unsuccessful toy-catch attempt | 0--3 once, initial 960 ms | Optional play reaction on safe floor, then rejoin or finish play; no withholding penalty or reward |
| Box1 | Active cardboard play: paws on the rim and looking around | 0--11 once, initial 2160 ms; bounded activity repetition | One real box activity at a reserved floor anchor; composite replaces regular cat and empty-box rendering |
| Box2 | Quietly sitting/chilling in the same box | 0--9, initial 1800 ms/cycle; bounded dwell | Same box anchor/scale as Box1/3; no sleep credit unless an actual fitting sleep action is admitted |
| Box3 | Hiding and peeking out of the same box | 0--11 once, initial 1920 ms | Same box episode; enter/exit through proved supported transitions |
| Hurt | Brief play-brake/back-away reaction when a toy sharply escapes the paw | Non-red frames 0--5,7 once; initial 90 ms/frame, 630 ms | Existing clean frames, no red flash 6; small checked floor motion, not a vertical hop |
| Dead1 | Playful side-flop after a short successful chase/play bout | Approved red-trace cleanup, 0--5 once; provisional 100 ms/frame plus short hold | Wide floor patch; preview reverse existing frames as recovery, explicitly not an authored stand-up clip |
| Dead2 | Deliberately lying down for a quiet awake break after activity | 0--4 once, initially 160 ms/frame, then permitted frame-4 rest | Measured low-rest footprint; preview reverse 4--0 for exit, not an authored stand-up claim |
| Dead | Belly-up invitation to stroke/play | Single existing belly-up pose held briefly, initial 2--4 s | Measured entry from compatible back/rolling posture, then Tickle if accepted or a checked recovery |

Crying, Surprised, the startled reaction and flop are infrequent context-bound
behaviors, not a reaction on every pointer sample. Their trigger/cooldown choice
belongs to the persisted behavior owner and central balance configuration.
No clip name creates illness, damage, death, hunger consumption or a relationship
penalty. New actual health mechanics are outside this plan.
Dead2's quiet break remains awake and grants no sleep or extra energy credit.
The Hurt subset has only the native small gait bob; its proposed brake is not
an authored airborne hop. Complete Happy playback changes cosmetic frame holds
to fit current intake time, without adding another consumption or station effect.

Dead1 needs an explicit visual checkpoint: the original has red pixels in
frames 1--5, so it cannot truthfully be called a clean flop unchanged. Preserve
private originals; derive a documented runtime variant with the existing
palette and source geometry. The measured red mask contains 109 pixels across
those frames; 53 touch transparency, including an external trail. Recoloring
alone could leave a brown trail, so inspect palette and alpha cleanup within
the documented mask while locking unaffected pixels. Preview forward 0--5,
brief hold, then reverse 4--0 as one recovery candidate. This is a proposed
reuse, not a vendor-authored get-up animation. Inspect every changed pixel,
full side-flop and recovery before admission. Do not count frame 0 alone as an
animated flop.

## Everyday selection and room placement

Keep the selected portrait room and furniture. The animation list does not add
19 permanent stations or fill the floor with more furniture.

Priority is: finish a committed safe airborne leg; necessary care/sleep;
accepted user interaction; same-instance toy return; then optional autonomous
play, box activity, tree chill and floor rest. An urgent need may interrupt toy
return through safe put-down plus a retained return obligation. Decorative
reaction requests never displace a contact pose, carried object or landing.

Optional everyday episodes are selected at existing decision/dwell boundaries,
not independently on every 250 ms poll. Persist the choice and event identity.
Do not chain all clips in a fixed demonstration loop or force every mood into
a separate body clip. Emotes, speech and persistent moods remain independent.
Reduced-motion mode suppresses optional acting without breaking care or travel.

Concrete spatial roles:

- **Bowls:** retain their reviewed front-right positions and Happy registration.
- **Bed/tree:** retain current furniture; apply independently proved directed
  jumps from the animation revision. Carry/return does not admit new tree jumps.
- **Mouse home:** preserve its existing front-left corner appearance. Measure
  the actual item ground anchor from sprite origin `[13,300]`, scale `0.4`.
  Its existing PNG is 52 by 33 pixels: a bottom-center source pivot `(26,33)`
  gives a visual-preserving floor-anchor candidate `(23.4,125.2,0)`. This is
  registration, not proof of a floor footprint or paw reach. The old cat station
  `(27.3,123.3)` and mouse-body contact screen point `(21,306.4)` are different
  coordinates. Do not substitute either for the object's home anchor.
- **Floor acting/rest:** reserve a genuinely clear patch fitting the full pose,
  including flop, belly-up and recovery; choose another patch or defer when
  occupied. Do not play these poses on narrow platforms or among the bowls.
- **Box:** use one placed box and one reserved footprint. Evaluate a cleared
  region near `(78,40,0)` as a candidate rather than a permanently blocking
  fixture. The full animated union is 37.8 by 32.9 logical pixels at scale 0.7,
  including Box2's tail. The earlier `(84,50,0)` candidate risks overlapping the
  bed and is not accepted. Entry/exit, object paths, brush activity, return
  access and both tree variants must be rechecked before accepting a position.

The three box strips contain both cat and cardboard. Exactly one cat and one
box must be visible. A matching empty-box source/crop or source-only derivation
is required for a convincing entry and exit; the carrier asset CatBoxes.png is
not this cardboard. Rows 44--60 are identical across all 34 box cells, providing
an exact front/base fragment, but the upper opening/flaps are not fully exposed.
No matching empty cardboard has been found. A source-fragment composition is
a proposed existing-art edit and needs review of the occluded interior; it is
not a recovered complete vendor image. Measure native box registration before
implementation and retain this as an explicit artwork-transition proof item.

## Mouse interaction: reuse the actual Aiko owners

The reference is Aiko Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e`, inspected directly in the local
Aiko repository. The transferred perception, intentions, custody and object
interaction owners are already present in Cats. Reuse and extend them; do not
build a second mouse-only world, perception, pathfinder or reward calculation.

| Responsibility | Existing owner / planned extension |
|---|---|
| Physical identity, revision, custody and location | WorldState; add one non-consumable mouse definition/instance |
| Seeing, close inspection, recognition and remembered place | ObjectAwareness, ObjectPerception, ObjectMemory; add explicit toy kind |
| Interest and goal | ObjectIntentions, ObjectBehaviorCoordinator; separate play curiosity from appetite |
| Approach, acquire, inspect, decide, use and put-down | ObjectInteractionCoordinator; typed play delegation analogous to reading |
| Chase route, retarget and safe interruption | PortraitSession; one retargetable floor movement episode |
| Play/return choreography | Subordinate typed toy-use executor within the enclosing interaction episode |
| Physical-play budget/cooldown | CatStationCoordinator; preserve one reward episode across handover |
| Need/wish effects | PetState only, through existing physical-play policy |
| Pointer capture and ordered commands | Existing frontend object input adapter and worker bridge |
| Source frames, measured attachments and visible receipts | PortraitRoom; no gameplay state mutation |

Current implementation gaps are concrete:

The use/intention completion contract also needs a typed non-consuming `played`
outcome. A completed toy episode is neither fake `consumed=True` nor a rejected
food episode represented only by `consumed=False`.

1. `room.mouse` is static room decoration, not a World object. Seed/migrate one
   persistent singleton instance once, then stop rendering its static duplicate.
   Keep home/version/singleton metadata outside the ephemeral play episode and
   exclude the singleton from generic cloneable item placement APIs.
2. Object capability/kind/decision paths currently support food, drink and books.
   Several non-book/non-drink fallbacks classify as food. Add explicit PLAY,
   toy recognition and non-consuming use before admitting the mouse.
3. Mouse play must never call ObjectConsumption begin/acknowledge/commit, become
   CONSUMED, enter food history, or grant satiety, hydration or food-handover credit.
4. Current behavior waits for non-resting items and interprets target removal
   through withholding. Intentional toy teasing needs a distinct pursuit mode
   with no inherited food-withholding/relationship penalty.
5. Current `_approach()` restarts `spatial.call()` after episodes; that is not
   live pursuit. Add retarget within one episode, not a call per pointer pixel.
6. Dynamic item drawing assumes `items.<definition>`, scale `0.7`, anchor
   `(0.5,1)`. Define mouse visual/socket metadata using the existing `room.mouse`
   texture at its measured `0.4` scale. Do not add duplicate manifest paths.
7. Resting objects become inflated obstacles. Derive an adjacent paw-contact
   pose from the actual target and apply a narrowly scoped target contact rule.
   Do not keep the fixed static station and also run a dynamic toy episode.
8. Current item persistence saves gesture bookkeeping, not the full play/return
   choreography; add versioned typed episode persistence.
9. Current play admission requires the static mouse station; spatial play
   presentation/completion excludes a moving route, and frontend visibility
   requires stationary Attack. Add typed Running chase evidence to all three
   boundaries while preserving stationary paw/scratch eligibility separately.
10. SQLite memory-kind constraints and identity codecs also admit only existing
    food/drink/book kinds. Add an actual toy migration, codec and localized name;
    changing a Python type alone cannot persist recognized toys.

## Concrete mouse state machine

### Interactive chase

`notice movement -> interested follow -> supported pursuit -> paw attempt ->
contact or miss -> continue pursuit / release / finish`

Dragging changes the toy target, never the cat position. The cat follows actual
floor paths at finite speed and stops/turns while supported. Replan only for a
meaningfully changed latest sensory-qualified target, using coalescing,
hysteresis and a measured stopping/contact distance. A new pointer coordinate
does not teleport the cat, restart animation, or change an airborne leg.

An unknown moving object can attract curiosity without being identified as a
mouse. Retain genuine close inspection/dwell evidence before recognition; no
identity is learned merely because the frontend knows which texture it drew.
Tracking that anonymous subject is sufficient for qualified chase time on the
first interaction. Formal identification is not a prerequisite or a reward.

Paw contact while the user still holds the toy does not steal custody. A quick
pull away may produce one bounded missed-catch/startled/pretend-disappointment
response if the visible event actually occurred. Ordinary chase changes do not
run a strong reaction every time.

### Release and handover

- **Ordinary floor drop:** the same instance becomes RESTING at a checked spot.
  Pochi may approach and continue independently if interested and ready.
- **Explicit accepted give:** on release within measured reach, transactionally
  transfer USER_HELD to PET_HELD, inspect if unknown, then start autonomous play.
- **Refused/invalid give:** keep/release the same object through the normal safe
  ownership path; no invented contact or personal reward.
- **Menu play:** retrieve the real mouse at its actual location. Do not use the
  existing menu-offer shortcut to teleport it next to the cat.
- **Automatic play:** select the same remembered mouse from real interest/fun
  policy, without spawning an object or requiring a user gesture.

### Autonomous play and return

`acquire/inspect -> short supported paw-play bouts -> collect same mouse ->
carry to home approach -> put down at home -> complete`

Independent play uses the real mouse's position and bounded checked movement,
not a duplicate static prop. A mouth carry requires a frame/socket overlay
review with Running; the existing generic held-item offset does not prove it.
The initial carry route is floor-only. Put the toy down safely before accepting
an optional tree/bed jump; carrying does not inherit admission from a cat-only
jump envelope.

WorldState is the sole custody owner: RESTING, USER_HELD and PET_HELD are mutually
exclusive. Put-down commits object position, portrait depth and the cat's own
remembered placement together. Return moves the same instance to its measured
corner; it does not hide/spawn it or disappear between snapshots.

If the corner becomes blocked, retain a pending return and use a checked safe
temporary placement if needed. Do not overwrite another object, hold up urgent
care, lose the toy or teleport through furniture. If the user takes the mouse,
their custody cancels old pursuit/return authority. Returning earns no reward.

Taking from a carrying cat is not currently implemented by drag_start, which
only takes a RESTING object. For the first version, request reclaim, finish the
committed safe leg, put the same mouse down at a checked supported handoff point,
then permit take_resting. While this is pending, expose that state and reject
premature drag attempts without transferring custody. If a direct PET_HELD to
USER_HELD handoff is later added, it must be a real World transition with revision
checks, never a renderer-only shortcut.

## Input ordering and persistence

Retain `object_drag_start/move/drop/cancel`. Each gesture has one ID and a
monotonic target sequence. Start acknowledgment precedes updates; coalesce
intermediate movement but await any in-flight update, send the final target,
then issue one terminal drop/cancel fence. Reject late moves after that fence.
Duplicate terminal requests reconcile idempotently rather than transferring
custody or granting rewards again. Use the pinned Aiko ObjectDragController
ordering pattern instead of retaining the current incomplete Cats barrier.

Pointer cancel, lost capture, blur, hidden document, covering menu and transport
failure converge on finite cleanup. Reserve origin/home or choose a checked
same-instance fallback if the old origin is occupied; never assume exact-origin
rollback is always possible. Keyboard/touch alternatives address the same
intents and at least 44-pixel controls.

Persist interaction ID, mouse instance/revision, home anchor/version, toy-use
phase, physical reward ID/counters, active time, participation, committed motion
and pending return. Do not persist pointer capture or replay an old gesture.
Use the existing SQLite transaction/journal/flush boundary for every mutation.

On suspension/reload, cancel stale user drag, safely reconcile held custody,
retain the same mouse and pending return, invalidate old presentation receipts,
and resume only remaining safe movement/cleanup when visible. No offline play
units are awarded. Existing chronological offline food/water continues through
its own approved owner; it cannot consume the toy.

Cold-load policy must account for the current World codec: it serializes
nonterminal items as RESTING ground objects and increments formerly held item
revisions. Serializing a toy episode beside those rows does not preserve exact
mouth-carry custody. The proposed first version deliberately reconciles the
interrupted toy to a checked same-instance floor placement plus pending return,
rather than claiming exact carrying-pose resumption. Save the prior logical toy
role, expected normalized instance/revision and last checked support/placement
reference atomically. Reconcile before autonomous/offline toy decisions, align
memory/revisions and invalidate old receipts. An airborne cat still finishes
its committed safe leg before a new placement; no unchecked drop into a slab.
Define the precise normalization/recovery order before implementation and test
both saved USER_HELD and PET_HELD cases. Non-toy load behavior stays with its
existing owner.

Keep intermediate normalized rows inside the startup reconciliation boundary,
not visible as a second floor mouse while a logical carry remains unresolved.
Validate singleton/PLAY definition, expected normalization version/revision,
home/geometry version, phase/custody combination and remaining admitted motion.
Retain confirmed reward counters and cooldown, discard old grips/visibility and
incomplete active units, and perform cleanup once through the existing World
owner. Unsupported airborne carry or a missing safe placement remains explicit
recovery_pending; do not invent a descent, respawn the mouse or reset its budget.

## Play reward contract

Chasing a moving toy is itself play; it must not require catching the toy first.
However pointer movement alone, passive viewing, identification, pickup, carrying
and return are not active play. Backend engagement needs the actual cat pursuing
a fresh perceived target on an admitted route, or actually performing its
supported paw-play recipe. Waiting at a blocked/unreachable target contributes
zero active seconds.

Accumulate only qualified visible active time, not wall time since a command.
Use the existing single CatStationCoordinator/PetState reward path and keep:

- At most two five-active-second units per physical-play session.
- Existing six base fun and 0.5 energy cost per completed unit, subject to
  retained limits/diminishing returns.
- Existing 0.6 social only for a completed genuinely joint unit.
- Shared 60-second play pause; no reset on handover or autonomous continuation.
- General play wishes only; no minigame victory or food credit.

Retain existing cooldown semantics: each completed unit sets the new-session
deadline, while a remaining second unit in the same episode may proceed without
calling start_play again. Handover cannot create a new start or change that
deadline. After the second unit, end reward-bearing pursuit even if the user
keeps the same drag alive; wait for release/cleanup and enforce the new-session
deadline rather than opening another budget from movement updates.

One cumulative reward episode spans joint chase and subsequent autonomous play.
At participation change, discard an incomplete joint unit without award and
start any remaining autonomous unit within the same total budget. Preserve
already completed units and awarded fun. Repeated handovers cannot reset the
budget or accumulate partial social credit. A completed return closes cleanup,
not a new reward opportunity.

Persist genuinely joint completed units separately from total units. Existing
PetState logic uses total previous units for both fun taper and a joint helpful
interaction threshold; prior autonomous units must not help a later joint unit
cross that threshold. Pass explicit joint progress through the same owner while
retaining the cumulative fun cap. Participation changes in either direction
advance control generation and do not recreate the reward session.

Generalize station contact into typed engagement (`station_contact` or `chase`)
without adding a second reward owner. Persist active seconds and a control
generation. Python records bounded eligible intervals with segment IDs, actual
route progress and episode/instance/generation references. The renderer confirms
visibility for those exact intervals; each confirmed interval contributes at
most its backend duration once. A client claim of five seconds is insufficient.
Completion retains stable episode/unit receipts and the durable save boundary.

Eligibility requires the real cat advancing on its checked floor pursuit,
fresh perceived/tracked target motion and actually visible cat/room/toy, or the
admitted supported paw-play recipe. A catch may change engagement kind without
resetting the unit. Entering waiting, unreachable, lost-target, hidden/menu or
care-interruption states discards an incomplete unit; do not bank 4.9 seconds
across pauses. Handover increments control generation and invalidates old
unconfirmed intervals. For example, one completed joint unit leaves at most
one autonomous unit after handover, with zero further social credit.

## Implementation order and acceptance

1. Review the clip matrix and complete critical source-only previews: cleaned
   flop/recovery, startled subset, belly-up entry/exit and the box activity.
2. Extend capability/kind/use dispatch and episode schemas; prove existing
   food/drink/book recognition and consumption unchanged.
3. Migrate the static mouse to one World instance with unchanged art/scale/home,
   measured contact/carry sockets and no static duplicate.
4. Add delegated play use, ordered drag, one retargetable floor episode and
   qualified active-time accounting.
5. Add same-instance handover/autoplay/return and persistence/recovery, retaining
   the one shared reward budget.
6. Connect all 19 bounded everyday bindings, respecting spatial/need priorities
   and the separately planned corrected jump timeline. Extend RoomPlayback with
   typed bounded body episodes: current start_action ignores duration and the
   renderer does not enforce maxCycles, so adding clip names alone is incomplete.
7. Independently review and test actual packaged complete sequences at phone and
   iPad scale before publication; green CPU checks alone are not acceptance.

Required scenarios include first discovery, known/unknown moving lure, fast
direction changes, unreachable target, airborne cat, contact/miss, ordinary
drop, accepted/refused handover, autonomous continuation, visible active-time
qualification, blocked home, user reclaim during return, pointer cancellation,
late/duplicate requests, second tab, save failure, hidden/reload and no offline
play credit. Old/new saves must show exactly one mouse with stable identity.

Every clip needs a reachable runtime test and a complete visible behavior
capture, not a manifest-presence test. Prove entry, action and exit, permitted
support/whole silhouette, bounded duration, interruption and unchanged confirmed
effects. If a proposed reinterpretation is visually unconvincing, report that
specific remaining gap rather than claiming all 19 are finished.

## Source entry points

- [Original clip policy](../tools/prepare_runtime_assets.py),
  [clip catalog](../magical_handy_cats/data/pochi.json) and
  [renderer](../web/src/room/PortraitRoom.ts).
- [World capabilities](../magical_handy_cats/world/contracts.py),
  [domain definitions](../magical_handy_cats/infrastructure/world_catalog.py),
  [perception](../magical_handy_cats/pet/mind/object_perception.py),
  [awareness](../magical_handy_cats/application/object_awareness.py) and
  [use decisions](../magical_handy_cats/pet/mind/object_decisions.py).
- [Object interaction](../magical_handy_cats/application/object_interaction.py),
  [custody](../magical_handy_cats/application/object_custody.py),
  [behavior](../magical_handy_cats/application/object_behavior.py),
  [portrait item adapter](../magical_handy_cats/host/portrait_items.py) and
  [semantic items](../magical_handy_cats/host/items.py).
- [Spatial owner](../magical_handy_cats/host/portrait_session.py),
  [physical-play owner](../magical_handy_cats/application/cat_stations.py),
  [PetState](../magical_handy_cats/pet/state.py) and
  [frontend input](../web/src/ui/CatFrontend.ts).
- [Prior source/runtime audit and jump proposal](POCHI_ANIMATION_PLAN.md).
- [World save normalization](../magical_handy_cats/infrastructure/world_codec.py),
  [SQLite object rows](../magical_handy_cats/infrastructure/sqlite/world_rows.py),
  [memory-kind schema](../magical_handy_cats/infrastructure/sqlite/room_grid_schema.py)
  and [memory codec](../magical_handy_cats/infrastructure/object_memory_codec.py).
