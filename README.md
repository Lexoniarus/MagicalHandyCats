# MagicalHandyCats

MagicalHandyCats is a standalone cat companion project that retains the
existing core from Aiko's Shared Room PWA and provide a new cat frontend.
The complete room stays visible in portrait orientation on a phone. The room,
controls and menus require neither horizontal nor vertical scrolling.

The selected cat family is ToffeeCraft Pochi with native 64 by 64 pixel frames.
The cat's personality direction is cheeky and cute. Dialogue, item use and
specific behavior will be adapted to the cat and the available artwork.

## Project status

As of November 29, 2026, the repository contains the derived headless backend.
The existing care, time, relationship, wish, object and game rules are retained
with relevant storage dependencies and regression tests. The cat host has its
own dialogue source, save identity and Pochi capability configuration.

Runtime dependencies are pinned in requirements.txt; development checks use
requirements-dev.txt. See [third-party notices](THIRD_PARTY_NOTICES.md).

See [the transfer record](docs/CORE_TRANSFER.md),
[backend architecture](docs/ARCHITECTURE.md) and [testing](docs/TESTING.md).
The [backend parity record](docs/BACKEND_PARITY.md) documents complete game,
social, horoscope, care, wish and persistence flows.
[Hygiene](docs/HYGIENE.md) is implemented as a sixth need, with grooming,
care-quality effects and versioned save migration. The visible portrait frontend, asset-specific item/feeding interaction
design, timed animation playback and PWA delivery remain future work. Purchased artwork is not in Git.

## Engineering standards and language

The project inherits Aiko's object-oriented architecture, ownership rules,
coding standards, testing practices and documentation conventions.
Documentation, comments, code identifiers, function and method names, tests,
commit messages and development metadata are written in English.
Only player-facing in-game text, dialogue and UI copy are written in German.

[CONTRIBUTING.md](CONTRIBUTING.md) defines the inherited engineering standards.
[AGENTS.md](AGENTS.md) applies them to agent work and records the current scope.

## Planning documents

- [Project plan](docs/PROJECT_PLAN.md): decisions, workspace layout, delivery
  phases, open questions and acceptance criteria.
- [Asset inventory](docs/ASSET_INVENTORY.md): inspected packs, animation sheets,
  backgrounds, limitations and source checksums.
- [ToffeeCraft source mapping](docs/ASSET_SOURCES.md): product pages, developer
  logs, verified Pochi duplicates and native resolution.
- [Core transfer and frontend adaptation](docs/REUSE_PLAN.md): existing owners,
  preserved contracts and required cat-specific changes.

## Workspace layout

```text
E:\MagicalHandyCats\
├── MagicalHandyCats\    Git repository
├── lokale-daten\        Private sources, inspection and review material
└── builds\              Generated test packages outside Git
```

Original purchased packs remain in `D:\Dropbox\Cat Assets`.
Existing local directory and vendor filenames are preserved as source paths.

## Source baseline

The transfer source is
[Aiko Shared Room PWA at commit 172309c7](https://github.com/Lexoniarus/aiko-desktop-pet/tree/172309c77f2d71f99970aade8c47f2c345a8bb1e),
branch `feature/shared-room-pwa`.

The transfer preserves the existing core and its relevant tests. Cat-specific
content, presentation and behavior changes are tracked separately.
MagicalHandyCats has independent saves and releases; its core may evolve
independently after the transfer.
