"""Verify a complete pinned game distribution and stage the HTTPS test site."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from runtime_inputs import runtime_fingerprint

ROOT = Path(__file__).resolve().parents[1]


def verify_site(site: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads(
        (site / "package-manifest.json").read_text("utf-8")
    )
    if (
        manifest.get("product") != "magical-handy-cats"
        or not manifest.get("complete")
        or manifest.get("workingTreeDirty")
    ):
        raise ValueError("Only a complete reviewed game build can be published")
    for name, expected in manifest["files"].items():
        path = (site / name).resolve()
        if not path.is_relative_to(site.resolve()) or not path.is_file():
            raise ValueError("Distribution file is missing or escapes the site")
        content = path.read_bytes()
        if (
            len(content) != expected["size"]
            or hashlib.sha256(content).hexdigest() != expected["sha256"]
        ):
            raise ValueError(f"Distribution integrity failed: {name}")
    if any(
        path.suffix.lower() in (".sqlite", ".db", ".aseprite")
        for path in site.rglob("*")
    ):
        raise ValueError("Private source or save material in distribution")
    return manifest


def main() -> int:
    descriptor = json.loads((ROOT / ".cat-release.json").read_text("utf-8"))
    if (
        not re.fullmatch(r"cat-test-[a-f0-9]{12}", descriptor["tag"])
        or not re.fullmatch(r"mhc-test-[a-f0-9]{12}\.zip", descriptor["asset"])
        or not re.fullmatch(r"[a-f0-9]{64}", descriptor["sha256"])
        or not re.fullmatch(r"[a-f0-9]{40}", descriptor["source_commit"])
    ):
        raise ValueError("Invalid Cat publication identity")
    runtime_inputs = runtime_fingerprint(ROOT, descriptor["source_commit"])
    if runtime_inputs != runtime_fingerprint(ROOT, "HEAD"):
        raise ValueError("Reviewed game source differs from the release source")
    downloads = ROOT / ".test-site/download"
    downloads.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "gh",
            "release",
            "download",
            descriptor["tag"],
            "--repo",
            "Lexoniarus/MagicalHandyCats",
            "--pattern",
            descriptor["asset"],
            "--dir",
            str(downloads),
            "--clobber",
        ],
        check=True,
    )
    archive = downloads / descriptor["asset"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != descriptor["sha256"]:
        raise ValueError("Reviewed PWA archive digest mismatch")
    site = ROOT / ".test-site/MagicalHandyCats"
    site.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as package:
        if sum(entry.file_size for entry in package.infolist()) > 512 * 1024 * 1024:
            raise ValueError("PWA archive exceeds the bounded installation size")
        for entry in package.infolist():
            if not (site / entry.filename).resolve().is_relative_to(site.resolve()):
                raise ValueError("PWA archive escapes its destination")
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("PWA archive cannot contain symbolic links")
        package.extractall(site)
    manifest = verify_site(site)
    subprocess.run(
        [sys.executable, str(ROOT / "tools/stage_runtime_notices.py"),
         "--verify-site", str(site)], check=True, cwd=ROOT,
    )
    if manifest.get("sourceCommit") != descriptor["source_commit"]:
        raise ValueError("PWA source revision does not match its publication receipt")
    if manifest.get("runtimeInputs") != runtime_inputs:
        raise ValueError("PWA runtime inputs do not match the reviewed source")
    if (manifest.get("id") != descriptor.get("package_id")
            or runtime_inputs != descriptor.get("runtime_inputs")):
        raise ValueError("PWA identities do not match the publication receipt")
    public = ROOT / "web/public"
    public.mkdir(exist_ok=True)
    for name in ("runtime-assets", "runtime", "python", "icons"):
        shutil.copytree(site / name, public / name, dirs_exist_ok=True)
    for name in ("build.json", "manifest.webmanifest"):
        shutil.copyfile(site / name, public / name)
    print(f"Verified complete game {manifest['id']} for {descriptor['source_commit']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
