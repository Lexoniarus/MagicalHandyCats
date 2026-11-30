# MagicalHandyCats agent instructions

## Current scope

The user has authorized the complete portrait Cat PWA, backend integration,
existing-asset admission, clean feature-branch commits, push, PR and GitHub Pages
mobile preview. No merge to main or further asset generation is required.
See docs/PWA_DELIVERY.md for the approved distribution boundary. Keep unrelated
work and private purchased originals untouched.

Read [CONTRIBUTING.md](CONTRIBUTING.md),
[the project plan](docs/PROJECT_PLAN.md),
[the core transfer plan](docs/REUSE_PLAN.md) and
[the asset inventory](docs/ASSET_INVENTORY.md) and
[the source mapping](docs/ASSET_SOURCES.md) before changing project direction.

## Inherited Aiko standards

Aiko's coding standards and object-oriented architecture apply here.
CONTRIBUTING.md is the canonical local guide for these inherited standards.

- Write all documentation, comments, docstrings, identifiers, function and method
  names, tests, commit messages, PR text and development metadata in English.
  Only player-facing in-game text, dialogue and UI copy are German.
  Preserve existing vendor filenames and local source paths when citing them.
- Model cohesive responsibilities with object-oriented owners, explicit typed
  interfaces and named callbacks. Keep pure domain policies and immutable value
  objects where they belong in Aiko's design.
- Keep one owner per mutable state or external side effect. PetState remains the
  single mutable pet aggregate; immutable decisions are applied by that owner.
- Preserve encapsulation, detached read models, canonical imports and acyclic
  dependency boundaries. Import directly from the package owning a definition.
- Keep domain and application rules independent of concrete UI, browser, drawing,
  native windows, OS sensors and disk-I/O implementations.
- Preserve the existing core instead of recreating selected rules in a new
  simulation. Keep one time progression, consumption and reward calculation.
- Use PEP 8, descriptive English names, an 88-character Python line limit,
  Ruff E/F/I/N/W with preview enabled, strict Mypy, Pyright, TypeScript checks and
  consistent formatting. Bring the applicable source configurations and
  architecture guards across when code transfer is authorized.
- Preserve meaningful behavior, persistence, timing and public-boundary tests.
  Name tests by behavior. Use controlled clocks and temporary saves.
- Work in focused branches and cohesive English commits. Follow the PR/review
  workflow in CONTRIBUTING.md; never force-push main.

These standards are active. Run python tools/check.py for the implemented
backend gates and headless tests. Read docs/CORE_TRANSFER.md, docs/ARCHITECTURE.md
and docs/TESTING.md for current implementation and verification boundaries.

## Product decisions

- Product name: MagicalHandyCats.
- Retain Aiko's existing core from the Shared Room PWA baseline.
- Independent product, releases and saves; the core may subsequently diverge.
- One complete portrait room, with no horizontal or vertical scrolling, camera
  panning or camera following. Paginate menus when needed.
- Personality direction: cheeky and cute. Detailed behavior remains open.
- Rewrite dialogue and adapt item use and behavior to the cat and available art.
- Character family: ToffeeCraft Pochi, using native 64 by 64 pixel cat frames.
  Keep the selected pink portrait room, original Catroompaid furniture,
  measured contact poses and CatUI. Do not substitute frontal furniture.
- The current planning target uses all 19 Pochi clips meaningfully in everyday
  and play behavior. See docs/CAT_EVERYDAY_AND_TOY_PLAN.md. The user permits
  existing-art edits for a concrete useful purpose, including cleaning Dead1
  for a playful flop; no AI asset generation is authorized. Do not count an
  exported file or token pose as a finished animated behavior. Report any
  visually unconvincing candidate explicitly rather than importing it by count.

## Source and assets

Use Aiko Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e` as the transfer baseline.
Do not substitute Aiko main or the 3D branch without assessing the change.
Record source provenance, preserve relevant tests and retain applicable
copyright and license notices. Record any selected later fixes individually.

Original purchased packs are in `D:\Dropbox\Cat Assets`. Do not modify them.
Private originals and authoring files stay outside Git. Import only runtime
material needed for an authorized feature, with source mappings.
Do not infer gameplay rules from the existence of an animation or UI icon.

## Processes and parallel work

The user starts application/server processes. Do not start background services,
restart servers or terminate user processes without an explicit instruction.
Preserve unrelated work. Use temporary test saves; never use personal Aiko saves.
Keep secrets, private source assets, databases, logs and generated builds out of
Git, and review staged changes as well as ignore rules.

Publication requires explicit scope; the current complete-game mobile preview
is authorized. Never publish original sheets or an assets-only package.
Report automated checks separately from actual phone, visual, animation and
listening acceptance. Native UI tests must not open windows on the user's primary
display; use headless verification or explicitly authorized device testing.
