# OOP and complete cat interaction implementation

Approved scope: the December 3, 2026 plan in the implementation conversation.
This record separates implementation, automated evidence and device acceptance.

## Baseline and preservation

- Existing branch: `feature/cat-portrait-pwa`; baseline `8c01c09`.
- The two previously uncommitted opaque-tab fixture changes were preserved in
  commit 4591032 before production-module test migration.
- Keep Python as sole gameplay, time, consumption and reward owner.
- Keep one cat, the accepted portrait room and furniture, seven needs and six
  games. Future adoption of up to five cats is an ownership constraint only.
- Private purchased originals stay read-only and outside Git. Existing-art pixel
  derivatives are authorized; AI image generation is not part of this work.

## Work and ownership

| Area | Owner | Required evidence | Status |
|---|---|---|---|
| Contexts, commands, migration, autonomy and toy use | Backend agent | Deterministic owner and real SQLite tests | Implemented and reviewed; native acceptance pending |
| Menus, games, bubbles, input and motion presentation | Frontend agent | Typed presenter tests and actual browser sequences | Implemented and reviewed; native acceptance pending |
| All 19 clips and existing-art derivatives | Asset agent | Source provenance, pixel checks and complete private previews | Implemented and reviewed; native acceptance pending |
| Startup, transport, updates and worker composition | Integration agent | Controlled lifecycle, persistence and adapter tests | Implemented and reviewed; native acceptance pending |
| Typed test compilation, runtime input identity and CI | Integration agent | Focused checks independent of release packaging | Implemented and reviewed; native acceptance pending |
| Full candidate, browser acceptance and HTTPS verification | Integration and independent reviewers | Exact package identity, green required cases, live bytes | Functional acceptance and HTTPS comparison passed; box visual correction pending |
| Physical Poco/iPad acceptance | Device testers | Cold/warm/recovery and interaction observations | Not performed |

## Acceptance discipline

Every changed owner needs normal, failure, cancellation and restoration cases
where applicable. Static source/asset checks do not establish visible gameplay.
Record function/behavior coverage separately from end-to-end browser evidence.
Do not silently remove, skip or relax a failing required case.

Focused checks precede complete browser acceptance. Test-only changes must not
force a new runtime package when its declared runtime inputs are unchanged.
The final complete candidate must pass both browser profiles before publication;
its actual HTTPS files must then match the audited archive.

No local application/server process is started by this workflow. Browser checks
run in CI or against the published HTTPS candidate. Neither a passing browser
profile nor a released package establishes the original Poco hang's cause.


## Automated evidence

Run [47100642388](https://github.com/Lexoniarus/MagicalHandyCats/actions/runs/47100642388)
passed 844 Python tests on each of Python 3.11 and 3.13, Ruff, strict Mypy over
313 source files and Pyright. The web job passed application/worker/browser
TypeScript, 131 normally compiled production-module Node cases, formatting and
production compilation. Complete archive admission also passed. All 183 runtime
PNGs and 19 dispositions retain their closed-roster/pixel checks.

All 62 native cases passed without retries and Pages deployed the exact package.
HTTPS comparison verified all 247 sealed files plus manifest and service worker
for source 31f0fea. Standard behavior videos retain continuous jump and box pixels.
Independent review confirmed the tree arc, landing and shared CatUI cue sequence,
but found the box front occludes the actor too early on entry and too late on
exit. That visible defect remains a required correction despite green functional
checks. The final candidate requires the same native and HTTPS acceptance.
No local application/server was started. See OOP_BEHAVIOR_COVERAGE.md for
owner-level tests and the measured limits of the imported-module V8 report.

The release workflow verifies the exact complete archive and runtime fingerprint.
A changed .cat-release.json explicitly requests full native acceptance; ordinary
source/test pushes remain independent of private-package availability. All four
Chromium/WebKit room/update jobs run with retries disabled before deployment.
