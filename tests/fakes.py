"""Deterministic clocks for real core session integration tests."""

from dataclasses import dataclass


@dataclass
class FakeClock:
    wall: float = 1_800_000_000.0
    uptime: float = 1000.0

    def wall_time(self) -> float:
        return self.wall

    def monotonic_time(self) -> float:
        return self.uptime

    def elapsed_time(self) -> float:
        return self.uptime

    def advance(self, seconds: float) -> None:
        self.wall += seconds
        self.uptime += seconds
