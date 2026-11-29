# MagicalHandyCats working instructions

## Current scope

This repository currently contains planning only. The authorized setup consists
of the project directories, Git repository and planning documents. Do not start
application implementation, copy Aiko code or import runtime assets until the
user requests that work. A later explicit implementation request authorizes its
stated scope; no additional approval is implied by this file.

Read [the project plan](docs/PROJECT_PLAN.md),
[the reuse plan](docs/REUSE_PLAN.md) and
[the asset inventory](docs/ASSET_INVENTORY.md) before changing project direction.

## Product decisions

- Product name: MagicalHandyCats.
- Independent product, releases and saves. Its core may diverge from Aiko.
- One complete portrait room, with no horizontal or vertical scrolling or camera
  panning. Paginate menus when needed.
- Personality direction: cheeky and cute. Detailed behavior is still open.
- Rewrite dialogue and item use to match the cat and available artwork.
- Character family, final actions, games, audio and detailed care rules are open.

## Source and assets

Use Aiko Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e` as the planned baseline.
Do not substitute Aiko main or the 3D branch without assessing the change.
Keep provenance, relevant tests and applicable copyright/license notices when
code is imported. Record any selected later fixes individually.

Original purchased packs are in `D:\Dropbox\Cat Assets`. Do not modify them.
Private originals and authoring files stay outside Git. Import only the runtime
material needed for an explicitly requested feature, with source mappings.
Do not infer gameplay rules from the mere existence of an animation or UI icon.

## Engineering conventions

- Use descriptive English identifiers and commit messages, canonical imports,
  PEP 8, and explicit typed contracts.
- Preserve the source project's ownership principles: one owner for each mutable
  state or side effect, detached read models, and no duplicate care/time/reward
  calculation in the renderer.
- Keep domain logic independent of browser, drawing, native windows and storage.
- Plan Ruff E/F/I/N/W, an 88-character Python line limit, strict Mypy, Pyright,
  TypeScript checks and consistent formatting when the relevant code is added.
  This planning repository has no executable quality-tool setup yet.
- Verify behavior, persistence, transactions and public boundaries with meaningful
  tests. Keep documentation-only checks proportional.
- Use temporary test saves. Never read or write personal Aiko saves in tests.
- Use isolated commits for source transfer, renaming and behavioral changes.
- German planning and authored dialogue are appropriate here. Code and technical
  identifiers remain English.

## Processes and parallel work

The user starts application/server processes. Do not start background services,
restart servers, or terminate user processes without an explicit instruction.
Preserve unrelated work. Do not publish packages or change an update feed as a
side effect of saving source code. Never claim automated checks replace actual
phone, visual, animation or listening acceptance.
