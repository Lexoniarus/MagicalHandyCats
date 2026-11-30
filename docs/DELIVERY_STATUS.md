# Current delivery status

This record distinguishes committed source, the pinned complete game package,
CI publication and the actual HTTPS build. Latest investigation:
November 30, 2026, 10:09 UTC. A successful pull-request check does not run the
push-only browser/deployment stages and must not be described as a published build.

## Publication gap found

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

## Recovery increment

Reviewed implementation is being committed in separate cohesive changes:

1. Durable need requests, idle emotes, quiet-period restoration and deliberate
   contact replacing incidental speech.
2. Direct body tap/talk controls, queued intentional commands and browser
   regressions for contact and previously dropped game controls.
3. Source-backed animation/everyday/mouse plans and corrected delivery records.
4. A clean complete source-pinned package and descriptor, followed by actual
   push browser tests, deployment and verification of live metadata.

The final source/package/hash and run results will replace this recovery status
after verification. Until then, do not claim that the recovery increment is live.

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
