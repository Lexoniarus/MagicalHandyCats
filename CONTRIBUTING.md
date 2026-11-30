# Contributing to MagicalHandyCats

MagicalHandyCats inherits Aiko's existing core, object-oriented architecture and
engineering standards. The cat frontend and product-specific content are adapted
around that core. The repository contains the derived Python backend and its
portrait Pixi/Pyodide PWA. See docs/PWA_DELIVERY.md for the complete-game
distribution boundary and automated versus physical-device acceptance.

## Source of the standards

The baseline is Aiko Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e`.
The following source documents define the inherited conventions:

- [Contributing guide](https://github.com/Lexoniarus/aiko-desktop-pet/blob/172309c77f2d71f99970aade8c47f2c345a8bb1e/CONTRIBUTING.md)
- [Architecture and ownership](https://github.com/Lexoniarus/aiko-desktop-pet/blob/172309c77f2d71f99970aade8c47f2c345a8bb1e/docs/ARCHITECTURE.md)
- [Development workflow](https://github.com/Lexoniarus/aiko-desktop-pet/blob/172309c77f2d71f99970aade8c47f2c345a8bb1e/docs/GITHUB_WORKFLOW.md)
- [Testing guide](https://github.com/Lexoniarus/aiko-desktop-pet/blob/172309c77f2d71f99970aade8c47f2c345a8bb1e/docs/TESTING.md)
- [Python quality configuration](https://github.com/Lexoniarus/aiko-desktop-pet/blob/172309c77f2d71f99970aade8c47f2c345a8bb1e/pyproject.toml)

Desktop-specific adapters are not a requirement for this phone frontend.
Their ownership, typing, testing and process-control principles still apply.

## Language

Write all project documentation in English, including README files, AGENTS.md,
plans, architecture guides, asset inventories and validation records.
Code identifiers, function and method names, comments, docstrings, test names,
commit messages, PR descriptions and repository metadata are English.

Only text addressed to players inside the application is German: UI labels,
in-game messages and authored dialogue. Keep that copy in the appropriate
content or localization owner. Domain decisions use language-neutral values;
presentation selects the German wording.

Existing vendor filenames and source directory paths remain unchanged.
They do not define a naming convention for new code.

## Object-oriented architecture

Use cohesive object-oriented responsibilities and explicit contracts.
Prefer actual ownership boundaries over arbitrary file or class size limits.
Preserve Aiko's pure policy functions and immutable value objects alongside
its stateful coordinators and adapters.

- PetState is the single mutable, persisted pet aggregate. Pure domain policies
  calculate immutable decisions; PetState commits their effects.
- Each mutable state and external side effect has one owner.
- Expose immutable snapshots and detached collections instead of mutable internals.
- Coordinate owners through typed application ports and named callbacks.
- Keep platform setup in composition roots and concrete adapters.
- Application rules must not manipulate UI widgets or depend on concrete browser,
  hardware or storage implementations.
- Keep dependency directions acyclic. Import definitions from canonical owners;
  do not recreate retired compatibility modules or forwarding facades.
- Preserve the single time, care, consumption and reward paths. The renderer
  displays committed results and does not duplicate domain calculations.
- Keep localized wording, artwork, animation selection and product content
  separate from state transitions.

The [core transfer plan](docs/REUSE_PLAN.md) applies these principles to the
existing Shared Room PWA owners.

## Naming, formatting and typing

Use descriptive English identifiers and English commit messages.
Apply PEP 8 whitespace, blank lines, import ordering and naming conventions.
Python lines use an 88-character limit.

Carry over the applicable source quality gates when code is transferred:

- Ruff rules E, F, I, N and W, with preview enabled.
- Strict Mypy for application code and tools.
- Pyright across the applicable repository code, including tests.
- TypeScript checks and the established web formatting configuration.
- Architecture/import guards and cycle checks.

Tool versions must follow the pinned source configuration unless an upgrade is
separately justified. Preserve only exemptions required by actual transferred
code. The implemented backend checker is python tools/check.py; see
[the testing guide](docs/TESTING.md). Add TypeScript checks when the frontend
code is introduced.

## Tests and verification

Test behavior and effects, especially persistence, UI timing, transaction
boundaries and public imports. Name tests after the feature or behavior, rather
than the release introducing them. Preserve necessary legacy-format context
inside fixtures.

Use explicit timestamps, controlled clocks and deterministic schedulers for
gameplay timers, reading times, cooldowns, cancellation and phase ordering.
Keep real-time waits limited to checks that actually need a native event loop.

Use isolated temporary save paths and synthetic data. Preserve save snapshot,
revision, transaction and supported migration contracts. Tests must not read or
overwrite the user's personal Aiko or MagicalHandyCats progress.

Default local verification is headless. Native UI tests belong in the appropriate
CI environment or an explicitly authorized device/display session. They must not
open test windows on the user's primary display. Automated browser checks do not
replace actual phone, visual, animation or listening acceptance.

For documentation-only changes, check content, local links, source references,
formatting, scope and the staged diff. Application tests become relevant when
application code exists or a change affects it.

## Git and documentation workflow

1. Fetch and inspect the current branch, HEAD and unrelated local changes.
2. Use a focused feature, fix, docs or chore branch.
3. Keep source transfer, renaming and behavioral changes in separate cohesive
   commits with descriptive English messages.
4. Run the checks appropriate to the change and review the exact staged diff.
5. Open a PR to main and review its final changes. Required CI checks must pass
   before merging. A documentation-only repository may have no configured CI.
6. Never force-push or replace main history.

Keep current behavior, proposed work and historical evidence distinct.
Use English Markdown documents with clear titles, maintained links and a
canonical owner for each rule. Once release documentation exists, keep one
current Unreleased changelog section and archive completed plans.

## Sources, privacy and processes

Preserve original copyright and applicable license notices during core transfer.
Private full-resolution originals and authoring files remain outside Git.
Retain provenance for runtime assets and derive only the assets needed for an
authorized feature.

Never commit credentials, personal environment files, personal saves, raw logs,
private assets or generated installers. Review staged content as well as ignore
rules.

The user owns application/server lifecycle. Do not start background services,
restart servers or terminate user processes without explicit instruction.
Publishing source does not authorize deploying a PWA or replacing an update feed.
