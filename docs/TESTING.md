# Verification

Runtime requirements pin pyjokes 0.8.3 and astronomy-engine 2.1.19 from the
source baseline; other backend code uses the Python standard library.
Development tools retain Aiko's pinned versions in requirements-dev.txt.

## Local setup

From the repository directory on Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe tools/check.py
```

The checker runs Ruff, strict Mypy for the package and tools, Pyright for package,
tools and tests, then the headless unittest suite. It stops at the first failure.

Run only the relevant group when needed:

```powershell
.\.venv\Scripts\python.exe tools/check.py --tests-only
.\.venv\Scripts\python.exe tools/check.py --quality-only
```

The checks start no application window, monitor or application server.
Provider tests use fake jobs/mocked responses; the redirect transport test owns
a short-lived loopback HTTP fixture. No external provider is contacted. Tests use temporary
save paths and controlled clocks. They do not use the user's personal Aiko or cat
save.

## Coverage and limits

The initial extraction preserved 68 source regression modules containing 480
tests. Product integration and boundary tests extend that suite.
The tests exercise the actual transferred owners and real temporary SQLite
databases; the product does not import the upstream checkout.

Source hashes and exclusions are documented in
[CORE_TRANSFER.md](CORE_TRANSFER.md) and UPSTREAM_PROVENANCE.json.

GitHub Actions runs the same checker under Python 3.11 and 3.13.
The web job checks application and worker TypeScript, browser-test TypeScript,
formatting and deterministic tests against normally compiled production modules.
Push checks do not download or rebuild the private complete-game archive.

A publication-receipt change (or explicit dispatch) in `checks.yml` verifies the pinned complete archive
against its source/runtime input fingerprint, prepares isolated fixtures once,
and runs four independent browser jobs: room/behavior and updates, each under
Chromium phone and WebKit iPad. Every required case runs with retries disabled.
Only the verified exact archive is eligible for Pages after all jobs pass.
A validation-only commit may reuse that archive when its runtime inputs match;
a runtime change requires a new complete candidate. The original source commit
remains in build.json, separately from the validation commit in the CI run.
No local application server is started by the development workflow.

Physical iPad/smartphone acceptance, Safari installation behavior, touch feel and
animation contact remain distinct from emulated browser evidence. See
[PWA_DELIVERY.md](PWA_DELIVERY.md) for the manual checklist and evidence location.

## Functional completion coverage

Additional source sequence, playback, social coordinator/runtime/request and HTTP
adapter regression tests are retained with provenance. Product integration tests
run all six complete minigames through CatSession, including ten quiz questions,
hidden information, round/reward/cancellation and next-round boundaries.
They also cover consent/quota write failures before worker dispatch, reviewed
local jokes without a provider reply, repeat history, unread speech, all zodiac
signs using the real offline calculator, reading rollback/resume/expiry, item
custody/inspection/intake, settings, forecasts, wishes and suspend/resume.

Worker/calculator injection avoids real HTTP jobs. All save files are temporary.
The tests prove backend behavior; they do not claim live provider availability,
actual animation acceptance, mobile performance or a running PWA.

Hygiene coverage includes pure grooming decisions, refusal and repeat behavior,
six-need time/mood/exposure, legacy JSON, real schema-seven upgrades, backup and
rollback, malformed saved values and exactly-once save retries. See
[HYGIENE.md](HYGIENE.md) for the behavior and compatibility contract.

## Portrait and durable browser coverage

Tests exercise seven-need migration, finite identified portions, common intake
cooldowns, coarse/fine offline equivalence, obstacle-aware navigation, every
released elevated support and its return, safe furniture changes, item custody
and inspection. Browser endpoint tests cover station contact, pre-contact
cancellation, exact command-result recovery and failure without repeated effects.
Private game recovery tests cover all six owners, hidden data, partial phases,
full history, reward budgets and malformed/incompatible checkpoints.

The isolated worker-queue tests inject failed browser flushes and verify that
later mutations and provider jobs remain blocked until retry succeeds. Frontend
tests verify retained input drafts, hidden-information presentation, visible
acknowledgments, localized status and stable menu nodes under live state ticks.

```powershell
cd web
npm ci --ignore-scripts
npm run check
npm test
```

Playwright runs in CI with actual packaged Pyodide, SQLite, Pixi and selected
runtime assets. Its screenshots are retained as `cat-browser-evidence` artifacts.
Passing a geometry or pure presentation test does not establish visual acceptance.

The behavior increment adds coupled care/speech, cat-nap, private game-pause,
phase-driven jump and legacy-position recovery regressions. CI creates synthetic
care/refusal saves outside the published site and seeds fresh browser contexts
through IDBFS before loading the actual package. This tests the normal production
worker without adding debug commands. Captures include flight/landing phase
samples, actor-anchored feedback and visible care before resuming a parked game.

Update coverage additionally stages two fully sealed versions and the immutable
previous release through a CI-only switchable server. It tests actual multiwindow
handoff, missing/stale/late clients, real failed IDB writes, preserved game state,
corrupt installation, offline reopening and automatic legacy-entry migration.
The startup cases hold a real durable initialize reply and inject worker failure
to verify the single readiness/error surface. See [PWA_UPDATES.md](PWA_UPDATES.md).


## Refactored owner checks

`npm test` first emits the production TypeScript through `tsconfig.unit.json`.
Node tests import those emitted modules; they do not strip imports, rewrite
application source, evaluate `main.ts` in a VM, or serialize worker functions.
The native browser/worker adapters are tested through their actual narrow ports.

The focused owner suites include `runtime-owners`, `client-lifecycle`,
`startup-ui`, `browser-durability`, `browser-update-owner`, `update-protocol`,
`cache-integrity`, `actor-cue`, `object-drag-sequence`, `motion-presenter`, and
`animation-playback`. Normal, failure, timeout, hidden/cancelled, replaced-episode
and restore cases are named explicitly. Passing these suites does not establish
an actual renderer screenshot, jump contact, box entry or mobile touch acceptance.
Those require the corresponding real-worker browser scenarios and captures.
