"""Cat naps, independent of a human clock or learned computer activity."""

from __future__ import annotations

from ..pet.mind.adaptive import AdaptiveRoutine
from ..pet.mind.adaptive_models import AdaptiveMemory
from ..pet.sleep import SleepContext


class RoomRoutine(AdaptiveRoutine):
    """Reuse contact/history contracts without sampling or training a rhythm."""

    def __init__(
        self, memory: AdaptiveMemory | None = None, *, last_input_elapsed: float = 0
    ) -> None:
        super().__init__(memory)
        self.last_input_elapsed = last_input_elapsed

    def sleep_context(self, *, observed: bool = False) -> SleepContext:
        # Contact/history remain canonical; cats do not inherit a human night.
        return SleepContext(cat_naps=True, last_input_elapsed=self.last_input_elapsed)
