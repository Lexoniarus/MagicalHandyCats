"""Stage verified actual dependency notices into the complete PWA distribution."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import shutil
from pathlib import Path, PurePosixPath
from typing import Any, Callable, cast

try:
    _verification = importlib.import_module("tools.verify_runtime_assets")
except ModuleNotFoundError:
    _verification = importlib.import_module("verify_runtime_assets")
verify_assets = cast(Callable[[Path], int], _verification.verify)

ROOT = Path(__file__).resolve().parents[1]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def notice_records() -> list[dict[str, Any]]:
    """The committed receipts pin real files, including missing npm sidecars."""
    directory = ROOT / "licenses/npm"
    provenance = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
    records: list[dict[str, Any]] = provenance["records"]
    for record in records:
        path = directory / record["file"]
        if path.parent != directory or _hash(path) != record["sha256"]:
            raise ValueError("A pinned runtime notice is missing or modified")
    lock = json.loads((ROOT / "web/package-lock.json").read_text(encoding="utf-8"))
    covered = {(row["package"], row["version"]) for row in records}
    for relative, package in lock["packages"].items():
        if not relative or package.get("dev"):
            continue
        name = relative.rsplit("node_modules/", 1)[-1]
        if (name, package["version"]) not in covered:
            if package.get("optional"):
                continue  # Uninstalled optional native acceleration is not shipped.
            raise ValueError(f"Missing exact production notice: {name}")
    runtime = provenance["runtime"]
    installed = ROOT / "web/node_modules/pyodide/pyodide-lock.json"
    if installed.exists():
        runtime = json.loads(installed.read_text(encoding="utf-8"))["info"]
    if ("cpython", runtime["python"]) not in covered:
        raise ValueError("CPython runtime changed without matching license provenance")
    emscripten = runtime["platform"].removeprefix("emscripten_").replace("_", ".")
    if ("emscripten", emscripten) not in covered:
        raise ValueError("Emscripten runtime changed without matching notices")
    return records


def stage(public: Path) -> None:
    """Copy only notices/metadata; perform no downloads or provider operations."""
    records = notice_records()
    public.mkdir(parents=True, exist_ok=True)
    entries: dict[str, dict[str, Any]] = {}

    def copy(source: Path, relative: str) -> None:
        destination = public / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        entries[relative] = {"size": destination.stat().st_size,
                             "sha256": _hash(destination)}

    copy(ROOT / "LICENSE", "LICENSE")
    copy(ROOT / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md")
    for source in sorted((ROOT / "licenses").glob("*.txt")):
        copy(source, f"licenses/{source.name}")
    for row in records:
        copy(ROOT / "licenses/npm" / row["file"], f"licenses/npm/{row['file']}")
    copy(ROOT / "licenses/npm/provenance.json", "licenses/npm/provenance.json")
    index = {
        "version": 1, "files": entries,
        "components": [{"package": row["package"], "version": row["version"],
                        "license": row["license"], "source": row["source"],
                        "notice": f"licenses/npm/{row['file']}"} for row in records],
        "sourceAvailability": {
            "game": "https://github.com/Lexoniarus/MagicalHandyCats",
            "pyodide": "https://github.com/pyodide/pyodide/tree/314.0.7",
            "cpython": "https://github.com/python/cpython/tree/v3.14.2",
            "emscripten": "https://github.com/emscripten-core/emscripten/tree/5.0.3",
        },
        "modifications": "The staged Pyodide/CPython runtime files are unmodified.",
        "scope": "Installed production dependency notices and conservative runtime "
                 "component attributions; not proof every optional module is linked.",
    }
    (public / "licenses/NOTICE_INDEX.json").write_text(
        json.dumps(index, indent=2) + "\n", encoding="utf-8",
    )


def _safe_relative(raw: str) -> PurePosixPath:
    relative = PurePosixPath(raw)
    if (not raw or relative == PurePosixPath(".") or relative.is_absolute()
            or ".." in relative.parts or "\\" in raw or ":" in raw):
        raise ValueError("Unsafe complete package path")
    return relative


def verify_complete_package(site: Path) -> int:
    """Read-only closed roster and notice verification after the final web build."""
    manifest = json.loads((site / "package-manifest.json").read_text(encoding="utf-8"))
    files = manifest["files"]
    wheel_names = {
        f"{name.replace('-', '_')}-{version}-py3-none-any.whl"
        for line in (ROOT / "requirements.txt").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
        for name, version in [line.strip().split("==")]
    }
    required = {"index.html", "upgrade.html", "build.json", "runtime/pyodide.asm.wasm",
                "runtime/pyodide.mjs", "runtime/pyodide.asm.mjs",
                "runtime/python_stdlib.zip", "runtime/pyodide-lock.json",
                "python/cat.zip", "python/wheels.json", "runtime-assets/manifest.json",
                "manifest.webmanifest", "LICENSE", "THIRD_PARTY_NOTICES.md",
                "licenses/NOTICE_INDEX.json"}
    required.update(f"python/{name}" for name in wheel_names)
    if manifest.get("complete") is not True or not required.issubset(files):
        raise ValueError("Incomplete game runtime or missing legal notices")
    identity = hashlib.sha256(json.dumps(files, separators=(",", ":"),
                                         ensure_ascii=False).encode()).hexdigest()
    if manifest.get("id") != identity:
        raise ValueError("Complete package manifest identity does not match its roster")
    for relative, row in files.items():
        path = site / _safe_relative(relative)
        if path.stat().st_size != row["size"] or _hash(path) != row["sha256"]:
            raise ValueError(f"Complete package byte mismatch: {relative}")
    actual = {path.relative_to(site).as_posix() for path in site.rglob("*")
              if path.is_file()}
    if actual != set(files) | {"sw.js", "package-manifest.json"}:
        raise ValueError("Complete package contains unlisted files")
    wheels = json.loads((site / "python/wheels.json").read_text(encoding="utf-8"))
    if wheels != sorted(wheel_names):
        raise ValueError("Package wheel index differs from pinned dependencies")
    notices = json.loads((site / "licenses/NOTICE_INDEX.json")
                         .read_text(encoding="utf-8"))
    source_notices = {
        "LICENSE": ROOT / "LICENSE",
        "THIRD_PARTY_NOTICES.md": ROOT / "THIRD_PARTY_NOTICES.md",
        "licenses/npm/provenance.json": ROOT / "licenses/npm/provenance.json",
        **{f"licenses/{path.name}": path for path in (ROOT / "licenses").glob("*.txt")},
        **{f"licenses/npm/{row['file']}": ROOT / "licenses/npm" / row["file"]
           for row in notice_records()},
    }
    if set(notices["files"]) != set(source_notices):
        raise ValueError("Bundled legal notice roster does not match admitted sources")
    for relative, row in notices["files"].items():
        path = site / _safe_relative(relative)
        if (_hash(path) != row["sha256"] or path.stat().st_size != row["size"]
                or row["sha256"] != _hash(source_notices[relative])):
            raise ValueError("A bundled legal notice was modified")
    runtime = json.loads((site / "runtime-assets/manifest.json")
                         .read_text(encoding="utf-8"))
    allowed = required | set(source_notices) | {
        "icons/icon-192.png", "icons/icon-512.png", "python/wheels.json",
    } | {"runtime-assets/" + row["url"] for row in runtime["assets"].values()}
    for relative in files:
        chunk = PurePosixPath(relative)
        if relative not in allowed and not (
            len(chunk.parts) == 2 and chunk.parts[0] == "assets"
            and chunk.suffix in (".js", ".css")
        ):
            raise ValueError(f"Unadmitted complete package material: {relative}")
    verify_assets(site / "runtime-assets")
    return len(files)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, default=ROOT / "web/public")
    parser.add_argument("--verify-site", type=Path)
    args = parser.parse_args()
    if args.verify_site:
        count = verify_complete_package(args.verify_site)
        print(f"Verified {count} complete game files")
    else:
        stage(args.public)
        print("Staged verified production dependency and runtime notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
