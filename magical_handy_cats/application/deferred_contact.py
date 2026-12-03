"""Finite foreground contact intents, without replay or a second pet clock."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

ContactIntent = Literal["contact", "talk"]


@dataclass(frozen=True, slots=True)
class ContactIntentPorts:
    supported_idle: Callable[[], bool]
    sleeping: Callable[[], bool]
    critical_care: Callable[[], bool]
    visible: Callable[[], bool]
    prepare_stop: Callable[[], None]
    deliver: Callable[[ContactIntent], None]


@dataclass(frozen=True, slots=True)
class PendingContact:
    intent: ContactIntent
    expires_at: float


class DeferredContactCoordinator:
    """Coalesce one intent until safe arrival; never persist optional pointer input."""

    def __init__(self, ports: ContactIntentPorts) -> None:
        self.ports = ports
        self._pending: PendingContact | None = None

    @property
    def pending(self) -> bool:
        return self._pending is not None

    @property
    def intent(self) -> ContactIntent | None:
        return self._pending.intent if self._pending is not None else None

    def request(self, intent: ContactIntent, elapsed: float) -> None:
        self.ports.prepare_stop()
        self._pending = PendingContact(intent, elapsed + 30)

    def cancel(self) -> None:
        self._pending = None

    def advance(self, elapsed: float) -> bool:
        pending = self._pending
        if pending is None:
            return False
        if (
            self.ports.sleeping()
            or elapsed >= pending.expires_at
        ):
            self.cancel()
            return False
        if not self.ports.visible():
            # A new explicit menu talk can arrive after the pause command.
            # Later pause/suspend commands still cancel it at the host boundary.
            if pending.intent != "talk":
                self.cancel()
            return False
        if self.ports.critical_care() or not self.ports.supported_idle():
            return False
        # Clear before a callback can save, emit dialogue or request other care.
        self.cancel()
        self.ports.deliver(pending.intent)
        return True
