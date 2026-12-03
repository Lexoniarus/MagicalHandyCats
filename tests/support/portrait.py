"""Exercise the actual foreground movement handshake in endpoint integration tests."""

from collections.abc import Callable
from typing import Any

from magical_handy_cats.host.session import CatSession


def present_motion(
    session: CatSession,
    send: Callable[[str, dict[str, Any]], dict[str, Any]],
) -> None:
    motion = session.public_projection()["presentation"]["motion"]
    if motion is None or motion["lifecycle"] == "running":
        return
    name = "motion_ready" if motion["lifecycle"] == "planned" else "motion_presented"
    reply = send(
        name,
        {
            "motion_id": motion["id"],
            "episode_id": motion["episode_id"],
            "generation": motion["generation"],
        },
    )
    if not reply["ok"] or reply["result"] is not True:
        raise AssertionError(f"Foreground receipt was rejected: {reply}")


def present_toy_inspection(
    session: CatSession,
    send: Callable[[str, dict[str, Any]], dict[str, Any]],
) -> None:
    """Complete real, time-qualified visible inspection before solo mouse play."""
    items = session._portrait_items
    target = items.interaction.instance_id or items.awareness.instance_for_record(
        items.interaction.memory_id or ""
    )
    if target != session._toy.instance_id:
        return
    view = items.presentation()
    feedback = view["feedback"]
    if feedback is not None and feedback["elapsed"] >= feedback["duration"]:
        send("object_feedback_ack", {"feedback_id": feedback["id"]})
    inspection = view["inspection"]
    if (
        inspection is not None
        and view["elapsed"] - inspection["started_at"] >= inspection["duration"]
    ):
        send("item_inspected", {"inspection_id": inspection["id"]})
