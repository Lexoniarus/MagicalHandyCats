# Portrait PWA delivery

The authorized preview is a complete, independent MagicalHandyCats game. Work
stays on `feature/cat-portrait-pwa`; a PR does not require a merge to `main`.
The expected Pages address is
`https://lexoniarus.github.io/MagicalHandyCats/`.
The exact source, package, CI and verified live identities are recorded in
[DELIVERY_STATUS.md](DELIVERY_STATUS.md). A source push or a green pull-request
check alone does not prove that Pages has published the candidate.

[PWA_UPDATES.md](PWA_UPDATES.md) defines the connected manual update controls,
safe multiwindow restart, automatic first migration and single startup surface.

## Runtime and ownership

The pinned Aiko browser foundation is recorded in BROWSER_UPSTREAM.json. The
TypeScript/Vite frontend uses Pixi and a Pyodide worker. Python alone owns needs,
elapsed time, movement, custody, consumption, game secrets and rewards. The
browser owns presentation, input, visible acknowledgments and the durable flush
barrier. Product/save/cache/writer names are independent of Aiko.

The fixed portrait room uses the admitted Catroompaid furniture and CatUI.
There is no camera panning, zoom or follow. Both tree variants expose their safe
supports without progression gates. Occupied furniture changes wait for descent.
All 19 animation dispositions and selected native assets are documented in
[RUNTIME_ASSETS.md](RUNTIME_ASSETS.md). No new assets are generated.
The continuous behavior, cat naps, game-care pauses and explicit jump phases
are specified in [CAT_BEHAVIOR.md](CAT_BEHAVIOR.md).

## Device-test tuning

Central tuning lives in `data/balance.json` and `data/food_catalog.json`.
Dry food restores 30 satiety with 105 minutes of digestive reserve; wet food
restores 38/145 minutes; treats restore 12/30 minutes. Food and water each hold
four identified portions. New or migrated saves receive this supply exactly
once. Direct feeding uses a separate portion through the same consumption owner.

Hydration starts at 75, loses 4/hour awake or 1/hour asleep and gains 25 per sip.
Automatic seeking starts at satiety 70 or hydration 60. Each intake class shares
a 30-second direct/autonomous gate. Existing appetite, digestion and diminishing
returns still apply. Offline progression visits real need and digestion boundaries
and consumes actual reachable supplies; it grants no refill or play reward.

Physical play has at most two visible five-second units. Each completed unit
offers 6 base fun and costs 0.5 energy; personal play adds 0.6 social. The common
60-second play pause and existing effect limits remain active. General play
wishes may qualify; minigame-specific victories cannot be fabricated this way.

## Build and publication

Purchased original sheets remain at the private source root. The source repo
contains extraction recipes, hashes and selected generated/CC0 assets. The build
ships only the closed runtime roster as part of the complete game, plus all
applicable notices. It never publishes an original-sheet or assets-only archive.

From a clean reviewed source commit, with dependencies installed:
Use Node.js 24 and the pinned `web/package-lock.json`; run `npm ci --ignore-scripts`
in `web` before building. The browser requires Web Locks for safe writer fencing.

```powershell
.\.venv\Scripts\python.exe tools/check.py
cd web
npm run check
npm test
cd ..
.\.venv\Scripts\python.exe tools/build_pwa.py --source-root "D:\Dropbox\Cat Assets" --release
```

The ZIP and adjacent receipt are written outside Git under
`E:\MagicalHandyCats\builds\cat-pwa`. The receipt identifies its exact source
commit, package identity and SHA-256. The builder verifies source hashes,
runtime admissions and complete package notices. The missing local `game-dev`
CLI is not installed and no CLI-specific validation is claimed.

A GitHub prerelease named `cat-test-<source prefix>` holds the complete game ZIP.
A subsequent descriptor-only commit adds `.cat-release.json` with tag, asset,
full source commit and SHA-256. The explicitly requested preview workflow downloads that exact ZIP, rejects a runtime-input
mismatch or unexpected file and verifies every sealed size/hash before testing
or uploading the Pages artifact. The original source commit remains in build.json. Pure test/documentation changes
can validate the same ZIP; runtime/build/license changes invalidate it. Push checks
run independently of this publication workflow, and full browser acceptance uses
no retries before deployment.

The service worker installs one entire hash-checked cache before activation.
Updates wait for existing clients to close. Saves are separate from application
caches. No success is reported before SQLite and the browser flush complete.
On a failure, retry repeats only the pending persistence step. Lost user results
are reconciled using stable identities; unknown outcomes are never re-executed.
The explicit saved-state reload adopts the durable checkpoint without replaying
an uncertain request. The last confirmed feedback remains available after reopen.

## Device acceptance

Automated CI uses Chromium phone and WebKit iPad profiles, including 320 by 640,
tablet landscape and offline reopening. Screenshots, traces and continuous
behavior videos are retained in the four `cat-browser-evidence-<profile>-<suite>`
artifacts. These profiles are not physical devices.

On an actual iPad and smartphone:

1. Open the HTTPS preview, inspect the complete room and seven status values,
   then add it to the home screen. Try portrait, landscape and iPad Split View.
2. Feed wet food, refill both bowls, inspect paw/rim contact and wait for an
   autonomous visit. Reopen later and inspect the finite-consumption summary.
3. Wait without tapping and observe independent room activity. Tap Pochi and open
   Plaudern; check that text and finite emoji cues follow the same cat. Visit
   every tree chill support and return; switch variants while occupied. Inspect
   takeoff, arc, landing and the cardboard front during entry and exit.
   Drag the mouse back and forth for a chase, then interrupt touch and verify it
   is released. Offer it for solo play and check that the same mouse returns home.
   Include interruptions by a menu or app switch.
4. Open all six games. Make progress, switch apps or close Safari, then reopen.
   Check full Mastermind history, concealed cards and one-time settlement.
   Verify care refusal and a saved care pause, then resume the same game after
   supplying the missing care. With cat naps enabled, check safe bed entry,
   fatigue, waking protection and restoration without a fixed night schedule.
5. Drag an item, cancel touch, offer it and inspect the response. Try keyboard
   focus, wishes, grooming, horoscope, consent/settings and a second browser tab.
6. Reopen in airplane mode. Close all clients before accepting a newer build.
   If saving is blocked, use the explicit retry and verify that effects stay single.

Record device model, OS/browser, source/package identity and observed failures.
Do not describe these checks as passed until performed on those devices.
