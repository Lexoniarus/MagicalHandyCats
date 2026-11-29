"""Keep platform code and upstream installations out of the derived core."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from magical_handy_cats.infrastructure.save_paths import resolve_save_paths

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "magical_handy_cats"


class CoreArchitectureTests(unittest.TestCase):
    def test_core_imports_respect_domain_and_application_boundaries(self) -> None:
        forbidden = {
            "pet": {
                "application",
                "infrastructure",
                "host",
                "presentation",
                "character",
                "interaction",
            },
            "application": {
                "infrastructure",
                "host",
                "presentation",
                "character",
                "interaction",
            },
            "world": {
                "infrastructure",
                "host",
                "presentation",
                "character",
                "interaction",
            },
            "games": {
                "application",
                "infrastructure",
                "host",
                "presentation",
                "interaction",
            },
        }
        for path in PACKAGE.rglob("*.py"):
            relative = path.relative_to(PACKAGE)
            owner = relative.parts[0]
            module = path.relative_to(ROOT).with_suffix("").parts
            parent = module[:-1]
            for node in ast.walk(ast.parse(path.read_text("utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    if node.level:
                        base = parent[: len(parent) - node.level + 1]
                        imported = [*base, *(node.module or "").split(".")]
                    else:
                        imported = (node.module or "").split(".")
                    if not imported:
                        continue
                    if imported[0] == "magical_handy_cats" and len(imported) > 1:
                        self.assertNotIn(imported[1], forbidden.get(owner, set()))
                    self.assertNotIn(imported[0], {"tkinter", "aiko_pet"})
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(
                            alias.name.split(".")[0],
                            {
                                "tkinter",
                                "aiko_pet",
                            },
                        )

    def test_cold_import_never_uses_an_upstream_package_or_native_ui(self) -> None:
        script = (
            "import json,sys;"
            "from magical_handy_cats.host.session import CatSession;"
            "print(json.dumps({'ui': 'tkinter' in sys.modules,"
            "'upstream': any(n.startswith('aiko_pet') for n in sys.modules)}))"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(json.loads(result.stdout), {"ui": False, "upstream": False})

    def test_legacy_aiko_environment_cannot_select_the_cat_save(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "aiko.sqlite3"
            with patch.dict(
                os.environ,
                {
                    "AIKO_SAVE_PATH": str(private),
                    "MAGICAL_HANDY_CATS_SAVE_PATH": "",
                },
            ):
                self.assertNotEqual(resolve_save_paths().database, private)
                self.assertIn("MagicalHandyCats", str(resolve_save_paths().database))
