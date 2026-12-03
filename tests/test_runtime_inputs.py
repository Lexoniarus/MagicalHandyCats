"""Test-only commits reuse packages while every executable input stays pinned."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.runtime_inputs import is_runtime_input, runtime_fingerprint


class RuntimeInputTests(unittest.TestCase):
    def test_runtime_roster_excludes_only_validation_and_receipts(self) -> None:
        for path in (
            "magical_handy_cats/data/pochi.json", "web/src/main.ts",
            "web/scripts/build-service-worker.mjs", "web/assets/pochi-derivatives.json",
            "tools/build_pwa.py", "web/package-lock.json", "web/upgrade.html",
        ):
            with self.subTest(path=path):
                self.assertTrue(is_runtime_input(path))
        for path in (
            "tests/test_world.py", "web/tests/motion.test.mjs",
            "web/browser-tests/cat.spec.ts", "docs/TESTING.md",
            ".github/workflows/checks.yml", ".cat-release.json",
        ):
            with self.subTest(path=path):
                self.assertFalse(is_runtime_input(path))

    def test_same_runtime_survives_test_commit_but_not_runtime_edit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repository"
            root.mkdir()
            configuration = Path(temporary) / "isolated-git.config"
            configuration.write_text("", encoding="utf-8")
            environment = {
                key: value for key, value in os.environ.items()
                if not key.startswith("GIT_")
            }
            environment.update({
                "GIT_CONFIG_GLOBAL": str(configuration),
                "GIT_CONFIG_NOSYSTEM": "1",
            })

            with patch.dict(os.environ, environment, clear=True):
                def git(*args: str) -> str:
                    result = subprocess.run(
                        ["git", *args], cwd=root, text=True, encoding="utf-8",
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        env=environment, check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout)
                    return result.stdout.strip()

                git("init")
                git("config", "user.name", "Runtime input test")
                git("config", "user.email", "test@example.invalid")
                (root / "web/src").mkdir(parents=True)
                runtime = root / "web/src/main.ts"
                runtime.write_text("const runtime = 1;", encoding="utf-8")
                git("add", ".")
                git("commit", "-m", "Add runtime")
                original = runtime_fingerprint(root, "HEAD")
                (root / "README.md").write_text("Validation only", encoding="utf-8")
                git("add", ".")
                git("commit", "-m", "Record validation")
                self.assertEqual(original, runtime_fingerprint(root, "HEAD"))
                runtime.write_text("const runtime = 2;", encoding="utf-8")
                git("add", ".")
                git("commit", "-m", "Change runtime")
                self.assertNotEqual(original, runtime_fingerprint(root, "HEAD"))
                self.assertEqual(original, runtime_fingerprint(root, "HEAD~2"))

    def test_empty_runtime_roster_cannot_identify_a_game(self) -> None:
        with patch("tools.runtime_inputs.subprocess.check_output", return_value=b""):
            with self.assertRaisesRegex(ValueError, "cannot be empty"):
                runtime_fingerprint(Path("."), "HEAD")


if __name__ == "__main__":
    unittest.main()
