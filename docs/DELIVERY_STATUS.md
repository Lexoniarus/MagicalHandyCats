# Delivery provenance

This record distinguishes committed source, the pinned complete game package,
CI publication and the actual HTTPS build. A successful pull-request check does
not run the push-only browser/deployment stages and must not be described as a
published build.

## Current candidate identity

- Source: `5d30868dbc5e93ad3b6de6d2f51ff625a1b5097d`.
- [Complete package and publication evidence](https://github.com/Lexoniarus/MagicalHandyCats/releases/tag/cat-test-5d30868dbc5e).
- Archive: `mhc-test-5d30868dbc5e.zip`.
- SHA-256: `0159648ccc9286f5de8db7e73a2d8f92890af9d61ef533ca5fe2a26d72d719f7`.
- Package ID: `c4ea295c4fb9f44075d5d00228ccea3aa904f24ef96bb6449bc636f6f97b881f`.
- Branch: `feature/cat-portrait-pwa`; [PR #5](https://github.com/Lexoniarus/MagicalHandyCats/pull/5).
- Earlier contact increment: `2641506` and `646e948`; plans: `108f482`.
- Update increment: saved startup/shutdown `9901482`, coordinated updates
  `8007bcc`, version/recovery UI `6eed58c`, real upgrade tests `1e905bd`,
  explicit safe-entry package admission `b7c7000`, startup fixture ordering
  regression `5d30868`.
- Local checks: 804 Python tests, Ruff, strict Mypy (303 sources), Pyright, TypeScript,
  83 Node tests and the complete 241-file production package passed.
- Browser roster: 46 discovered cases across Chromium phone and WebKit iPad.
  Discovery is not an execution result.

The associated release notes hold the actual push-run result, descriptor commit,
live metadata comparison and verification time after publication. Check that
record rather than inferring deployment from this static candidate identity.
On the server, `build.json` and `package-manifest.json` must identify this same
source/package before it can be reported live. The release descriptor is kept
in a subsequent commit because it references this already built source commit.

See [PWA_UPDATES.md](PWA_UPDATES.md) for the one-time automatic legacy upgrade,
later manual checks, all-window durable restart, and startup-readiness recovery.
The previous contact build `108f482` is the immutable legacy migration fixture;
the actual Poco hanging-start cause remains unconfirmed by physical testing.

The first update candidate `b7c7000` was not deployed: its new Blob Worker test
wrapper lost the initialize event during module import. The failed push run is
linked in that archived release. The corrected fixture buffers actual messages,
has a delayed-import regression and requires a fresh full push run.

## Publication gap found before this candidate

Investigation checkpoint: November 30, 2026, 10:09 UTC. The following observations
describe the predecessor and the reason for the recovery increment.

- Verified live URL: https://lexoniarus.github.io/MagicalHandyCats/.
- Live `build.json` source:
  `bae5cafd123f58429e3cdfcaed33087b31fe7960`.
- Live package ID:
  `11fadb48727b628694d88d96540fcaa7e309ed4234860d84e7dc2739eaf2cfd5`.
- Last successful Pages deployment used descriptor commit
  `cfc1daea204856741775811d0003fb0ef38fad7a`.
- Branch checkpoint at the investigation:
  `4355081fbb46f77ca55b7bb8b33f9292fa592c48`, twelve commits beyond that deployment.
- That descriptor pins package source
  `3d4fbb6b1af8c3cd3c4e3e8f5de969e5b53e6f51`, not the live source above.
- [Its push browser run failed](https://github.com/Lexoniarus/MagicalHandyCats/actions/runs/46388406034);
  Pages deployment was skipped. The passing pull-request run is separate evidence.

The failed candidate is not a cache-only explanation for missing changes: the
server itself still supplies the older build. The PR description also contained
an older candidate identity and needs replacement with the actual final receipt.

## Recovery increment scope

Reviewed implementation is separated into cohesive changes:

1. Durable need requests, idle emotes, quiet-period restoration and deliberate
   contact replacing incidental speech.
2. Direct body tap/talk controls, queued intentional commands and browser
   regressions for contact and previously dropped game controls.
3. Source-backed animation/everyday/mouse plans and corrected delivery records.
4. A clean complete source-pinned package and descriptor, followed by actual
   push browser tests, deployment and verification of live metadata.

Use the release's verified result to distinguish candidate, failed checks and
successful publication. Do not claim this increment live while its checks or
server identity comparison remain outstanding.

## Explicitly planned, not implemented by this increment

- Meaningful all-19-clip everyday use and the approved-purpose Dead1 cleanup.
- A World-backed mouse with interactive chase, handover, autonomous play and
  same-instance return.
- Corrected directed jump trajectories, timing and spatial occlusion.
- Complete visual approval of flop, belly-up, box entry/exit and carrying.

See [CAT_EVERYDAY_AND_TOY_PLAN.md](CAT_EVERYDAY_AND_TOY_PLAN.md) and
[POCHI_ANIMATION_PLAN.md](POCHI_ANIMATION_PLAN.md). These plans do not claim their
features exist in the current package. Actual iPad/smartphone acceptance remains
pending and is separate from Chromium/WebKit emulation.
