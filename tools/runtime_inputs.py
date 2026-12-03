"""Identify executable build inputs independently of validation-only revisions."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

RUNTIME_FILES = frozenset({
    "requirements.txt", "requirements-assets.txt", "LICENSE", "THIRD_PARTY_NOTICES.md",
    "tools/build_pwa.py", "tools/runtime_inputs.py",
    "tools/prepare_runtime_assets.py", "tools/verify_runtime_assets.py",
    "tools/stage_runtime_notices.py",
    "web/package.json", "web/package-lock.json", "web/vite.config.ts",
    "web/tsconfig.json", "web/tsconfig.worker.json",
    "web/index.html", "web/upgrade.html",
})
RUNTIME_PREFIXES = (
    "magical_handy_cats/", "web/src/", "web/scripts/", "web/assets/", "licenses/",
)


def is_runtime_input(path: str) -> bool:
    """Keep authored runtime/build changes; exclude tests and release receipts."""
    return path in RUNTIME_FILES or path.startswith(RUNTIME_PREFIXES)


def runtime_fingerprint(root: Path, revision: str) -> str:
    """Hash the exact tracked path/blob roster without checking files out."""
    rows = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", revision], cwd=root,
    ).decode("utf-8").split("\0")
    inputs: dict[str, str] = {}
    for row in rows:
        if not row:
            continue
        metadata, path = row.split("\t", 1)
        mode, kind, object_id = metadata.split()
        if is_runtime_input(path):
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise ValueError(f"Unsupported runtime input: {path}")
            inputs[path] = object_id
    if not inputs:
        raise ValueError("Runtime input roster cannot be empty")
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
