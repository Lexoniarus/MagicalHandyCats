# Third-party notices

The derived core, selected interaction sequences, general quiz/book content and
regression fixtures originate from Aiko Shared Room PWA at commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e`.
The original MIT notice is retained in [LICENSE](LICENSE). Exact source paths and
hashes are recorded in [UPSTREAM_PROVENANCE.json](docs/UPSTREAM_PROVENANCE.json).

Runtime dependencies are installed separately through `requirements.txt`:

| Dependency | Version | Purpose | License notice |
|---|---|---|---|
| pyjokes | 0.8.3 | Individually reviewed German local jokes | [BSD-3-Clause](licenses/pyjokes-0.8.3.txt) |
| Astronomy Engine | 2.1.19 | Offline astronomical positions | [MIT](licenses/astronomy-engine-2.1.19.txt) |

These notice files come from the installed pinned distributions. The external
joke corpus is not copied into this repository. Its local review catalogue
contains indices, presentation boundaries and integrity hashes.

Provider content retains its separate source, author, permalink and license
metadata through `PreparedSocialContent`. Those records are not relicensed as
original cat dialogue. A future frontend must preserve their credits.
Purchased ToffeeCraft packs are not distributed by this repository.
