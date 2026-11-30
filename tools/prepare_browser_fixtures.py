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

    destination = ROOT / ".test-site" / "fixtures"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "blank.html").write_text(
        "<!doctype html><html lang='en'><title>Isolated CI fixture</title></html>",
        encoding="utf-8",
    )
    with tempfile.TemporaryDirectory() as directory:
        for name, game in (("care-pause", "mastermind"), ("refusal", None)):
            path = Path(directory) / f"{name}.sqlite3"
            session = CatSession.open(path, rng=random.Random(31))
            session.update_settings(
                auto_walk=False, auto_routine=False, spontaneous_talk=False,
            )
            if game is not None:
                if not session.open_game(game):
                    raise ValueError("The isolated fixture must admit its game")
            session._state.restore_checkpoint(replace(
                session._state.capture_checkpoint(), hygiene=50,
            ))
            session.tick()
            session.save()
            (destination / f"{name}.sqlite3").write_bytes(path.read_bytes())
    print("Prepared two isolated saves outside the published game roster")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
