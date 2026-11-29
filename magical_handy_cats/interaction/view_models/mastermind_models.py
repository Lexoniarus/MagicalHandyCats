from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CodeView:
    slots: tuple[str | None, ...] = (None,) * 4
