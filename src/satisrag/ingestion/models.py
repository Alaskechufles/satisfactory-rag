"""Typed copy of Docs.json: one model per kind of class, still shaped like the game data.

This layer only types and validates. Normalisation (rates per minute, tiers, unlocks, the
recipe graph, fluid units) belongs to the domain model built on top of it (F1.2).
"""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

NonEmptyStr = Annotated[str, Field(min_length=1)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Name(_Model):
    """Display name in both languages, as the game writes it (it may contain U+202F)."""

    en: NonEmptyStr
    es: NonEmptyStr


class Text(_Model):
    """Description in both languages. It may be empty."""

    en: str
    es: str


class ItemAmount(_Model):
    item: str
    amount: Annotated[int, Field(ge=1)]


class Form(StrEnum):
    SOLID = "RF_SOLID"
    LIQUID = "RF_LIQUID"
    GAS = "RF_GAS"


class SchematicType(StrEnum):
    MILESTONE = "EST_Milestone"
    TUTORIAL = "EST_Tutorial"
    ALTERNATE = "EST_Alternate"
    MAM = "EST_MAM"
    HARD_DRIVE = "EST_HardDrive"
    RESOURCE_SINK = "EST_ResourceSink"
    CUSTOM = "EST_Custom"
    CUSTOMIZATION = "EST_Customization"


class _Entity(_Model):
    class_name: str
    native_class: str
    """Short name of the game's C++ class, such as FGItemDescriptor."""


class Item(_Entity):
    name: Name
    description: Text
    form: Form


class Building(_Entity):
    name: Name
    description: Text
    power_consumption: Decimal | None
    """Megawatts, when the building has the field."""
    power_production: Decimal | None


class Recipe(_Entity):
    """Recipes have no description in Docs.json."""

    name: Name
    ingredients: tuple[ItemAmount, ...]
    products: Annotated[tuple[ItemAmount, ...], Field(min_length=1)]
    duration: Annotated[Decimal, Field(gt=0)]
    """Seconds per cycle."""
    machines: tuple[str, ...]
    """Production buildings (Build_...) that run the recipe."""
    handcraftable: bool
    """Made by hand at the Craft Bench or the Equipment Workshop."""
    build_gun: bool
    """Made with the Build Gun: the recipe is the construction cost of a building."""


class SchematicDependency(_Model):
    schematics: Annotated[tuple[str, ...], Field(min_length=1)]
    require_all: bool
    """False: purchasing any one of the schematics is enough."""


class Schematic(_Entity):
    name: Name | None
    """None for the few schematics the game leaves unnamed (Ficsmas trees, helmets)."""
    description: Text
    type: SchematicType
    tier: Annotated[int, Field(ge=0)]
    cost: tuple[ItemAmount, ...]
    unlocks_recipes: tuple[str, ...]
    depends_on: tuple[SchematicDependency, ...]


class GameData(_Model):
    items: dict[str, Item]
    recipes: dict[str, Recipe]
    buildings: dict[str, Building]
    schematics: dict[str, Schematic]
