# Backend testing

The current backend uses the Python standard library at runtime.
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

The checks start no application window, monitor or server. Tests use temporary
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
