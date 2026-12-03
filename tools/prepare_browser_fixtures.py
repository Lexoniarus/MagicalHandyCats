"""Create isolated CI save fixtures outside the published game directory."""

from __future__ import annotations

import random
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from magical_handy_cats.host.session import CatSession
    from magical_handy_cats.world.room import RoomPoint

    destination = ROOT / ".test-site" / "fixtures"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "blank.html").write_text(
        "<!doctype html><html lang='en'><title>Isolated CI fixture</title></html>",
        encoding="utf-8",
    )
    with tempfile.TemporaryDirectory() as directory:
        for name, game in (
            ("care-pause", "mastermind"),
            ("refusal", None),
            ("contact-idle", None),
            ("contact-petting", None),
            ("contact-incidental", None),
            ("activity-box", None),
            ("activity-carry", None),
        ):
            path = Path(directory) / f"{name}.sqlite3"
            session = CatSession.open(path, rng=random.Random(31))
            session.update_settings(
                auto_walk=False,
                auto_routine=False,
                spontaneous_talk=name == "contact-incidental",
            )
            if game is not None:
                if not session.open_game(game):
                    raise ValueError("The isolated fixture must admit its game")
            if name.startswith(("contact-", "activity-")):
                session._state.restore_checkpoint(
                    replace(
                        session._state.capture_checkpoint(),
                        satiety=90,
                        hydration=90,
                        energy=90,
                        hygiene=90,
                        fun=90,
                        affection=25 if name == "contact-petting" else 90,
                        social=30 if name == "contact-incidental" else 90,
                    )
                )
            else:
                session._state.restore_checkpoint(
                    replace(
                        session._state.capture_checkpoint(),
                        hygiene=50,
                    )
                )
                session.tick()
            # Fixtures may wait in CI before boot. Keep unrelated optional
            # activity out of those scenarios; only the box case admits it.
            session._activity.next_rest = session._state.lived_seconds + 10000
            session._activity.next_box = session._state.lived_seconds + (
                2 if name == "activity-box" else 10000
            )
            if name == "activity-carry":
                mouse = session._world.get(session._toy.instance_id)
                session._world.move_in_room(
                    mouse.instance_id,
                    RoomPoint(86, 55),
                    0,
                    expected_revision=mouse.revision,
                )
                session._toy._pending_return = True
            session.save()
            (destination / f"{name}.sqlite3").write_bytes(path.read_bytes())
    print("Prepared seven isolated saves outside the published game roster")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
