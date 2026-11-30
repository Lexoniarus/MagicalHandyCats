# MagicalHandyCats project plan

As of November 30, 2026, the portrait PWA and its independent backend are
implemented. The current behavior increment adds explicit jumps, continuous
care arbitration, cat naps, resumable game-care pauses and native CatUI controls.
[CAT_BEHAVIOR.md](CAT_BEHAVIOR.md) defines those contracts;
[PWA_DELIVERY.md](PWA_DELIVERY.md) defines distribution and device acceptance.
The transfer history remains recorded in [CORE_TRANSFER.md](CORE_TRANSFER.md).
The phases below retain the original product roadmap and established decisions.

## Current backend increment

The user requested completion of the missing Shared Room backend capabilities
before hygiene and frontend work. The six minigame flows, reviewed joke stock,
provider coordination, quiz/book content, offline horoscope calculation,
reading/admission/completion, wishes, care, semantic items and lifecycle are now
connected to the existing owners. See [BACKEND_PARITY.md](BACKEND_PARITY.md) for
exact API coverage, tests and presentation boundaries.

Hygiene is now implemented as the sixth need, with configurable decay, a grooming
action, mood/care-quality effects and transactional save migration. The initial
balance and verification are recorded in [HYGIENE.md](HYGIENE.md).
The visible portrait room, asset milestones and PWA delivery follow later.

## Product and core continuity

MagicalHandyCats is an independent product with its own releases and saves.
It retains the existing core from Aiko Shared Room PWA, together with its
object-oriented architecture, coding standards, working instructions and
relevant tests. The core may evolve independently after the transfer.

The cat frontend, dialogue, item use and specific behavior will be adapted to
the available artwork. The transfer baseline preserves existing core
capabilities while product details are defined. Changes to behavior or feature
scope must be recorded separately from source transfer and renaming.

The selected cat family is ToffeeCraft Pochi, using native 64 by 64 pixel frames.
See the [source mapping](ASSET_SOURCES.md) for product and developer-log evidence.
The personality direction is cheeky and cute. Dialogue will be fully rewritten.
Further personality details, specific behavior and the use of spoken dialogue,
animal sounds or visual-only feedback remain open.
A separately maintained shared-core library is not planned for the initial
product setup.

## Engineering standards and language

[CONTRIBUTING.md](../CONTRIBUTING.md) carries Aiko's engineering standards into
this repository. [AGENTS.md](../AGENTS.md) applies them to agent work.

All project documentation, plans, comments, identifiers, function and method
names, tests, commit messages, PR text and development metadata are English.
Only player-facing in-game text, dialogue and UI copy are German.
Documentation stays in English even when it describes German runtime content.

Object-oriented ownership, explicit typed interfaces, encapsulation, immutable
read models, canonical imports and acyclic dependencies remain the foundation.
The simulation keeps one owner for time progression, care, consumption and
rewards. The frontend displays committed state.

## Fixed portrait room

The complete room stays visible on a phone. There is no horizontal or vertical
scrolling, camera panning or camera following. The cat moves within the fixed
room view.

The supplied 180 by 320 pixel backgrounds provide a suitable starting point.
Fit the entire room proportionally, without cropping or stretching it on
different phone aspect ratios. Additional screen space can hold controls or
decorative margins. Safe areas and changing browser chrome are part of layout
verification.

Controls, messages and menus fit inside the visible area. Larger selections use
pages or categories. Long dialogue uses readable text pages.

Describe the walkable floor separately from the background. Furniture and usable
items receive positions, ground anchors, obstacles and interaction points.
Sprite size and touch target size are separate concerns. Artwork showing a tall
scratching tower does not itself establish a climbing mechanic.

## Source baseline

The source is Aiko's 2D PWA on `feature/shared-room-pwa`, pinned to
`172309c77f2d71f99970aade8c47f2c345a8bb1e`.

The branch already contains portable Python presentation flows and a browser
adapter. Its core owns pet state, care, time, relationships, wishes, object
knowledge, interactions and game rules. Those owners and their contracts remain
the basis of MagicalHandyCats. Storage and offline PWA infrastructure carry over
with an independent product identity.

The [core transfer plan](REUSE_PLAN.md) identifies preserved responsibilities
and the concrete character, room and content adaptations.

Record the source commit, transferred paths, dependencies and applicable
notices. Keep source transfer, package renaming and behavioral changes in
separate commits. Assess any later fixes from the 3D branch individually.

## Workspace layout

```text
E:\MagicalHandyCats\
├── MagicalHandyCats\
│   ├── .git\
│   ├── AGENTS.md
│   ├── CONTRIBUTING.md
│   ├── README.md
│   └── docs\
│       ├── PROJECT_PLAN.md
│       ├── ASSET_INVENTORY.md
│       ├── ASSET_SOURCES.md
│       └── REUSE_PLAN.md
├── lokale-daten\
└── builds\
```

The inner directory is the Git repository. The sibling `lokale-daten`
directory holds private sources, inspection and review material; `builds`
holds generated test packages. Purchased originals remain in
`D:\Dropbox\Cat Assets`. Additional worktrees may sit beside the inner
repository when needed. Existing source path names remain unchanged.

## Planned delivery phases

### Phase 1 Define the character and supported actions

- Verify the required Pochi color variants and their actual clip definitions.
- Match desired actions against the available clips.
- Define initial actions, feedback, items and the dialogue direction.
- Identify each action's artwork, required sequence and missing material.
- Select a background and initial furniture for the fixed portrait room.

The result is an agreed character/frontend scope and an adaptation map for the
retained core. Assets alone do not define new needs, currencies or mechanics.

### Phase 2 Transfer the existing core and engineering foundation

The initial backend derivation is implemented. The transfer record identifies
retained owners, explicit refactors, available host operations and remaining
product adaptation work.

- Transfer the existing core, its required dependencies and relevant tests.
- Preserve the state owners, domain contracts and established behavior baseline.
- Carry over the applicable coding, typing, formatting and architecture guards.
- Record provenance and preserve applicable notices.
- Separate Aiko-specific content and concrete adapters from the retained core.
- Update package names, canonical imports and product identifiers.
- Establish independent save, cache, worker-lock and update identities.
- Verify core behavior, transactions and persistence with isolated tests.

The result is an independent core baseline ready for the cat frontend.
Character-specific changes follow as explicit adaptations; source transfer does
not silently remove capabilities or redefine domain rules.

### Phase 3 Integrate one complete interaction

- Display the entire fixed portrait room.
- Integrate one cat and the agreed initial clips.
- Connect one suitable item and one care action to the retained core.
- Connect input, state transition, semantic action event and visible feedback.
- Verify saving, closing and reopening with consistent state.

Phase 1 selects the initial item and care action. This phase does not preselect
feeding rules or a spoken-language feature.

### Phase 4 Adapt cat behavior and content

- Define cat-specific reactions and routine parameters.
- Rewrite dialogue and ground it in actual state and events.
- Adapt item use, wishes and object knowledge through their existing owners.
- Add the agreed furniture and animation coverage.
- Decide which existing games to expose and how to present them.
- Decide any audio feature separately.

### Phase 5 Verify phones and the PWA

- Check portrait aspect ratios, safe areas and visible browser chrome.
- Verify the entire room and all controls without scrolling in either direction.
- Check touch targets, dialogue pages and menu pages.
- Verify reopening, offline use and consistent saves.
- Verify independent package validation and safe update activation.
- Perform actual phone, visual, animation and any relevant audio acceptance.

## Preserved domain boundaries

The frontend must not duplicate needs, elapsed-time progression, consumption or
reward calculations. The simulation owns domain state. The frontend sends
commands and presents confirmed results.

A displayed clip does not automatically complete a care action. Semantic events
must match the actual action. Cat feeding requires an explicitly adapted
interaction instead of reusing Aiko's handover pose as its meaning.

Retain the existing sleep/routine machinery. Define cat-specific schedules and
naps later; the previous room's fixed human night schedule is not a finalized
cat behavior decision.

## Open product decisions

| Topic | Current status |
|---|---|
| Color variants | Selection and equivalent action coverage need verification |
| Personality | Cheeky and cute; specific reactions remain to be defined |
| Dialogue | Full rewrite; scope and expression style remain open |
| Audio | No audio files in the supplied packs; product use remains open |
| Care and routine | Retain the core mechanics; define cat-specific adaptations |
| Items | Match use to the available artwork and agreed actions |
| Games | Retain core rules; decide frontend exposure and presentation |
| Furnishing | Initial arrangement and later customization remain open |
| Publication | Independent app and releases; hosting and destination to be defined |

## Acceptance criteria

- The entire room and primary actions remain reachable without scrolling.
- Proportions, ground anchors, touch targets and draw order are correct.
- Offered actions have agreed behavior and supported artwork.
- Effects occur once and remain consistent after reopening.
- Dialogue matches the new character and actual state.
- The existing core and its object-oriented ownership are retained.
- Documentation and development artifacts are English; in-game and UI copy are
  German.
- App identity, saves and updates are independent from Aiko.
- Automated verification and actual device acceptance are recorded separately.

The asset review covers static images and file consistency. Playback acceptance
and verification of a running cat application remain future work.
