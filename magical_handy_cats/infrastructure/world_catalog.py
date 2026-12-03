"""Compose domain identities independently from optional visual catalogs."""

from __future__ import annotations

from ..pet.animation.item_assets import ItemCatalog
from ..pet.food_catalog import FoodCatalog
from ..world.contracts import ObjectDefinition, ObjectInteraction


def build_domain_definitions(foods: FoodCatalog) -> tuple[ObjectDefinition, ...]:
    """Retain core capabilities without loading a character's artwork."""
    definitions: list[ObjectDefinition] = []
    for identity, profile in foods.foods.items():
        if identity != profile.id:
            raise ValueError(f"Inconsistent food identity: {identity}")
        definitions.append(
            ObjectDefinition(
                identity,
                identity,
                food_id=identity,
                interactions=frozenset((ObjectInteraction.EAT,)),
            )
        )
    return (
        *definitions,
        ObjectDefinition(
            "toy_mouse",
            "toy_mouse",
            interactions=frozenset((ObjectInteraction.PLAY,)),
            singleton=True,
        ),
        ObjectDefinition("cat_box", "cat_box", singleton=True),
        ObjectDefinition(
            "water",
            "water",
            interactions=frozenset((ObjectInteraction.DRINK,)),
        ),
        ObjectDefinition(
            "energy_drink",
            "energy_drink",
            interactions=frozenset((ObjectInteraction.DRINK,)),
        ),
        ObjectDefinition(
            "horoscope_book",
            "horoscope_book",
            interactions=frozenset((ObjectInteraction.READ,)),
        ),
    )


def build_food_object_definitions(
    foods: FoodCatalog,
    items: ItemCatalog,
) -> tuple[ObjectDefinition, ...]:
    """Reference existing IDs only; energy drinks need their own future rules."""
    definitions: list[ObjectDefinition] = []
    for food_id, profile in foods.foods.items():
        visual = items.foods.get(food_id)
        if profile.id != food_id or visual is None or visual.key != food_id:
            raise ValueError(f"Food and visual identities disagree: {food_id}")
        definitions.append(
            ObjectDefinition(
                definition_id=food_id,
                asset_id=visual.key,
                food_id=profile.id,
                interactions=frozenset((ObjectInteraction.EAT,)),
            )
        )
    return tuple(definitions)


def build_consumable_definitions(
    foods: FoodCatalog,
    items: ItemCatalog,
) -> tuple[ObjectDefinition, ...]:
    """Food and energy-drink capabilities, with effects owned by pet policies."""
    definitions = build_food_object_definitions(foods, items)
    drink = items.foods.get("energy_drink")
    if drink is None or drink.key != "energy_drink":
        raise ValueError("Missing canonical energy-drink visual")
    return (
        *definitions,
        ObjectDefinition(
            "energy_drink",
            drink.key,
            interactions=frozenset((ObjectInteraction.DRINK,)),
        ),
    )


def build_world_definitions(
    foods: FoodCatalog,
    items: ItemCatalog,
) -> tuple[ObjectDefinition, ...]:
    return (
        *build_consumable_definitions(foods, items),
        *(
            ObjectDefinition(
                key, key, interactions=frozenset((ObjectInteraction.READ,))
            )
            for key in items.readables
        ),
    )
