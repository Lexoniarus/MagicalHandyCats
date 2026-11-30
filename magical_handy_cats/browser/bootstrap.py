"""Compose the real Cat backend inside one browser worker and save namespace."""

from __future__ import annotations

import random
from pathlib import Path

from ..character.profile import CatProfile
from ..host.clock import SystemClock
from ..host.session import CatSession
from ..infrastructure.browser.persistence import publish_browser_database
from ..infrastructure.browser.social_fetch import BrowserSocialWorker
from ..infrastructure.sqlite.store import SqliteStateStore
from .endpoint import BrowserEndpoint


def create_browser_session(path: str) -> BrowserEndpoint:
    worker = BrowserSocialWorker()
    session = CatSession(
        SqliteStateStore(Path(path), publish=publish_browser_database),
        CatProfile.load(),
        SystemClock(),
        rng=random.Random(),
        worker=worker,
    )
    session.save()
    return BrowserEndpoint(session, worker.release)
