"""Import the pinned portable browser foundation, preserving source digests."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

REVISION = "172309c77f2d71f99970aade8c47f2c345a8bb1e"
FILES = {
    "web/package.json": "web/package.json",
    "web/package-lock.json": "web/package-lock.json",
    "web/src/platforms/browser/PackageStore.ts": (
        "web/src/platforms/browser/PackageStore.ts"
    ),
    "web/src/platforms/browser/PackageImporter.ts": (
        "web/src/platforms/browser/PackageImporter.ts"
    ),
    "aiko_pet/infrastructure/browser/persistence.py": (
        "magical_handy_cats/infrastructure/browser/persistence.py"
    ),
    "aiko_pet/infrastructure/browser/social_fetch.py": (
        "magical_handy_cats/infrastructure/browser/social_fetch.py"
    ),
}


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    source = Path("E:/aiko-desktop-pet/aiko-desktop-pet")
    receipts = []
    for original, destination in FILES.items():
        content = subprocess.check_output(
            ["git", "show", f"{REVISION}:{original}"],
            cwd=source,
        )
        target = root / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        receipts.append({
            "source": original,
            "destination": destination,
            "sha256": hashlib.sha256(content).hexdigest(),
        })
    (root / "docs/BROWSER_UPSTREAM.json").write_text(
        json.dumps({"revision": REVISION, "files": receipts}, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
