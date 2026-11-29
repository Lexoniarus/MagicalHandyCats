# Backend architecture and ownership

MagicalHandyCats retains Aiko's object-oriented core and composes an independent
headless cat host around it. The visible portrait frontend has not been built.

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
and game experience. Retained capabilities remain available while the initial
cat host exposes only its implemented interactions.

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
interval once. Care and tick commands share that clock.
PetSessionRestorer handles closed time through the existing core progression.

A successful mutation reply follows the SQLite commit. Failed persistence
retains one pending state and blocks further input. retry_save writes it without
replaying effects. Stale writers cannot overwrite a newer revision.

Read operations return frozen detached snapshots. Reading does not tick the pet
or create a database.

## Character content and presentation

CatProfile injects the original German dialogue book into PetMind.
Each session has its own dialogue rotation and RNG. Dialogue meaning is separate
from domain acceptance and from artwork.

PochiCatalog describes available source strips and action coverage.
It records 64-pixel source cells without inventing frame durations, missing
poses or verified color-atlas crops. Feeding has no assigned animation.
No image file is needed to instantiate or test the backend.

The retained care formatter displays committed effects using German copy.
Rule decisions and development identifiers remain language-neutral or English.
Full cat dialogue and behavior design remain separate product work.

## Frontend boundary

A future frontend consumes snapshots and sends commands to the host.
It must not recalculate needs, elapsed time, consumption, wishes or rewards.
It must acknowledge dialogue only after the associated content is presented.

The future room remains fully visible in portrait orientation, without camera
panning or scrolling. Geometry, item use and timed animation events still need
their explicitly designed adapters.
