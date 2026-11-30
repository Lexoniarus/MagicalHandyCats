"""Notice provenance and complete-package roster boundaries, without a server."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.stage_runtime_notices import notice_records, stage, verify_complete_package


class RuntimeNoticeTests(unittest.TestCase):
    def site(self, path: Path) -> None:
        stage(path)
        # Minimal file-roster fixtures; these bytes are not an executable game.
        for name in (
            "index.html", "upgrade.html", "build.json", "runtime/pyodide.asm.wasm",
            "runtime/pyodide.mjs", "runtime/pyodide.asm.mjs",
            "runtime/python_stdlib.zip", "runtime/pyodide-lock.json",
            "python/cat.zip", "runtime-assets/manifest.json", "manifest.webmanifest",
            "python/astronomy_engine-2.1.19-py3-none-any.whl",
            "python/pyjokes-0.8.3-py3-none-any.whl",
            "sw.js",
        ):
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"Closed-roster test fixture")
        (path / "runtime-assets/manifest.json").write_text('{"assets": {}}')
        (path / "python/wheels.json").write_text(json.dumps([
            "astronomy_engine-2.1.19-py3-none-any.whl",
            "pyjokes-0.8.3-py3-none-any.whl",
        ]))
        self.seal(path)

    def seal(self, path: Path) -> None:
        files = {source.relative_to(path).as_posix(): {
            "size": source.stat().st_size,
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        } for source in path.rglob("*") if source.is_file()
            and source.name not in ("sw.js", "package-manifest.json")}
        (path / "package-manifest.json").write_text(json.dumps({
            "complete": True, "files": files,
            "id": hashlib.sha256(json.dumps(files, separators=(",", ":"),
                                            ensure_ascii=False).encode()).hexdigest(),
        }))

    def test_every_locked_production_package_has_exact_real_notice_provenance(self):
        records = notice_records()
        self.assertGreaterEqual(len(records), 26)
        covered = {(record["package"], record["version"]) for record in records}
        self.assertIn(("pyodide", "314.0.7"), covered)
        self.assertIn(("cpython", "3.14.2"), covered)
        self.assertIn(("@pixi/colord", "2.9.6"), covered)
        mpl = next(record for record in records if record["package"] == "pyodide")
        self.assertIn("/314.0.7/LICENSE", mpl["source"])

    def test_staged_notice_bytes_match_each_recorded_source_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            stage(path)
            index = json.loads((path / "licenses/NOTICE_INDEX.json").read_text())
            for relative, record in index["files"].items():
                self.assertEqual(hashlib.sha256((path / relative).read_bytes())
                                 .hexdigest(), record["sha256"])
            self.assertTrue((path / "LICENSE").is_file())

    def test_complete_package_rejects_unlisted_files_and_modified_notices(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            self.site(path)
            with patch("tools.stage_runtime_notices.verify_assets", return_value=130):
                self.assertGreater(verify_complete_package(path), 30)
                extra = path / "private-original-sheet.png"
                extra.write_bytes(b"must not be silently admitted")
                with self.assertRaisesRegex(ValueError, "unlisted"):
                    verify_complete_package(path)
                self.seal(path)
                with self.assertRaisesRegex(ValueError, "Unadmitted"):
                    verify_complete_package(path)
                extra.unlink()
                (path / "LICENSE").write_text("wrong notice")
                self.seal(path)  # Outer hashes alone cannot legitimize altered notices.
                with self.assertRaisesRegex(ValueError, "notice"):
                    verify_complete_package(path)

    def test_complete_flag_does_not_override_missing_notice_requirements(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            self.site(path)
            (path / "licenses/NOTICE_INDEX.json").unlink()
            self.seal(path)
            with self.assertRaisesRegex(ValueError, "missing legal notices"):
                verify_complete_package(path)

    def test_complete_package_requires_its_explicit_safe_upgrade_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            self.site(path)
            with patch("tools.stage_runtime_notices.verify_assets", return_value=177):
                self.assertGreater(verify_complete_package(path), 30)
                (path / "upgrade.html").unlink()
                self.seal(path)
                with self.assertRaisesRegex(ValueError, "Incomplete game runtime"):
                    verify_complete_package(path)

    def test_upgrade_admission_does_not_allow_other_sealed_html_entries(self):
        for name in ("extra.html", "upgrade-copy.html", "upgrade/index.html",
                     "assets/extra.html"):
            with (self.subTest(name=name),
                  tempfile.TemporaryDirectory() as directory):
                path = Path(directory)
                self.site(path)
                extra = path / name
                extra.parent.mkdir(parents=True, exist_ok=True)
                extra.write_text("<html>Unadmitted entry</html>", encoding="utf-8")
                self.seal(path)
                with self.assertRaisesRegex(ValueError, "Unadmitted.*" + name):
                    verify_complete_package(path)

    def test_complete_flag_requires_every_pinned_wheel_and_its_index(self):
        for name in ("wheels.json", "astronomy_engine-2.1.19-py3-none-any.whl",
                     "pyjokes-0.8.3-py3-none-any.whl"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory)
                self.site(path)
                (path / "python" / name).unlink()
                self.seal(path)  # Resealing cannot turn missing dependencies complete.
                with self.assertRaisesRegex(ValueError, "Incomplete game runtime"):
                    verify_complete_package(path)

    def test_wheel_index_must_match_exact_pinned_roster(self):
        for roster in ([], ["pyjokes-0.8.3-py3-none-any.whl"] * 2,
                       ["unadmitted-1.0-py3-none-any.whl"],
                       {"wheel": "pyjokes-0.8.3-py3-none-any.whl"}):
            with (self.subTest(roster=roster),
                  tempfile.TemporaryDirectory() as directory):
                path = Path(directory)
                self.site(path)
                (path / "python/wheels.json").write_text(json.dumps(roster))
                self.seal(path)
                with self.assertRaisesRegex(ValueError, "wheel index"):
                    verify_complete_package(path)


if __name__ == "__main__":
    unittest.main()
