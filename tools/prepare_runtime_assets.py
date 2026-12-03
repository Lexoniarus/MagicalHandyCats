"""Extract only selected runtime art; private paid originals never enter Git."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import shutil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PAID_TERMS = {
    "pochi": "https://toffeecraft.itch.io/cat-retro",
    "mobile": "https://toffeecraft.itch.io/pet-virtual-mobile-pixel-asset",
    "ui": "https://toffeecraft.itch.io/cat-user-interface",
}
SOURCES = {
    "room": "RetroCatsPaid/RetroCatsPaid/Catroom/Catroompaid.png",
    "fixtures": "PetMobileGameAsset/PetMobileGameAsset/Furnitures,Playgrounds,Toys.png",
    "background": "PetMobileGameAsset/PetMobileGameAsset/Backgrounds/Classic/2.png",
    "ui": "CatUIPaid/CatUIPaid/catUI.png",
    "brush": "PetMobileGameAsset/PetMobileGameAsset/Bunnies/BunnyStuffs/HairBrush.png",
    "catfood": "RetroCatsPaid/RetroCatsPaid/CatItems/CatToys/catfood.png",
    "fish": "RetroCatsPaid/RetroCatsPaid/CatItems/CatToys/fish.png",
}
ROOM_PARTS = {
    "perch": ("room", [582, 16, 667, 191]),
    "stairs": ("room", [559, 225, 670, 383]),
    "bed": ("room", [202, 138, 312, 220]),
    "bed-front": ("room", [202, 200, 312, 220]),
    "food": ("room", [268, 621, 311, 658]),
    "water": ("room", [396, 438, 439, 475]),
    "mouse": ("room", [454, 623, 506, 656]),
    "plant": ("room", [140, 299, 185, 407]),
    "window": ("fixtures", [527, 16, 594, 83]),
    "clock": ("fixtures", [992, 129, 1008, 143]),
    "lamp": ("fixtures", [398, 992, 434, 1034]),
    "brush": ("brush", [2, 0, 13, 32]),
}
UI_PARTS = {
    "status": [230, 198, 296, 217],
    "wish": [310, 230, 376, 249],
    "button": [128, 800, 176, 816],
    "active_button": [0, 800, 48, 816],
    "secondary_button": [0, 736, 48, 752],
    "dialog": [111, 818, 209, 879],
    "square": [0, 256, 16, 272],
    "gear": [80, 528, 96, 544],
    "paw": [327, 153, 362, 183],
    "arrow_back": [272, 708, 320, 732],
    "arrow_next": [336, 708, 384, 732],
    "cat_play": [229, 819, 392, 877],
    "speech": [215, 663, 247, 681],
    "speech_body": [215, 663, 247, 679],
    "speech_tail": [238, 677, 245, 681],
    "history_frame": [0, 818, 97, 879],
    "ear_cream_top": [263, 454, 348, 489],
    "ear_cream_top_left": [263, 454, 291, 489],
    "ear_cream_top_middle": [291, 454, 320, 489],
    "ear_cream_top_right": [320, 454, 348, 489],
    "ear_cream_left": [263, 489, 273, 549],
    "ear_cream_right": [338, 489, 348, 549],
    "ear_cream_bottom": [263, 549, 348, 569],
    "ear_cream_bottom_left": [263, 549, 283, 569],
    "ear_cream_bottom_middle": [283, 549, 328, 569],
    "ear_cream_bottom_right": [328, 549, 348, 569],
    "ear_cream_fill": [274, 480, 338, 488],
    "ear_blue_top": [358, 581, 443, 616],
    "ear_blue_top_left": [358, 581, 386, 616],
    "ear_blue_top_middle": [386, 581, 415, 616],
    "ear_blue_top_right": [415, 581, 443, 616],
    "ear_blue_left": [358, 616, 368, 676],
    "ear_blue_right": [433, 616, 443, 676],
    "ear_blue_bottom": [358, 676, 443, 696],
    "ear_blue_bottom_left": [358, 676, 378, 696],
    "ear_blue_bottom_middle": [378, 676, 423, 696],
    "ear_blue_bottom_right": [423, 676, 443, 696],
    "ear_blue_fill": [369, 607, 433, 615],
}
# Names, authored frame counts, provisional milliseconds, baseline, disposition.
CLIPS = {
    "idle": ("Idle", 6, 180, 64, "default"),
    "running": ("Running", 6, 90, 58, "movement"),
    "jump": ("Jump", 12, 90, 64, "support_transition"),
    "sleeping": ("Sleeping", 4, 350, 64, "confirmed_sleep"),
    "happy": ("Happy", 10, 120, 62, "care_composition"),
    "crying": ("Crying", 4, 240, 64, "missed_toy_catch"),
    "tickle": ("Tickle", 4, 160, 64, "accepted_affection"),
    "chilling": ("Chilling", 8, 260, 64, "quiet_company"),
    "dance": ("Dance", 4, 140, 64, "confirmed_celebration"),
    "surprised": ("Surprised", 4, 180, 64, "supported_surprise"),
    "excited": ("Excited", 3, 140, 64, "confirmed_success"),
    "box_1": ("Box1", 12, 180, 61, "whole_box_activity"),
    "box_2": ("Box2", 10, 180, 61, "whole_box_activity"),
    "box_3": ("Box3", 12, 160, 61, "whole_box_activity"),
    "attack": ("Attack", 7, 100, 58, "optional_toy_reach_0_4"),
    "hurt": ("Hurt", 8, 90, 64, "clean_play_brake"),
    "dead_1": ("Dead1", 6, 100, 64, "clean_playful_flop"),
    "dead_2": ("Dead2", 5, 160, 58, "neutral_rest_settle"),
    "dead": ("Dead", 1, 3000, 64, "belly_invitation"),
}

# Only these exact source colors belong to the unwanted neck/trail effect.
# Ear pink, blush, dark-brown outline and every other source pixel are locked.
FLOP_RED = frozenset({
    (90, 17, 17, 255),
    (123, 24, 24, 255),
    (147, 32, 32, 255),
    (135, 24, 24, 255),
})
FLOP_TRAIL = frozenset({
    (4, 41, 58),
    (5, 40, 58),
    (5, 41, 58),
    (5, 41, 59),
    (5, 41, 60),
})


def clean_playful_flop(source: Any) -> tuple[Any, dict[str, Any]]:
    """Repair the approved red mask with native cream/outline or transparency."""
    result = source.copy()
    changes: list[list[int]] = []
    boundary_count = 0
    for y in range(source.height):
        for x in range(source.width):
            if source.getpixel((x, y)) not in FLOP_RED:
                continue
            edge = any(
                source.getpixel((x + dx, y + dy))[3] == 0
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            )
            boundary_count += int(edge)
            replacement = (54, 32, 16, 255) if edge else (255, 255, 227, 255)
            if (x // 64, x % 64, y) in FLOP_TRAIL:
                replacement = (0, 0, 0, 0)
            result.putpixel((x, y), replacement)
            changes.append([x // 64, x % 64, y])
    if len(changes) != 109 or boundary_count != 53:
        raise ValueError("Playful flop source mask differs from reviewed 109 pixels")
    return result, {
        "operation": "manual_native_palette_mask_cleanup_v1",
        "changedPixels": changes,
        "changedPixelCount": len(changes),
        "sourceTransparencyBoundaryPixels": boundary_count,
        "removedTrailPixels": [list(point) for point in sorted(FLOP_TRAIL)],
        "palette": [[54, 32, 16, 255], [255, 255, 227, 255], [0, 0, 0, 0]],
        "preserveOutsideMask": True,
        "purpose": "Playful side flop and reversed existing-frame recovery",
    }


def assemble_empty_box(source: Any, image_module: Any) -> tuple[Any, Any]:
    """Keep exact cardboard fragments; fill only the hidden rear rim/interior."""
    # Cat colors are distinct from the original cardboard and its ink outline.
    cat_colors = {
        (54, 32, 16, 255),
        (201, 172, 153, 255),
        (192, 161, 141, 255),
        (255, 255, 227, 255),
        (219, 127, 127, 255),
        (225, 151, 146, 255),
        (255, 255, 255, 255),
        (234, 234, 211, 255),
        (33, 33, 33, 255),
    }
    result = image_module.new("RGBA", (64, 64))
    fragments = image_module.new("RGBA", (64, 64))
    # One manual native-pixel diamond behind the unchanged front/flap fragments.
    # Each tuple is (row, left inclusive, right exclusive); no resampling occurs.
    rear_rows = (
        (32, 30, 35),
        (33, 26, 39),
        (34, 22, 43),
        (35, 18, 46),
        (36, 16, 48),
        (37, 17, 47),
        (38, 20, 44),
        (39, 23, 41),
        (40, 26, 38),
        (41, 29, 35),
        (42, 31, 33),
    )
    for y, left, right in rear_rows:
        for x in range(left, right):
            color = (
                (1, 1, 14, 255)
                if x in (left, right - 1) or y == 32
                else (153, 79, 57, 255)
            )
            result.putpixel((x, y), color)
    for y in range(35, 61):
        for x in range(9, 54):
            pixel = source.getpixel((x, y))
            if pixel[3] and pixel not in cat_colors:
                fragments.putpixel((x, y), pixel)
                result.putpixel((x, y), pixel)
    return result, fragments


def assemble_box_reveal(source: Any, empty: Any, front: Any, image_module: Any) -> Any:
    """Lower existing head pixels behind the fixed box for a reversible reveal."""
    cat = image_module.new("RGBA", (64, 64))
    for y in range(44):
        for x in range(64):
            pixel = source.getpixel((x, y))
            if pixel[3] and not front.getpixel((x, y))[3]:
                cat.putpixel((x, y), pixel)
    result = image_module.new("RGBA", (5 * 64, 64))
    for index, shift in enumerate((16, 12, 8, 4, 0)):
        frame = empty.copy()
        frame.alpha_composite(cat, (0, shift))
        frame.alpha_composite(front)
        # The final frame is the exact original composite, with no derivative rim.
        if shift == 0:
            frame = source.copy()
        result.alpha_composite(frame, (index * 64, 0))
    return result


def pose_bounds(strip: Any, count: int) -> list[int]:
    """Measure the native alpha union; this is not support/collision admission."""
    bounds = [strip.crop((i * 64, 0, (i + 1) * 64, 64)).getbbox() for i in range(count)]
    occupied = [bound for bound in bounds if bound is not None]
    return [
        min(b[0] for b in occupied),
        min(b[1] for b in occupied),
        max(b[2] for b in occupied),
        max(b[3] for b in occupied),
    ]


def playback_profiles() -> dict[str, Any]:
    """Share exact finite profiles with the backend's bounded action owner."""
    data = json.loads(
        (ROOT / "magical_handy_cats/data/pochi_playback.json").read_text(
            encoding="utf-8"
        )
    )
    if data.get("version") != 1 or not isinstance(data.get("profiles"), dict):
        raise ValueError("Unsupported Pochi playback profiles")
    profiles: dict[str, Any] = data["profiles"]
    return profiles


SPEECH_BODY_COMPOSITION: dict[str, Any] = {
    "operation": "tile_original_strip",
    "bodyCrop": [215, 663, 247, 679],
    "stripCrop": [219, 678, 238, 679],
    "destination": [4, 15, 29, 16],
    "preserveOutsideDestination": True,
}


def assemble_speech_body(source: Any) -> Any:
    """Close the source's baked tail notch using its intact original outline."""
    body = source.crop(tuple(SPEECH_BODY_COMPOSITION["bodyCrop"]))
    strip = source.crop(tuple(SPEECH_BODY_COMPOSITION["stripCrop"]))
    for x in range(4, 29, strip.width):
        body.paste(strip.crop((0, 0, min(strip.width, 29 - x), 1)), (x, 15))
    return body


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RuntimeAssetBuilder:
    """One explicit output owner, with per-export provenance and hash receipts."""

    def __init__(self, source: Path, output: Path) -> None:
        self.source = source
        self.output = output
        self.image: Any = importlib.import_module("PIL.Image")
        self.assets: dict[str, Any] = {}
        self.sources: dict[str, Any] = {}

    def original(self, identity: str, relative: str) -> Any:
        path = self.source / relative
        pins = json.loads(
            (ROOT / "web/assets/paid-source-hashes.json").read_text(encoding="utf-8")
        )
        if digest(path) != pins[relative]:
            raise ValueError(f"Private source hash mismatch: {relative}")
        self.sources[identity] = {
            "relativeSource": relative,
            "sha256": digest(path),
            "license": "LicenseRef-ToffeeCraft-Paid",
            "terms": PAID_TERMS[
                "ui"
                if identity == "ui"
                else ("pochi" if relative.startswith("RetroCatsPaid/") else "mobile")
            ],
        }
        return self.image.open(path).convert("RGBA")

    def export(
        self,
        key: str,
        image: Any,
        url: str,
        source: str,
        crop: list[int] | None = None,
    ) -> None:
        path = self.output / url
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
        self.assets[key] = {
            "url": url,
            "width": image.width,
            "height": image.height,
            "anchor": [0, 0],
            "sha256": digest(path),
            "sourceId": source,
            "sourceCrop": crop,
        }

    def preserve_source_bytes(self, key: str, source: Path) -> None:
        """Generated art and CC0 cards need no raster or metadata rewrite."""
        row = self.assets[key]
        shutil.copyfile(source, self.output / row["url"])
        row["sha256"] = row["sourceSha256"] = digest(source)
        row["sourceRelativePath"] = source.relative_to(ROOT).as_posix()
        row["transform"] = "Verbatim selected runtime PNG bytes"

    def build(self) -> dict[str, Any]:
        images = {key: self.original(key, path) for key, path in SOURCES.items()}
        for name, (source, crop) in ROOM_PARTS.items():
            self.export(
                f"room.{name}",
                images[source].crop(tuple(crop)),
                f"room/{name}.png",
                source,
                crop,
            )
        for name, crop in UI_PARTS.items():
            selected = (
                assemble_speech_body(images["ui"])
                if name == "speech_body"
                else images["ui"].crop(tuple(crop))
            )
            self.export(
                f"ui.{name}",
                selected,
                f"ui/{name}.png",
                "ui",
                crop,
            )
            if name == "speech_body":
                row = self.assets["ui.speech_body"]
                row["sourceComposition"] = SPEECH_BODY_COMPOSITION
                receipt = json.loads(
                    (ROOT / "web/assets/cat-ui-composition.json").read_text(
                        encoding="utf-8"
                    )
                )
                if (
                    row["sha256"] != receipt["sha256"]
                    or row["sourceComposition"] != receipt["sourceComposition"]
                ):
                    raise ValueError("Original speech outline composition changed")
        for name, source, crop in (
            ("dry_food", "room", [528, 554, 561, 597]),
            ("wet_food", "catfood", [0, 0, 32, 32]),
            ("cat_treat", "fish", [0, 0, 16, 16]),
        ):
            self.export(
                f"items.{name}",
                images[source].crop(tuple(crop)),
                f"items/{name}.png",
                source,
                crop,
            )
        # Preserve the approved wall/baseboard; extend only the original floor.
        background = self.image.new("RGBA", (180, 320))
        background.alpha_composite(images["background"].crop((0, 0, 180, 175)))
        background.alpha_composite(
            images["background"].crop((0, 233, 180, 320)),
            (0, 175),
        )
        for y in range(262, 320, 51):
            height = min(51, 320 - y)
            background.alpha_composite(
                images["background"].crop((0, 269, 180, 269 + height)),
                (0, y),
            )
        self.export("room.background", background, "room/background.png", "background")
        clips: dict[str, Any] = {}
        profiles = playback_profiles()
        for key, (name, count, timing, baseline, disposition) in CLIPS.items():
            relative = f"RetroCatsPaid/RetroCatsPaid/Cats/Sprites/{name}.png"
            strip = self.original(f"pochi.{key}", relative)
            if strip.size != (count * 64, 64):
                raise ValueError(f"Unexpected native Pochi strip: {name}")
            source_sequence = (
                list(range(5))
                if key == "attack"
                else [0, 1, 2, 3, 4, 5, 7]
                if key == "hurt"
                else list(range(count))
            )
            composition = None
            if key == "dead_1":
                strip, composition = clean_playful_flop(strip)
            exported_count = len(source_sequence)
            selected = self.image.new("RGBA", (exported_count * 64, 64))
            for index, original_index in enumerate(source_sequence):
                selected.paste(
                    strip.crop((original_index * 64, 0, (original_index + 1) * 64, 64)),
                    (index * 64, 0),
                )
            self.export(f"pochi.{key}", selected, f"pochi/{key}.png", f"pochi.{key}")
            self.assets[f"pochi.{key}"]["anchor"] = [32, baseline]
            self.assets[f"pochi.{key}"]["sourceFrameIndices"] = source_sequence
            if composition is not None:
                self.assets[f"pochi.{key}"]["sourceComposition"] = composition
            clips[key] = {
                "asset": f"pochi.{key}",
                "sourceFrames": count,
                "disposition": disposition,
                "frames": [[i * 64, 0, 64, 64] for i in range(exported_count)],
                "sequence": list(range(exported_count)),
                "sourceFrameIndices": source_sequence,
                "durationMs": timing,
                "timingStatus": "provisional",
                "loop": key in ("idle", "running", "sleeping", "chilling"),
                "maxCycles": profiles[key]["maxCycles"],
                "baselineY": baseline,
                "pivot": [32, baseline],
                "facing": "right"
                if key in ("running", "jump", "attack", "dead_2")
                else "front_three_quarter",
                "mirrorSockets": True,
                "preserveSourceBob": True,
                "nativePoseUnion": pose_bounds(selected, exported_count),
                "footprintStatus": (
                    "Alpha union only; support admission is backend-owned"
                ),
            }
            if key == "running":
                clips[key]["sockets"] = {
                    "mouth": [[43, y] for y in (36, 38, 39, 40, 41, 39)]
                }
            if key == "idle":
                clips[key]["sockets"] = {
                    "mouth": [[13, y] for y in (33, 33, 34, 34, 34, 33)]
                }
            if key == "box_3":
                original_frame = strip.crop((0, 0, 64, 64))
                empty_box, box_front = assemble_empty_box(original_frame, self.image)
                self.export(
                    "room.box-empty", empty_box, "room/box-empty.png", "pochi.box_3"
                )
                self.assets["room.box-empty"]["anchor"] = [32, 61]
                self.assets["room.box-empty"]["sourceComposition"] = {
                    "operation": (
                        "original_cardboard_fragments_manual_native_palette_rim_v1"
                    ),
                    "sourceFrame": 0,
                    "preserveRows": [44, 61],
                    "reviewStatus": (
                        "Private complete transition preview; gameplay review pending"
                    ),
                }
                reveal = assemble_box_reveal(
                    original_frame, empty_box, box_front, self.image
                )
                self.export(
                    "pochi.box-reveal", reveal, "pochi/box-reveal.png", "pochi.box_3"
                )
                self.assets["pochi.box-reveal"]["anchor"] = [32, 61]
                self.assets["pochi.box-reveal"]["sourceComposition"] = {
                    "operation": (
                        "original_head_vertical_reveal_behind_original_flaps_v1"
                    ),
                    "sourceFrame": 0,
                    "headOffsets": [16, 12, 8, 4, 0],
                    "finalFrameVerbatim": True,
                    "reviewStatus": "Reveal only; not an authored floor-to-box jump",
                }
        for profile in profiles.values():
            if "clip" in profile:
                clip = clips[profile["clip"]]
                profile.update({
                    "asset": clip["asset"],
                    "frames": clip["frames"],
                    "pivot": clip["pivot"],
                })
        generated = ROOT / "web/assets/generated"
        imported = json.loads(
            (ROOT / "web/assets/provenance.json").read_text(encoding="utf-8")
        )
        for game in sorted(generated.iterdir()):
            if not game.is_dir():
                continue
            for path in sorted(game.glob("*.png")):
                image = self.image.open(path).convert("RGBA")
                key = f"games.{game.name}.{path.stem}"
                self.export(key, image, f"games/{game.name}/{path.name}", "generated")
                record = imported["generated"][path.relative_to(ROOT).as_posix()]
                if digest(path) != record["sha256"]:
                    raise ValueError(f"Imported game asset hash mismatch: {path.name}")
                self.assets[key]["anchor"] = record.get("anchor", [0, 0])
                self.preserve_source_bytes(key, path)
        for path in sorted((ROOT / "web/assets/cards").glob("*.png")):
            if digest(path) != imported["cards"][path.name]["sha256"]:
                raise ValueError(f"Imported card hash mismatch: {path.name}")
            key = f"cards.{path.stem}"
            self.export(
                key,
                self.image.open(path).convert("RGBA"),
                f"cards/{path.name}",
                "kenney_cards",
            )
            self.preserve_source_bytes(key, path)
        emote_receipt = json.loads(
            (ROOT / "web/assets/emotes/provenance.json").read_text(encoding="utf-8")
        )
        for name, record in emote_receipt["assets"].items():
            path = ROOT / record["path"]
            if digest(path) != record["sha256"]:
                raise ValueError(f"Pinned Aiko emote bytes changed: {name}")
            key = f"emotes.{name}"
            self.export(
                key,
                self.image.open(path).convert("RGBA"),
                f"emotes/{path.name}",
                "kenney_emotes",
            )
            self.preserve_source_bytes(key, path)
            self.assets[key]["license"] = "CC0-1.0"
            self.assets[key]["sourceCommit"] = emote_receipt["sourceCommit"]
        geometry = json.loads(
            (ROOT / "magical_handy_cats/data/portrait_room.json").read_text(
                encoding="utf-8"
            )
        )
        for variant, spec in geometry["variants"].items():
            tree = images["room"].crop(tuple(spec["sourceCrop"]))
            foregrounds: dict[str, Any] = {}
            for support in spec["supports"]:
                row = support.get("foregroundRow")
                if row is None:
                    continue
                # Original alpha/pixels only. Keep the front half of the support
                # and material below it; the post above stays behind the cat.
                mask = self.image.new("RGBA", tree.size)
                first_row = math.ceil(row)
                mask.alpha_composite(
                    tree.crop((0, first_row, tree.width, tree.height)), (0, first_row)
                )
                key = f"room.{variant}-{support['id']}-front"
                self.export(
                    key,
                    mask,
                    f"room/{variant}-{support['id']}-front.png",
                    "room",
                    spec["sourceCrop"],
                )
                self.assets[key]["alphaMask"] = {"rows": [first_row, tree.height]}
                foregrounds[support["id"]] = {
                    "asset": key,
                    "origin": spec["origin"],
                    "scale": spec["scale"],
                }
            spec["foregrounds"] = foregrounds
        objects = [
            ("lamp", [76.5, 8], 0.75, 0),
            ("window", [60, 73], 0.9, 1),
            ("clock", [35, 62], 0.9, 1),
            ("plant", [156, 166], 0.4, 209),
            ("bed", [97, 208], 0.7, 266),
            ("food", [65, 288], 0.7, 314),
            ("water", [100, 288], 0.7, 314),
            ("mouse", [13, 300], 0.4, 315),
        ]
        return {
            "version": 1,
            "scene": {"width": 180, "height": 320, "floorTop": 188},
            "assets": self.assets,
            "clips": clips,
            "playbackProfileVersion": 1,
            "playbackProfiles": profiles,
            "box": {
                "emptyAsset": "room.box-empty",
                "compositeClips": ["box_1", "box_2", "box_3"],
                "pivot": [32, 61],
                "scale": 0.7,
                "nativePoseUnion": [9, 14, 63, 61],
                "entryProfile": "box_reveal",
                "exitProfile": "box_hide",
                "composition": "Replace empty box and regular cat with one composite",
                "transitionStatus": (
                    "Reveal/hide is derived; floor approach needs motion admission"
                ),
            },
            "toyCarry": {
                "asset": "room.mouse",
                "scale": 0.28,
                "gripNative": [12, 3],
                "actorSocket": "mouth",
                "actorClip": "running",
                "mirrorWithActor": True,
                "layerOrder": ["cat", "toy"],
                "reviewStatus": (
                    "Measured six-cell source composition; runtime review pending"
                ),
            },
            "room": {
                "background": "room.background",
                "objects": [
                    {"id": n, "asset": f"room.{n}", "origin": p, "scale": s, "depth": d}
                    for n, p, s, d in objects
                ],
                "variants": {
                    key: {"asset": f"room.{key}", **value}
                    for key, value in geometry["variants"].items()
                },
                "geometry": geometry,
            },
            "care": {
                "bowl": {
                    "frame": 5,
                    "clip": "happy",
                    "catOriginRelativeNative": [-1, -56],
                    "scale": 0.7,
                    "layerOrder": ["bowl", "cat"],
                    "contacts": {
                        "mouth": [22, 54],
                        "leftPaw": [11, 59],
                        "rightPaw": [26, 60],
                    },
                    "durationMs": 1200,
                },
                "bed": {
                    "origin": [113, 213],
                    "frontOrigin": [97, 251.4],
                    "scale": 0.7,
                    "foreground": "room.bed-front",
                },
                "groom": {
                    "asset": "room.brush",
                    "anchorNative": [5.5, 5],
                    "rotation": 135,
                    "catFrame": 0,
                    "contactNative": [[39, 44], [40, 48]],
                    "scale": 0.5,
                },
            },
            "games": {
                game.name: {
                    path.stem: f"games.{game.name}.{path.stem}"
                    for path in sorted(game.glob("*.png"))
                }
                for game in generated.iterdir()
                if game.is_dir()
            },
            "items": {
                key: f"items.{key}" for key in ("dry_food", "wet_food", "cat_treat")
            },
            "provenance": {
                "sources": self.sources,
                "termsReviewed": "2026-11-30",
                "distribution": "Only as part of the complete game",
            },
            "constraints": [
                "Mastermind feedback needs cream backing and text counts",
                "No per-frame care, consumption or rewards",
                "No runtime claim from static source validation",
            ],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "web/public/runtime-assets"
    )
    args = parser.parse_args()
    output = args.output.resolve()
    allowed = ROOT.resolve() / "web/public/runtime-assets"
    if output != allowed:
        raise ValueError("Runtime output must be the ignored project staging directory")
    output.mkdir(parents=True, exist_ok=True)
    # Only this owned directory is rebuilt. Reject directory links before mutation.
    if output.is_symlink():
        raise ValueError("Runtime output cannot be a symlink")
    for child in output.iterdir():
        if child.is_symlink():
            raise ValueError("Runtime staging cannot contain symlinks")
    builder = RuntimeAssetBuilder(args.source_root.resolve(), output)
    manifest = builder.build()
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Prepared {len(builder.assets)} selected runtime images in ignored staging")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
