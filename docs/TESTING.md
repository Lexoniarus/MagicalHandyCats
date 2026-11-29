# Backend testing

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
The workflow checks source only; it neither builds a public PWA nor deploys
anything.

Actual phone, visual, animation playback and listening acceptance are still
pending. No renderer or timed Pochi playback is present in this backend stage.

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
