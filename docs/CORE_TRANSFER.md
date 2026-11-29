# Core transfer and derivation

The backend derives from Aiko Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e`.
The user authorized core transfer, derivation and refactoring on November 29,
2026. The independent cat frontend remains future work.

## What was transferred

The initial dependency audit selected all Python rule modules in pet,
application, world and games, plus their transitive storage dependencies.
The initial extraction contained 234 Python modules, seven required data
resources, 68 regression-test modules and the original MIT license.

The initial extraction omitted the desktop host, Tk UI, browser host, TypeScript
frontend, image assets, Aiko's authored dialogue corpus, joke selection and
quiz questions. The algorithms for those retained capabilities remain
available where they belong in the core.

The functional completion subsequently selected portable game sequences,
reaction/story playback, social admission and book-reading coordination,
reviewed joke metadata, 200 general quiz questions, 96 neutral book entries,
and four infrastructure adapters. These are derived under interaction/ and
infrastructure/ rather than importing the old frontend or upstream checkout.
Original cat copy replaces personality framing. Source choreography requiring
Aiko body/hand clips is replaced with headless logical transitions.

Two portable presentation modules were subsequently retained for formatting
committed care outcomes and German object phrases.
[UPSTREAM_PROVENANCE.json](UPSTREAM_PROVENANCE.json) records each selected source
path and original SHA-256, its derived destination and removed adapter files.

## Changes made during derivation

- Renamed the package to magical_handy_cats and character-specific game roles to
  companion. Domain class names such as PetState and CareController remain.
- Changed the default save directory and environment key to MagicalHandyCats and
  MAGICAL_HANDY_CATS_SAVE_PATH.
- Assigned an independent SQLite application ID, 0x4D484353. The existing schema
  validator rejects an Aiko database before modifying its contents.
- Removed implicit artwork catalog loading from SQLite restoration and legacy
  import. Domain object definitions no longer require image files.
- Removed Aiko's asset path module, item-image loader, room-art layout loader and
  automatic panorama migration. Unsupported room geometry now requires an
  explicit product migration.
- Made quiz content loading require an explicit product catalogue. Existing quiz
  rules remain usable with supplied content.
- Replaced the authored dialogue corpus with a small original German cat book.
  Rewrote 37 care/wish messages while preserving their validated placeholders.
- Added a validated Pochi capability catalogue with references to the 19 inspected
  brown reference strips. It records native 64-pixel cells and leaves feeding
  without a clip.
- Added a headless CatSession composition using the original application router,
  care controller, state aggregate, time progression, read snapshots and SQLite
  transaction/revision contracts.

Source transfer, namespace derivation and behavioral/composition changes are
separate commits. This is a derived backend, not a copy of the full application.

## Current public host API

```python
from pathlib import Path

from magical_handy_cats.host.session import CatSession

session = CatSession.open(Path("local-data/cat.sqlite3"))
reply = session.perform_care("pet")
print(reply.text)
print(reply.snapshot.pet.affection)
```

Opening and reading a snapshot do not create a save. Mutating commands persist
before returning their reply. The host now exposes the functional backend surface documented in
[BACKEND_PARITY.md](BACKEND_PARITY.md), including all six game flows, content,
items, settings, wishes, lifecycle and reading protocols.

Dialogue returns an opaque completion receipt. Call acknowledge_dialogue only
after presenting its full sequence. The original core owns completion credit;
repeated or unknown receipts do not create another completion.

If persistence fails, one mutation remains pending. Further mutations are
blocked. retry_save persists that state without replaying the action or choosing
another dialogue. A stale revision remains a conflict; it never overwrites
another session's newer save.

## Deliberately unfinished product work

The source food catalogue, balance parameters and generic rule catalogues remain
the regression baseline. They do not establish a cat menu, diet or new care
mechanics. The public host supports the baseline feed/drink calculations and six game
sessions. This does not finalize cat diet, menu entries or visual actions.

The retained game and object rules are connected through the semantic host
surface. The new host starts no sensors and learns no computer activity. Online content
requires explicit opt-in; the previous human schedule is not imposed by default.
Fresh cat sessions disable automatic routine while the cat schedule is open.
Explicit opt-in uses the preserved Shared Room 23:00–08:00 routine.
Online social content starts only after durable opt-in and quota reservation.
Opening a session or reading snapshots starts no request.

The first original cat lines provide an integration foundation. A complete
dialogue rewrite and detailed personality remain product work.
Semantic item handover/inspection/intake is available. Spatial/touch room input,
timed cat animation playback, color-specific atlas crops, browser transport,
the portrait frontend, PWA packaging and publication remain future work.
Purchased artwork has not been copied into Git.

## Verification

The source-derived suite covers the existing care, time, friendship, emotional
state, wishes, object memory, games, codecs and schema behavior.
Additional integration tests cover:

- Independent SQLite identity and rejection of upstream saves without changes.
- Exactly-once elapsed time across ticks, care and reopening.
- Durable replies, save failures, explicit retry and stale writers.
- Original cat dialogue and acknowledgment of social completion.
- Frozen read models and owner-thread boundaries.
- Missing animation coverage and invalid Pochi references.
- Native-UI/upstream import isolation and independent save environment handling.
- A complete quiz round with an explicit synthetic product catalogue.

[TESTING.md](TESTING.md) describes executable checks.
Actual phone, visual, animation and listening acceptance remain open.
