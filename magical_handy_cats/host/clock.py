"""Inject wall time and elapsed time without sampling desktop activity."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from typing import Protocol


class SessionClock(Protocol):
    def wall_time(self) -> float: ...

    def monotonic_time(self) -> float: ...

    def elapsed_time(self) -> float | None: ...


class SystemClock:
    def __init__(self) -> None:
        self._elapsed: Callable[[], float | None]
        if sys.platform == "win32":
            from ctypes import WinDLL, c_ulonglong

            uptime = WinDLL("kernel32", use_last_error=True).GetTickCount64
            uptime.argtypes = []
            uptime.restype = c_ulonglong
            self._elapsed = lambda: float(uptime()) / 1000
        elif sys.platform == "linux":
            self._elapsed = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
        else:
            # Let ActiveSessionClock use its explicit wall-clock fallback.
            self._elapsed = lambda: None

    def wall_time(self) -> float:
        return time.time()

    def monotonic_time(self) -> float:
        return time.monotonic()

    def elapsed_time(self) -> float | None:
        """Read suspend-inclusive uptime where the host provides it."""
        return self._elapsed()
