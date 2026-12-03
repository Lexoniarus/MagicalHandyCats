# Refactored owner coverage

This ledger records behavior evidence, not a claim that every method or renderer
branch has a unit test. The complete browser package and physical devices have
separate acceptance records in DELIVERY_STATUS.md.

## Production-module Node suites

The first integration run passed 121 cases using normally emitted TypeScript.
Its V8 report for the production modules actually imported by those suites was
89.44% lines, 83.30% branches and 87.32% functions. This is not whole-application
coverage: unloaded DOM/Pixi compositions and native service-worker entrypoints
require the real browser scenarios. The local report is ignored test output.

| Owner / methods | Behavior and effect evidence | Suite |
|---|---|---|
| StartupCoordinator.start, shutdown, fail, retry | Durable startup plus renderer barrier, migration, stage errors, explicit recovery, late renderer/assets after handoff | startup-ui |
| CommandJournal.restore, retain, clear | Stable installation/request identity, detached pending value, corrupt record recovery, failed storage write before admission | runtime-owners, client-lifecycle |
| WorkerTransport.request, receive, fail, close | Correlation, bounded timeouts, one late reconciliation, unknown/duplicate reply rejection, close fence | runtime-owners, client-lifecycle |
| CatRoomClient.start, command, retry, shutdownForUpdate | FIFO admission, retained uncertain journal, automatic resume cannot reopen mutations, failed flush retains writer, shutdown drain | client-lifecycle |
| PyodideRuntime.dispatch, initialize, sync, loadCore, loadWheels | Restore before core, distinct failed stage, dependency validation, flush separate from effect result | runtime-owners |
| DurableCommandQueue.execute | Python and IDBFS failure/retry preserve original effect identity and block subsequent mutation/provider release | browser-durability |
| WriterLease.acquire, assertHeld, release | Lifetime fencing, second writer refusal, asynchronous release completion | browser-integrity |
| ApplicationCache.populate, response, receive | Complete seal before ownership marker, deletion of failed partial cache, sealed eviction recovery, unrelated scope untouched | cache-integrity |
| UpdateCoordinator / ScopedWindows / CachePruner | Probe before quiescence, every peer ACK, late/unknown clients and writers, superseded target, previous/mixed-scope cache protection | update-protocol |
| BrowserUpdates | Manual network checks, controller/document identity, first coherent installation, prepared target and durable shutdown | browser-update-owner |
| ActorCue.update, active, receipt | Actor/generation scoping, no mood-invented speech, fixed expiry not refreshed by polls, bounded cue replacement | actor-cue |
| ObjectDragSequence.start, move, finish | Delayed start, coalesced movement, final target fence, failed movement, exactly one terminal command | object-drag-sequence |
| MotionPresenter.update, sample, receipt, complete | Full admitted timeline, no poll clock reset, hidden/late/cancelled plans, complete landing under slow render frames | motion-presenter |
| AnimationPlayback / CarryAttachment / PoseDirection | Approved frame subsets and reverse profiles, finite loops, measured mirrored mouth grip, original clip directions | animation-playback |
| SpeechEvidence / VisibleReceipts | Actually visible text/page/inspection/play evidence; replaced and hidden episodes cannot acknowledge | speech-presentation, frontend-layout |

## Required native acceptance

The eight real-worker behavior scenarios observe the named production worker; they
do not replace its replies or inject a fake frontend snapshot. They cover actual
mouse drag ordering, actor bubble behavior, source-cell landing evidence, same-box
activity, same-instance carrying/return and a finite heart followed by text in the
same CatUI frame, plus native pointer-capture cancellation and a complete non-consuming solo mouse lifecycle. Their screenshots remain mandatory for canvas/occlusion review.
Other retained scenarios cover seven needs, all six games and full game recovery,
care pause, touch/focus/layout, actual IDB failure and old-to-new multiwindow updates.

A passed unit suite or numerical collision proof does not establish a visually
convincing jump, cardboard entry, full native animation or physical Poco startup.
