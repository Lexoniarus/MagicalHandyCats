"""Nonconsuming use is an explicit result, separate from food disposition."""

from enum import StrEnum


class ObjectUseOutcome(StrEnum):
    CONSUMED = "consumed"
    PLAYED = "played"
    RETURNED = "returned"
    INTERRUPTED = "interrupted"
