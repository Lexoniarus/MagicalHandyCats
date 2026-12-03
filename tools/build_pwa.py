"""Build a complete licensed Cat PWA, keeping private sources outside Git."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from runtime_inputs import runtime_fingerprint

ROOT = Path(__file__).resolve().parents[1]


def command(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True, encoding="utf-8").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT.parent / "builds/cat-pwa")
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()
    commit = command("git", "rev-parse", "HEAD")
    dirty = bool(command("git", "status", "--porcelain"))
    if args.release and dirty:
        raise ValueError("Release packaging requires a clean reviewed source commit")
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/prepare_runtime_assets.py"),
            "--source-root",
            str(args.source_root),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [sys.executable, str(ROOT / "tools/verify_runtime_assets.py")],
        check=True, cwd=ROOT,
    )
    public = ROOT / "web/public"
    runtime, python = public / "runtime", public / "python"
    runtime.mkdir(parents=True, exist_ok=True)
    python.mkdir(parents=True, exist_ok=True)
    pyodide = ROOT / "web/node_modules/pyodide"
    for name in (
        "pyodide.mjs",
        "pyodide.asm.mjs",
        "pyodide.asm.wasm",
        "python_stdlib.zip",
        "pyodide-lock.json",
    ):
        shutil.copyfile(pyodide / name, runtime / name)
    with ZipFile(python / "cat.zip", "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted((ROOT / "magical_handy_cats").rglob("*")):
            if path.is_file() and path.suffix in (".py", ".json"):
                archive.write(path, path.relative_to(ROOT).as_posix())
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "download",
            "--no-deps",
            "--only-binary=:all:",
            "-r",
            str(ROOT / "requirements.txt"),
            "--dest",
            str(python),
        ],
        check=True,
        cwd=ROOT,
    )
    wheels = sorted(path.name for path in python.glob("*.whl"))
    (python / "wheels.json").write_text(json.dumps(wheels) + "\n", encoding="utf-8")
    from PIL import Image

    icons = public / "icons"
    icons.mkdir(exist_ok=True)
    source = Image.open(public / "runtime-assets/pochi/idle.png").convert("RGBA")
    source = source.crop((0, 0, 64, 64))
    for size in (192, 512):
        icon = Image.new("RGBA", (size, size), "#faf4e9")
        cat = source.resize((size * 3 // 4, size * 3 // 4), Image.Resampling.NEAREST)
        icon.alpha_composite(cat, (size // 8, size // 8))
        icon.save(icons / f"icon-{size}.png")
    (public / "manifest.webmanifest").write_text(
        json.dumps(
            {
                "id": "./",
                "name": "MagicalHandyCats",
                "short_name": "Pochi",
                "lang": "de",
                "start_url": "./",
                "scope": "./",
                "display": "standalone",
                "orientation": "portrait-primary",
                "background_color": "#faf4e9",
                "theme_color": "#fadcb7",
                "icons": [
                    {
                        "src": f"icons/icon-{size}.png",
                        "sizes": f"{size}x{size}",
                        "type": "image/png",
                        "purpose": "any",
                    }
                    for size in (192, 512)
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (public / "build.json").write_text(
        json.dumps(
            {
                "sourceCommit": commit,
                "workingTreeDirty": dirty,
                "saveSchema": 10,
                "protocol": "cat-room/v1",
                "runtimeInputs": runtime_fingerprint(ROOT, commit),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if npm is None:
        raise ValueError("npm must be available for the pinned frontend build")
    subprocess.run(
        [sys.executable, str(ROOT / "tools/stage_runtime_notices.py")],
        check=True, cwd=ROOT,
    )
    subprocess.run([npm, "run", "build"], cwd=ROOT / "web", check=True)
    site = ROOT / "web/dist"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/stage_runtime_notices.py"),
         "--verify-site", str(site)], check=True, cwd=ROOT,
    )
    manifest = json.loads((site / "package-manifest.json").read_text())
    if not manifest["complete"]:
        raise ValueError("Incomplete PWA runtime cannot be packaged")
    output = args.output.resolve()
    if output.is_relative_to(ROOT.resolve()):
        raise ValueError("Complete game distributions must remain outside Git")
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"mhc-test-{commit[:12]}.zip"
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(site.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(site).as_posix())
    receipt = {
        "asset": target.name,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "source_commit": commit,
        "working_tree_dirty": dirty,
        "package_id": manifest["id"],
        "runtime_inputs": manifest["runtimeInputs"],
        "files": len(manifest["files"]),
    }
    target.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
