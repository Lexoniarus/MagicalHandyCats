# MagicalHandyCats core transfer and frontend adaptation

Source:
[Aiko Shared Room PWA at commit 172309c7](https://github.com/Lexoniarus/aiko-desktop-pet/tree/172309c77f2d71f99970aade8c47f2c345a8bb1e),
branch `feature/shared-room-pwa`.
Source paths below refer to that snapshot. The derived backend is implemented
under magical_handy_cats; [CORE_TRANSFER.md](CORE_TRANSFER.md) records the actual
selection, changes and remaining boundaries. [BACKEND_PARITY.md](BACKEND_PARITY.md)
records the completed functional composition, including all six minigame flows,
reviewed jokes, social providers, quiz and horoscope content.
[HYGIENE.md](HYGIENE.md) records the implemented sixth need and save migration.
The visible portrait room remains a later stage.

The agreed direction is to retain the existing core and build the cat frontend
around it. Preserve its object-oriented architecture, coding standards, relevant
tests and behavioral baseline. Cat-specific content and behavior changes are
separate, explicit adaptations.

## Existing separation

The 2D PWA is already separated from the native desktop.
`pet/`, `application/`, `world/` and `games/` contain rule owners.
Portable game sequences, playback and read projections live in
`aiko_pet/frontend/`. Browser composition lives in `aiko_pet/browser/`.
The visible TypeScript frontend lives in `web/src/`.

Extraction commit `f3ea2add` organized portable frontend owners and communication
ports. This separation is an existing foundation.
The Python `frontend/` package coordinates rules, room state and playback as
well as presentation.

The browser runs the Python session through Pyodide in a worker.
BrowserEndpoint validates commands and returns detached snapshots.
The existing core remains the owner of simulation and game rules.

## Inherited engineering foundation

[CONTRIBUTING.md](../CONTRIBUTING.md) carries the source conventions forward.
Preserve one mutable pet aggregate, explicit state ownership, typed ports,
encapsulation, immutable projections, canonical imports and acyclic
dependencies. Core policies remain independent of concrete rendering, browser
and storage adapters.

Documentation, comments, identifiers, function and method names, tests, commits
and development metadata are English. Only player-facing dialogue, in-game
messages and UI copy are German.

Bring applicable lint, type, formatting and architecture checks across with
the code. Refactoring must preserve behavior unless a separate product change
explicitly defines the new behavior.

## Transfer by responsibility

| Existing area and owner | Retained foundation | Cat-specific adaptation |
|---|---|---|
| PetState, needs and progression in pet/ | Existing state and care rules, ownership and invariants | Define cat-specific values and interpretation as explicit changes |
| Relationships, Moodlets, wishes and memory | Existing mechanics and evidence handling | Rewrite content and map triggers to cat actions |
| application/ time and session coordination | One time progression and existing transaction boundaries | Compose product-specific adapters without duplicating or silently removing rules |
| games/ | Existing core game rules and tests | Decide which games the frontend exposes and how |
| infrastructure/sqlite and browser persistence | Consistent saves, revisions, transactions and restoration | Independent product storage and deliberate schema evolution |
| browser/bootstrap.py and endpoint.py | Composition and command transport | Load cat catalogs and compose the cat session |
| frontend/playback.py and shared game sequences | Timing and event processing | Map action clips and explicit completion events |
| frontend/room_session.py | Session coordination and links to existing rule owners | Replace character content, routine configuration and presentation mapping |
| frontend/room_runtime.py and room_environment.py | Object coordination, identity and perception contracts | Adapt dimensions, reach, anchors and item use |
| world/room_navigation.py | Existing source contracts and algorithmic reference | Replace radial room paths with navigation suited to the fixed room |
| web/src/bridge and platforms/browser | Worker transport, installation, offline packages and safe updates | Independent identity, storage names, German UI copy and package feed |
| web/src/room and ui | Applicable rendering/input helpers | New fixed room, cat presentation and controls |
| scripts/build_room_package.py | Verified runtime package construction | Replace Aiko image lists and character exports with cat sources |
| tests/ and web/tests/ | Core regression coverage and applicable integration guards | Adapt tests for intentional interface and presentation changes |

The independent frontend does not require native desktop windows or Aiko's
artwork. This platform boundary does not reduce the retained core to a new,
smaller simulation. Keep core capabilities while their frontend exposure remains
undecided.

## Concrete adaptation points

### Room and input

RoomCamera.ts implements panning, following and game framing.
The new portrait room uses a fixed view.
Replace radial panorama projection and its matching travel paths with the
agreed floor geometry and room mapping.

RoomUI.ts and ObjectDragController.ts depend directly on RoomView in the 2D
baseline. Define the explicit view and input contracts needed by the new
frontend.

load_room_layout() expects four named walls and camera-related properties.
The new room description should express the required geometry, furniture,
anchors and interaction surfaces without assuming a panoramic camera.

### Character and playback

Use native 64 by 64 ToffeeCraft Pochi frames, as established in the
[source mapping](ASSET_SOURCES.md). Color-sheet and individual-strip layouts
require explicit crop, ordering and anchor definitions. Pochi action gaps remain
product decisions; enlarged Mochi clips are not equivalent native Pochi sources.

browser/bootstrap.py loads the character catalog and make_aiko_mind().
Dialogue injection is already separate from PetMind; provide the cat's authored
German content through that boundary.

RoomLocomotion includes Aiko's step length, cadence and gaze/turn poses.
RoomPlayback and the session snapshot expect expression clips, held poses and
some concrete frames. Map these presentation assumptions to the cat catalog.

Core rules must not acquire arbitrary sprite-cell dependencies.
Animations report semantic events to the established owner; each domain effect
occurs once.

### Items and routine

RoomRuntime includes handover heights and sequences for holding, inspection and
personal transfers. Define cat feeding and toy interaction sequences explicitly.
Object identity, custody and confirmed consumption remain simulation-owned facts.

RoomRoutine sets a 23:00 to 08:00 sleep window in the source baseline.
Retain the sleep/routine machinery and decide cat-specific parameters later.
Naps, play phases and care behavior are still open product decisions.

### Independent PWA and saves

Retain package verification, staging, safe activation and offline startup.
Create independent product values for:

- Manifest identity, name, icons, scope and start address.
- Storage, cache and writer-lock identifiers.
- Save locations and product ownership of persisted data.
- Package identifiers, installation metadata and update destinations.
- Build and publication definitions.

A Git commit does not publish a PWA runtime.
MagicalHandyCats will use its own update feed. Importing personal Aiko saves is
not part of the current plan.

## Refactoring and transfer sequence

1. Transfer the existing core, its required dependencies and relevant tests,
   with source attribution and applicable notices.
2. Verify the inherited ownership, behavior and persistence baseline.
3. Rename product packages and imports in a separate change while retaining
   meaningful generic names such as PetState and CareController.
4. Connect the new frontend through explicit typed boundaries.
5. Introduce each agreed cat-specific behavioral change separately.

Use descriptive English names reflecting real responsibility.
Preserve existing pure policy functions and immutable values within the
object-oriented architecture. Do not add wrappers or duplicate classes solely
to rename an existing owner.

## Verification strategy

- Domain behavior: time, needs, relationships, wishes and action effects.
- Persistence: consistent state after reopening; no duplicate consumption or
  completion credit.
- Boundaries: valid commands, detached snapshots and acknowledgment after
  successful persistence.
- Animation: clips, ground anchors, events, cancellation and return to rest.
- Layout: the entire room, reachable actions, dialogue and menu pages, with no
  scrolling in either direction.
- PWA: independent storage, offline startup and safe update activation.
- Actual phone, visual, animation and any relevant audio acceptance.

Ruff, strict Mypy, Pyright, architecture guards and headless regression tests
are active through python tools/check.py. TypeScript checks belong to the later
frontend implementation. See [TESTING.md](TESTING.md).
