"""Optional semantic game presentation; no native window dependencies."""

from collections.abc import Callable
from dataclasses import dataclass

FrameMarker = Callable[[int], None]
Completed = Callable[[], None]


@dataclass(frozen=True, slots=True)
class GamePresentation:
    action: Callable[[str, int | tuple[int, ...] | None, FrameMarker, Completed], None]
    cancel: Callable[[], None]
    look: Callable[[tuple[float, float] | None], None]
