"""Prepare isolated SQLite fixtures; runtime callers supply their own revision.

This helper is test-only. Loading a fixture's revision here is intentional and
must never replace the desktop's last-successful-checkpoint conflict protection.
"""

from __future__ import annotations

from magical_handy_cats.application.session import SavedPetStore
from magical_handy_cats.application.settings import PetSettings
from magical_handy_cats.application.social_history import SocialContentHistory
from magical_handy_cats.application.storage_contracts import SaveRevision
from magical_handy_cats.pet.mind.adaptive_models import AdaptiveMemory
from magical_handy_cats.pet.mind.object_knowledge import ObjectMemorySnapshot
from magical_handy_cats.pet.state import PetState
from magical_handy_cats.world.contracts import WorldSnapshot


def save_test_session(
    store: SavedPetStore,
    pet: PetState,
    settings: PetSettings,
    *,
    adaptive: AdaptiveMemory | None = None,
    social_history: SocialContentHistory | None = None,
    world: WorldSnapshot | None = None,
    world_recovery_x: float = 0,
    object_memory: ObjectMemorySnapshot | None = None,
) -> SaveRevision:
    """Seed or explicitly replace a disposable fixture, never advance pet time."""
    loaded = store.load_session(now=pet.updated_at)
    return store.save(
        pet,
        settings,
        expected_revision=loaded.revision,
        adaptive=loaded.adaptive_memory if adaptive is None else adaptive,
        social_history=loaded.social_history
        if social_history is None
        else social_history,
        world=world,
        world_recovery_x=world_recovery_x,
        object_memory=object_memory,
    )
