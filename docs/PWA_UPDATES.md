# Browser updates and startup readiness

Visible updates belong to the complete sealed Cat PWA. Their lifecycle remains
independent of room rendering, autonomous mouse play and everyday animation;
the corresponding owners are documented in ARCHITECTURE.md.

## Player flow

App-Version und Updates remains available outside the runtime, including on its
boot-error screen. Settings opens a separate update page so full version text
and 44-pixel actions fit without overflowing the original controls.

The display distinguishes the running source/package identity from a completely
downloaded available source/package. A published build does not prove an already
open tab runs it. Active/waiting workers provide their embedded identities; an
old worker's cached build.json is not a network update descriptor.

After setup, Nach Updates suchen is explicit. Concurrent checks share one
operation. There is no app release poll on foreground or reconnection. First
installation still downloads the complete app. Browser-managed service-worker
maintenance is separate from app-driven polling.

The first upgrade without existing controls uses `upgrade.html`, outside the old
sealed roster. It downloads/verifies the app automatically and never starts
Python beneath an old controller. Unknown old windows must be closed normally:
they cannot prove saved shutdown. Setup then retries the local handoff and opens
the new room without an update button in the old app. Reopening this entry after
migration does not make subsequent checks automatic.

## Safe restart

The waiting worker owns one target/token-scoped handoff:

1. Take the exclusive scope update gate. New cooperating runtime starts use its
   shared form and recheck controller identity before creating a writer.
2. Probe every scoped window, including boot-error tabs. An unknown, stale or
   missing reply blocks before any running session is asked to stop.
3. Request saved shutdown. Each client gates new commands, stops polling, waits
   for startup and admitted FIFO work, and rejects uncertain/pending persistence.
4. Send final suspension through the durable worker queue. Only a saved-ready
   reply permits termination, lifecycle cleanup and awaited writer release.
   Flush failure retains the worker/writer for explicit retry.
5. Recheck the client roster and acquire the global Cat writer fence. This also
   fences old starters that do not know the scope update gate.
6. Activate the expected complete worker. Prepared windows adopt its matching
   controller; an old document cannot start Python under different new bytes.

If one peer refuses after another stopped, the stopped window stays visibly
saved/stopped. Retry or an explicit saved reopen remains available. Unknown old
writers are never force-unlocked. Cache cleanup is local and coordinated; old
files are not deleted while an old document can still require them.

## One startup surface

Previously the room and three loading texts appeared before worker initialization
completed. The new composition has one exposed phase-aware boot surface. No
actionable room exists before the initial saved-ready worker reply; the rendered
room is revealed only after Pixi initialization succeeds.

Phases identify runtime loading, save restoration, core loading, session creation,
initial flush and prior-request reconciliation. Bounded waits and worker/message
errors produce an error instead of an indefinite loader. Errors retain the save
writer fence. Asset/render startup also has explicit deadline handling.

An explicit failed-start retry may destroy the document and reopen while keeping
the request journal. An uncertain old action additionally offers Gespeicherten
Spielstand öffnen: adopt the durable checkpoint without replaying the action.
This is an explicit recovery choice, never an automatic update acknowledgment.
The Poco report motivates these cases; its physical-device cause is not inferred
merely from browser-history deletion.

## Acceptance

CPU checks cover saved shutdown, writer release, startup/reconciliation stalls,
all-window acknowledgments, target races, manual checks, controls and boot
composition. They do not prove a real version transition.

CI stages full sealed cooperative A/B builds and immutable published `108f482`,
verified by archive hash. A test-only HTTP server switches versions at isolated
URLs so service-worker requests use the actual network path. No production debug
endpoint or fixture database enters the package.

Browser cases cover two tabs, held/missing/stale acknowledgments, saved game
restoration, offline B, unknown/late clients, real IDB flush failure and retry,
corrupt installation preserving A, and automatic legacy migration. Boot cases
hold a real initialized saved reply and inject a worker failure to check the
visible readiness barrier. Run browsers only in CI or on authorized HTTPS; local
application services remain user-owned. Physical Poco/iPad acceptance is separate.

Exact source/package and publication evidence belongs in
[DELIVERY_STATUS.md](DELIVERY_STATUS.md) and its linked release record.
