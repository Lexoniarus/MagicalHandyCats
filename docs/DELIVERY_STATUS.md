# Delivery provenance

## Current OOP candidate

The complete implementation remains on `feature/cat-portrait-pwa`; main is not
merged. This corrected renderer candidate requires native acceptance, independent
video review and exact HTTPS verification before final delivery.

## Candidate identity

- Source: `37183ed77a2faacf759eaedf21825bfa0df4f941`.
- [Complete game archive](https://github.com/Lexoniarus/MagicalHandyCats/releases/tag/cat-test-37183ed77a2f).
- ZIP SHA-256: `e948f459810bf04a745dfda8518cdb7778957699cc35f190a28d75f5afdf0edb`.
- Package ID: `bc038258c196b7baeda51d51955bd30418921a5da9200e3167669ca4e2014f4e`.
- Runtime inputs: `4b9d3bada83425949d9a3607041b1c173e07bb74c11ad136dddc64946b23741e`.
- 247 sealed files plus manifest and service worker; 183 runtime PNGs.

The descriptor pins the exact clean source and full archive SHA-256. Separate
runtime/build/license fingerprints permit validation-only revisions to exercise
the identical package. Runtime changes require a new complete archive. Four
Chromium/WebKit room/update jobs run with retries disabled before deployment.

## Acceptance evidence and remaining boundary

Run [47100642388](https://github.com/Lexoniarus/MagicalHandyCats/actions/runs/47100642388)
passed 844 Python cases on each of Python 3.11 and 3.13, Ruff, strict Mypy over
313 source files, Pyright, TypeScript, 131 compiled production-module Node cases,
formatting, archive admission and all 62 native cases without retries. It deployed
source 31f0fea. HTTPS verification at 12:10:40 UTC matched all 247 sealed files plus
manifest and service worker with that audited complete archive.

Independent decoded native-video review confirmed tree flight/landing, same-instance
mouse use, all box profiles and the shared CatUI text/emoji sequence. It also found
a real visual defect despite functional success: the box front covered the actor
before entering and after leaving its rim. The current candidate corrects ownership
at the canonical World box depth plus 8 using the interpolated actor position.
Backend, asset and integration reviewers confirmed the geometry. All 134 compiled
Node cases pass; the native case additionally records every relevant mask phase.
Python, artwork and legal notices remain unchanged by the renderer repair.

Current native video acceptance and HTTPS comparison are pending. The previous
source 31f0fea is the last verified published candidate and still has the documented
box visual defect. Full provenance for earlier stopped attempts remains in Git
history and their immutable release archives. No assertion was removed or relaxed
and no original sheets or personal saves were published.

## Physical device acceptance

The original Poco hanging-start cause remains unconfirmed on that device. The new
startup surface and structured phase timings support diagnosis, but browser CI
does not establish a physical Poco/iPad fix. Phone/tablet touch feel, inferred
post depth and native animation quality remain separate checks. Follow
[PWA_DELIVERY.md](PWA_DELIVERY.md) and record device/browser plus source/package.

[OOP_REFACTOR_STATUS.md](OOP_REFACTOR_STATUS.md) and
[OOP_BEHAVIOR_COVERAGE.md](OOP_BEHAVIOR_COVERAGE.md) document owners and test limits.
A source push, package upload or passing unit suite is not deployment or physical
device evidence. No local application/server was started during this work.
