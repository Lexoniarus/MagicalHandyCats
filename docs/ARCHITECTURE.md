# Backend architecture and ownership

MagicalHandyCats retains Aiko's object-oriented core and composes an independent
cat host around it. A browser adapter projects that host into a portrait Pixi
room and DOM menus; TypeScript never owns pet simulation or rewards.

## Dependency direction

```mermaid
flowchart TD
    Host["host/CatSession composition"]
    Character["character/CatProfile and PochiCatalog"]
    Presentation["presentation German care formatting"]
    Application["application router, care, time and read snapshots"]
    Pet["pet/PetState and pure policies"]
    World["world object identity and physical state"]
    Games["games rule engines"]
    Storage["infrastructure SQLite and codecs"]
    Interaction["interaction game, speech and book timelines"]
    Host --> Interaction
    Interaction --> Application
    Interaction --> Games
    Interaction --> Pet
    Host --> Character
    Host --> Presentation
    Host --> Application
    Host --> Storage
    Character --> Pet
    Presentation --> Pet
    Application --> Pet
    Application --> World
    Application --> Games
    Pet --> Games
    Storage --> Application
    Storage --> Pet
    Storage --> World
```

Domain/application code does not depend on the host, character composition,
presentation, native windows or concrete storage.

## State owners

PetState is the one mutable pet aggregate. Its immutable checkpoint is replaced
through established transitions. Pure policies calculate effects; they do not
write a second pet state.

WorldState owns object identities, custody and physical state. ObjectMemory owns
learned facts separately. Existing coordinators handle care, interaction, wishes
and game experience. Retained capabilities remain available through the functional host composition documented in
[BACKEND_PARITY.md](BACKEND_PARITY.md).

CatSession owns composition, the last successful save revision and transient
pending replies. It holds the existing live aggregate rather than a parallel
simulation. The application router enforces its original command ownership.
The host also protects its read/persistence operations from cross-thread use.

SqliteStateStore owns database I/O and optimistic revision checks. It does not
advance time or keep another mutable pet. Its existing schema validator uses a
MagicalHandyCats application ID, so an Aiko database is not silently imported.

## Time and persistence

SessionClock supplies explicit wall, reaction-clock and elapsed-time readings.
SystemClock uses suspend-inclusive uptime on Windows and Linux; other hosts use
the core's explicit wall-clock fallback. ActiveSessionClock admits each elapsed
interval once. Care, games, items, contact and tick commands share that clock.
InteractionPlayback has a separate deterministic reading/timeline clock; a long
absence cannot fast-forward unseen presentation or replay physical actions.
PetSessionRestorer handles closed time through the existing core progression.

A successful browser mutation reply follows both its SQLite commit and an
IDBFS flush. Pet changes, stock, private game checkpoints and command receipts
are written together. Failed persistence
retains one pending state and blocks further input. retry_save writes it without
replaying effects. Stale writers cannot overwrite a newer revision.
HoroscopeCoordinator retains its source atomic rollback contract for provisional
reading history/credit: failed reading writes resume at the last durable cue,
rather than retaining rolled-back state as a pending command.
Provider reservations persist before dispatch and failed reservations forbid HTTP.

Read operations return frozen detached snapshots. Reading does not tick the pet
or create a database.

## Character content and presentation

CatProfile injects the original German dialogue book into PetMind.
Each session has its own dialogue rotation and RNG. Dialogue meaning is separate
from domain acceptance and from artwork.

PochiCatalog describes available source strips and action coverage.
It records 64-pixel source cells. The runtime manifest supplies all 19 clip
dispositions, provisional timings and exclusions. Food and water use the
accepted unchanged Happy-frame silhouette with explicit bowl contact anchors.
No image file is needed to instantiate or test the backend.

The retained care formatter displays committed effects using German copy.
Rule decisions and development identifiers remain language-neutral or English.
Full cat dialogue and behavior design remain separate product work.

## Frontend boundary

BrowserEndpoint validates finite commands and returns detached public views.
CatRoomClient serializes requests with stable installation/request identities.
The private bounded 256-result journal reconciles lost replies; unknown results
are never automatically replayed. DurableCommandQueue retains an applied result
while retrying only a failed flush. Document-lifetime Web Locks prevent
simultaneous writers. Browsers without that capability fail before opening the
save; expiring leases cannot safely fence a suspended writer.

The complete room stays visible without camera panning or scrolling. PortraitRoom
uses the canonical 180 by 132 floor, separate elevation and projection
`(x, 188 + depth - elevation)`. A deterministic visibility graph routes around
inflated furniture and movable items. PortraitSession moves canonical World
coordinates and owns station phases and reversible support transitions.
DOM overlays paginate long content and protect the playfield. VisibleReceipts
acknowledges only actually presented text, inspection, feedback and physical
play milestones. These callbacks validate episode identity and backend timing.

## Interaction owners

GameSessionCoordinator composes the six source sequences. GameExperienceCoordinator
alone settles durable pet effects. The headless effects adapter completes logical
card/drop/finale transitions; it does not claim a matching cat animation or consume
cosmetic food. Public game snapshots conceal dealer cards, code and quiz answers
until their source reveal phase.

CatContent composes source social coordination and HoroscopeCoordinator, with
injected worker/calculator ports. Source metadata and history remain intact.
ReactionPlayer owns serial speech. InteractionPlayback requires visible-text
acknowledgment and keeps optional game commentary independent of gameplay timers.

CatItems composes World custody, ObjectMemory inspection and ObjectConsumption.
PortraitItems connects physical placement, drag, subjective inspection, offering,
withholding, searching and consumption to these owners. Renderer callbacks do
not bypass custody, revision, contact or identification checks.

## Sixth-need extension

Hygiene uses the same aggregate, pure care transition, chronological progression,
read snapshot and SQLite transaction as the original five needs. It participates
in mood and bounded exposure/recovery rather than adding an independent timer or
reward path. See [HYGIENE.md](HYGIENE.md) for tuning and migration contracts.

## Cat care and recovery

Hydration is the seventh high-is-good need. CatStationCoordinator owns identified
food portions, water portions, shared direct/autonomous intake gates and bounded
physical play. The existing chronological progression visits actual boundary
times and consumes only reachable stocked portions while absent. It never grants
offline play rewards or refills supplies. Migration introduces hydration and
initial bowls once without applying historical thirst loss.

Versioned private game checkpoints retain deterministic seeds, action timing,
dialogue rotation and reward progress. Named phases rebuild timeline callbacks;
callbacks themselves are never serialized. Public views continue to conceal
cards, codes and answers until their actual reveal phase. Restoring or suspending
a game cannot finish it or award another result.
Sleep also freezes the game clock. A narrow in-game wake command applies the
existing waking policy without canceling the shared player or game checkpoint.
