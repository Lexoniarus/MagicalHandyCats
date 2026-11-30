"""Stage sealed A/B and immutable legacy distributions for CI update tests."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
LEGACY_COMMIT = "108f4829b0ccad4e3b586f45f95df7346ca3389d"
LEGACY_SHA256 = "b559fadfb0efdb10c070ed3a136b7c71b0acab970d5b22d8e5b77cde9a924102"
LEGACY_URL = (
    "https://github.com/Lexoniarus/MagicalHandyCats/releases/download/"
    "cat-test-108f4829b0cc/mhc-test-108f4829b0cc.zip"
)


def verify_distribution(directory: Path) -> dict[str, Any]:
    """Verify the complete closed file roster, including all runtime bytes."""
    manifest: dict[str, Any] = json.loads(
        (directory / "package-manifest.json").read_text("utf-8")
    )
    if manifest.get("product") != "magical-handy-cats" or not manifest.get("complete"):
        raise ValueError("Update fixture requires a complete game distribution")
    expected = set(manifest["files"]) | {"package-manifest.json", "sw.js"}
    actual = {
        p.relative_to(directory).as_posix()
        for p in directory.rglob("*") if p.is_file()
    }
    if actual != expected:
        raise ValueError("Update fixture does not match its closed file roster")
    for name, record in manifest["files"].items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory.resolve()):
            raise ValueError("Update fixture path escapes its directory")
        contents = path.read_bytes()
        if (len(contents) != record["size"]
                or hashlib.sha256(contents).hexdigest() != record["sha256"]):
            raise ValueError(f"Update fixture integrity failed: {name}")
    return manifest


def stage_fixtures(site: Path, destination: Path, legacy_archive: Path) -> None:
    verify_distribution(site)
    destination.mkdir(parents=True, exist_ok=True)
    # The sealer regenerates the full roster and SW constants after changing A.
    # No sealed digest or generated worker string is patched by the fixture.
    for version in ("A", "B"):
        target = destination / version
        if target.exists():
            raise ValueError(f"Use a fresh update-fixture destination: {target}")
        shutil.copytree(site, target)
    first = destination / "A"
    build = json.loads((first / "build.json").read_text("utf-8"))
    build["sourceCommit"] = "a" * 40
    build["updateTestFixture"] = "cooperative-version-A"
    (first / "build.json").write_text(json.dumps(build, indent=2) + "\n", "utf-8")
    upgrade = first / "upgrade.html"
    if upgrade.exists():
        upgrade.write_text(
            re.sub(r'(name="mhc-upgrade" content=")[a-f0-9]{40}(\")',
                   rf'\g<1>{build["sourceCommit"]}\2', upgrade.read_text("utf-8")),
            "utf-8",
        )
    subprocess.run(
        ["node", "scripts/build-service-worker.mjs", str(first.resolve())],
        cwd=ROOT / "web", check=True,
    )
    if hashlib.sha256(legacy_archive.read_bytes()).hexdigest() != LEGACY_SHA256:
        raise ValueError("Immutable legacy archive digest mismatch")
    legacy = destination / "legacy"
    legacy.mkdir()
    with ZipFile(legacy_archive) as archive:
        entries = archive.infolist()
        if sum(entry.file_size for entry in entries) > 512 * 1024 * 1024:
            raise ValueError("Legacy fixture exceeds the bounded installation size")
        for entry in entries:
            if not (legacy / entry.filename).resolve().is_relative_to(legacy.resolve()):
                raise ValueError("Legacy archive path escapes its fixture")
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Legacy archive cannot contain symbolic links")
        archive.extractall(legacy)
    identities = {}
    for version in ("A", "B", "legacy"):
        manifest = verify_distribution(destination / version)
        identities[version] = {
            "sourceCommit": manifest["sourceCommit"],
            "packageId": manifest["id"],
        }
    if identities["legacy"]["sourceCommit"] != LEGACY_COMMIT:
        raise ValueError("Legacy fixture has the wrong source commit")
    if identities["A"]["packageId"] == identities["B"]["packageId"]:
        raise ValueError("A and B must be distinct coherent sealed packages")
    (destination / "identities.json").write_text(
        json.dumps(identities, indent=2) + "\n", "utf-8",
    )
    print("Staged sealed cooperative A, current B and verified legacy 108f482")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--site", type=Path, default=ROOT / ".test-site/MagicalHandyCats",
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / ".test-site/update-fixtures",
    )
    parser.add_argument("--legacy-archive", type=Path)
    args = parser.parse_args()
    archive = (args.legacy_archive
               or ROOT / ".test-site/download/mhc-test-108f4829b0cc.zip")
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        if os.environ.get("GH_TOKEN") and shutil.which("gh"):
            subprocess.run(
                ["gh", "release", "download", "cat-test-108f4829b0cc", "--repo",
                 "Lexoniarus/MagicalHandyCats", "--pattern",
                 "mhc-test-108f4829b0cc.zip", "--dir", str(archive.parent)],
                check=True, cwd=ROOT,
            )
            downloaded = archive.parent / "mhc-test-108f4829b0cc.zip"
            if archive != downloaded:
                shutil.copyfile(downloaded, archive)
        else:
            with urllib.request.urlopen(LEGACY_URL, timeout=120) as response:
                with archive.open("wb") as target:
                    shutil.copyfileobj(response, target)
    stage_fixtures(args.site.resolve(), args.output.resolve(), archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
