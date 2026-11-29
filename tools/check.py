"""Run the inherited quality gates and deterministic headless regression suite."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tests-only", action="store_true")
    mode.add_argument("--quality-only", action="store_true")
    arguments = parser.parse_args()
    commands: list[list[str]] = []
    if not arguments.tests_only:
        commands.extend([
            ["-m", "ruff", "check", "magical_handy_cats", "tests", "tools"],
            ["-m", "mypy", "--strict", "magical_handy_cats", "tools"],
            ["-m", "pyright", "--project", "pyrightconfig.json"],
        ])
    if not arguments.quality_only:
        commands.append(["-m", "unittest", "discover", "-s", "tests", "-q"])
    root = Path(__file__).resolve().parents[1]
    for command in commands:
        print("Running: python " + " ".join(command), flush=True)
        result = subprocess.run([sys.executable, *command], cwd=root, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
