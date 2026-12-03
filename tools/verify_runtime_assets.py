"""Validate the closed runtime image roster before a complete game build."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path, PurePosixPath
from typing import Any


def verify(directory: Path) -> int:
    manifest: dict[str, Any] = json.loads(
        (directory / "manifest.json").read_text(encoding="utf-8")
    )
    roster: set[str] = set()
    root = Path(__file__).resolve().parents[1]
    admitted = json.loads(
        (root / "web/assets/provenance.json").read_text(encoding="utf-8")
    )
    emotes = json.loads(
        (root / "web/assets/emotes/provenance.json").read_text(encoding="utf-8")
    )
    speech_body = json.loads(
        (root / "web/assets/cat-ui-composition.json").read_text(encoding="utf-8")
    )
    derivatives = json.loads(
        (root / "web/assets/pochi-derivatives.json").read_text(encoding="utf-8")
    )["assets"]
    if not derivatives.keys() <= manifest["assets"].keys():
        raise ValueError("Missing approved Pochi derivative")
    for identity, row in manifest["assets"].items():
        relative = PurePosixPath(row["url"])
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or "\\" in row["url"]
            or ":" in row["url"]
            or relative.suffix != ".png"
        ):
            raise ValueError(f"Unsafe runtime image URL: {identity}")
        path = directory / relative
        data = path.read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError(f"Invalid runtime PNG: {identity}")
        width, height = struct.unpack(">II", data[16:24])
        if (width, height) != (row["width"], row["height"]):
            raise ValueError(f"Runtime PNG dimensions changed: {identity}")
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"Runtime image hash changed: {identity}")
        if identity == "ui.speech_body" and (
            row["sha256"] != speech_body["sha256"]
            or row.get("sourceComposition") != speech_body["sourceComposition"]
        ):
            raise ValueError("Speech outline differs from original pixel assembly")
        if identity in derivatives and any(
            row.get(field) != expected
            for field, expected in derivatives[identity].items()
        ):
            raise ValueError(
                f"Pochi derivative differs from reviewed receipt: {identity}"
            )
        if identity.startswith(("games.", "cards.")):
            source = row.get("sourceRelativePath", "")
            expected = (
                admitted["generated"].get(source)
                if identity.startswith("games.")
                else admitted["cards"].get(relative.name)
            )
            if (
                expected is None
                or row.get("sourceSha256") != expected["sha256"]
                or row["sha256"] != expected["sha256"]
            ):
                raise ValueError("Runtime game/card bytes differ from selected source")
        if identity.startswith("emotes."):
            expected = emotes["assets"].get(identity.removeprefix("emotes."))
            if (
                expected is None
                or row["sha256"] != expected["sha256"]
                or row.get("sourceSha256") != expected["sha256"]
                or row.get("sourceCommit") != emotes["sourceCommit"]
            ):
                raise ValueError("Runtime emote differs from pinned Aiko bytes")
        if relative.as_posix() in roster:
            raise ValueError("Duplicate runtime image path")
        roster.add(relative.as_posix())
    actual = {
        path.relative_to(directory).as_posix() for path in directory.rglob("*.png")
    }
    if actual != roster:
        raise ValueError("Runtime directory contains unlisted or missing images")
    clips = manifest["clips"]
    if len(clips) != 19 or sum(row["sourceFrames"] for row in clips.values()) != 126:
        raise ValueError("Pochi disposition coverage changed")
    for row in clips.values():
        if row["asset"] is None:
            if row["frames"]:
                raise ValueError("Unadmitted clip has runtime frames")
            continue
        asset = manifest["assets"][row["asset"]]
        for x, y, width, height in row["frames"]:
            if (
                width != 64
                or height != 64
                or min(x, y) < 0
                or x + width > asset["width"]
                or y + height > asset["height"]
            ):
                raise ValueError("Pochi frame lies outside its admitted strip")
    if len(clips["attack"]["frames"]) != 5:
        raise ValueError("Attack must exclude its two swipe-effect frames")
    if any(row["asset"] is None for row in clips.values()):
        raise ValueError("Every planned Pochi strip needs an admitted presentation")
    if clips["hurt"].get("sourceFrameIndices") != [0, 1, 2, 3, 4, 5, 7]:
        raise ValueError("Play brake must omit the red injury-flash source frame")
    if len(clips["hurt"]["frames"]) != 7 or clips["happy"]["durationMs"] != 120:
        raise ValueError("Reviewed play-brake or intake presentation changed")
    if manifest.get("playbackProfileVersion") != 1:
        raise ValueError("Missing versioned Pochi presentation profiles")
    for identity, profile in manifest["playbackProfiles"].items():
        clip = clips.get(profile.get("clip"))
        frames = clip["frames"] if clip is not None else profile.get("frames", [])
        sequence = profile["sequence"]
        if (
            not frames
            or not sequence
            or profile["durationMs"] <= 0
            or profile["maxCycles"] < 0
            or (profile["maxCycles"] == 0 and not profile["loop"])
            or any(
                type(index) is not int or not 0 <= index < len(frames)
                for index in sequence
            )
        ):
            raise ValueError(f"Invalid bounded Pochi playback profile: {identity}")
    if manifest["playbackProfiles"]["jump_landing"]["sequence"] != [6, 7, 8, 9]:
        raise ValueError("Ordinary landing must not contain rebound frames")
    if manifest["box"]["nativePoseUnion"] != [9, 14, 63, 61]:
        raise ValueError("Measured shared-box silhouette changed")
    if sum(key.startswith("cards.") for key in manifest["assets"]) != 53:
        raise ValueError("Blackjack deck is incomplete")
    if sum(key.startswith("emotes.") for key in manifest["assets"]) != 15:
        raise ValueError("The original fifteen Aiko emotes must stay complete")
    if sum(key.startswith("games.") for key in manifest["assets"]) != 33:
        raise ValueError("Selected game art roster changed")
    if manifest["care"]["bowl"]["catOriginRelativeNative"] != [-1, -56]:
        raise ValueError("Reviewed bowl contact translation changed")
    return len(roster)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parents[1] / "web/public/runtime-assets",
    )
    count = verify(parser.parse_args().directory)
    print(f"Verified {count} manifest-listed runtime PNGs and all 19 dispositions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
