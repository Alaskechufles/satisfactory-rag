"""From the English and Spanish Docs.json to typed game data.

Both files describe the same classes with the same numbers; only the texts change. Each class
is parsed twice, once from each file, and the two results must be equal apart from the texts.
That turns a mixed-up pair of files (another game version, a modded file) into an error.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pydantic import BaseModel, ValidationError

from satisrag.ingestion import unreal
from satisrag.ingestion.models import (
    Building,
    Form,
    GameData,
    Item,
    ItemAmount,
    Name,
    Recipe,
    Schematic,
    SchematicDependency,
    SchematicType,
    Text,
)
from satisrag.ingestion.reader import Block, DocsJsonError, RawClass, read_docs

ITEM_FAMILIES: Final = frozenset(
    {
        "FGResourceDescriptor",
        "FGItemDescriptor",
        "FGItemDescriptorBiomass",
        "FGItemDescriptorNuclearFuel",
        "FGItemDescriptorPowerBoosterFuel",
        "FGEquipmentDescriptor",
        "FGConsumableDescriptor",
        "FGPowerShardDescriptor",
        "FGAmmoTypeProjectile",
        "FGAmmoTypeSpreadshot",
        "FGAmmoTypeInstantHit",
    }
)
BUILDING_FAMILY_PREFIX: Final = "FGBuildable"
EXTRA_BUILDING_FAMILIES: Final = frozenset({"FGPipeHyperStart", "FGCentralStorageContainer"})
RECIPE_FAMILY: Final = "FGRecipe"
SCHEMATIC_FAMILY: Final = "FGSchematic"
IGNORED_FAMILIES: Final = frozenset(
    {
        # Desc_ twins of buildings and vehicles: the Build_ class and the recipe say more
        "FGBuildingDescriptor",
        "FGVehicleDescriptor",
        # cosmetics: paint, patterns, materials
        "FGCustomizationRecipe",
        # the paths recorded for automated vehicles
        "FGVehiclePathSegment",
        # the in-hand actors of equipment; the equipment itself is an item
        "FGChainsaw",
        "FGChargedWeapon",
        "FGConsumableEquipment",
        "FGEquipmentStunSpear",
        "FGEquipmentZipline",
        "FGGasMask",
        "FGGolfCartDispenser",
        "FGHoverPack",
        "FGJetPack",
        "FGJumpingStilts",
        "FGObjectScanner",
        "FGParachute",
        "FGPortableMinerDispenser",
        "FGSuitBase",
        "FGWeapon",
    }
)

# What mProducedIn may contain besides production buildings
_BUILD_GUN: Final = frozenset({"BP_BuildGun_C", "FGBuildGun"})
_MANUAL: Final = frozenset(
    {
        "BP_WorkBenchComponent_C",  # Craft Bench
        "FGBuildableAutomatedWorkBench",  # Craft Bench
        "Build_AutomatedWorkBench_C",  # Craft Bench, an old name with no class of its own
        "BP_WorkshopComponent_C",  # Equipment Workshop
    }
)

_SCHEMATIC_DEPENDENCY: Final = "BP_SchematicPurchasedDependency_C"
_GAME_PHASE_DEPENDENCY: Final = "BP_GamePhaseReachedDependency_C"  # only after the game's end

KNOWN_ANOMALIES: Final[Mapping[tuple[str, str], str]] = {
    ("Schematic_Goat_C", "mCost"): (
        "one item without Amount. Unreal's export leaves out values equal to their default and "
        "always writes Amount=1, so the default, and this amount, is most likely 0: no cost"
    ),
}
"""Values that break their field's format, checked and accepted one by one."""


class _Fields:
    """The fields of one raw class in one language. Every error names the class and field."""

    def __init__(self, raw: RawClass, class_name: str, language: str) -> None:
        self.raw = raw
        self.class_name = class_name
        self.language = language

    def error(self, key: str, message: str) -> DocsJsonError:
        return DocsJsonError(f"{self.class_name}.{key} ({self.language}): {message}")

    def value(self, key: str) -> object:
        try:
            return self.raw[key]
        except KeyError:
            raise self.error(key, "missing") from None

    def text(self, key: str) -> str:
        value = self.value(key)
        if not isinstance(value, str):
            raise self.error(key, f"expected a string, got {type(value).__name__}")
        return value

    def parse[T](self, key: str, parser: Callable[[str], T]) -> T:
        try:
            return parser(self.text(key))
        except DocsJsonError:
            raise
        except ValidationError as error:
            raise self.error(key, _describe(error)) from None
        except ValueError as error:  # UnrealFormatError or a value outside an enum
            raise self.error(key, str(error)) from None

    def optional[T](self, key: str, parser: Callable[[str], T]) -> T | None:
        return self.parse(key, parser) if key in self.raw else None

    def records(self, key: str) -> list[Self]:
        """A list of nested objects, such as mUnlocks."""
        value = self.value(key)
        if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
            raise self.error(key, "expected a list of objects")
        return [
            type(self)(record, f"{self.class_name}.{key}[{index}]", self.language)
            for index, record in enumerate(value)
        ]


@dataclass(frozen=True)
class _Common:
    """What every kind of class has, and its texts in both languages."""

    class_name: str
    native_class: str
    en: _Fields
    es: _Fields

    def name(self) -> Name:
        for fields in (self.en, self.es):
            if fields.text("mDisplayName") == "":
                raise fields.error("mDisplayName", "empty")
        return Name(en=self.en.text("mDisplayName"), es=self.es.text("mDisplayName"))

    def unnamed(self) -> bool:
        return self.en.text("mDisplayName") == self.es.text("mDisplayName") == ""

    def description(self) -> Text:
        return Text(en=self.en.text("mDescription"), es=self.es.text("mDescription"))


def load_game_data(en_path: Path, es_path: Path) -> GameData:
    """Read and parse the English and Spanish Docs.json of the same game version."""
    return parse_game_data(read_docs(en_path), read_docs(es_path))


def parse_game_data(en: Sequence[Block], es: Sequence[Block]) -> GameData:
    es_index = _index(es)
    en_index = _index(en)
    _check_same_classes(en_index, es_index)

    items: dict[str, Item] = {}
    recipes: dict[str, Recipe] = {}
    buildings: dict[str, Building] = {}
    schematics: dict[str, Schematic] = {}
    unknown: list[str] = []
    for block in en:
        family = block.native_class
        for raw in block.classes:
            name = str(raw["ClassName"])
            pair = (raw, es_index[name][1])
            if family in ITEM_FAMILIES:
                items[name] = _parse_class(pair, family, _item)
            elif family == RECIPE_FAMILY:
                recipes[name] = _parse_class(pair, family, _recipe)
            elif family.startswith(BUILDING_FAMILY_PREFIX) or family in EXTRA_BUILDING_FAMILIES:
                buildings[name] = _parse_class(pair, family, _building)
            elif family == SCHEMATIC_FAMILY:
                schematics[name] = _parse_class(pair, family, _schematic)
            elif family not in IGNORED_FAMILIES:
                unknown.append(family)
                break
    if unknown:
        raise DocsJsonError(
            f"unknown NativeClass families: {', '.join(sorted(unknown))}; "
            "add each one to a parsed family or to IGNORED_FAMILIES"
        )
    _check_machines(recipes, buildings)
    return GameData(items=items, recipes=recipes, buildings=buildings, schematics=schematics)


def _index(blocks: Iterable[Block]) -> dict[str, tuple[str, RawClass]]:
    return {str(raw["ClassName"]): (b.native_class, raw) for b in blocks for raw in b.classes}


def _check_same_classes(
    en: Mapping[str, tuple[str, RawClass]], es: Mapping[str, tuple[str, RawClass]]
) -> None:
    problems = [f"{name} only in en-US" for name in en.keys() - es.keys()]
    problems += [f"{name} only in es-ES" for name in es.keys() - en.keys()]
    problems += [
        f"{name} is {family} in en-US and {es[name][0]} in es-ES"
        for name, (family, _) in en.items()
        if name in es and es[name][0] != family
    ]
    if problems:
        shown = sorted(problems)[:10]
        more = f" (and {len(problems) - len(shown)} more)" if len(problems) > len(shown) else ""
        raise DocsJsonError(f"en-US and es-ES describe different classes: {shown}{more}")


def _parse_class[M: BaseModel](
    pair: tuple[RawClass, RawClass], family: str, build: Callable[[_Fields, _Common], M]
) -> M:
    raw_en, raw_es = pair
    class_name = str(raw_en["ClassName"])
    en = _Fields(raw_en, class_name, "en-US")
    es = _Fields(raw_es, class_name, "es-ES")
    common = _Common(class_name, family, en, es)
    try:
        from_en, from_es = build(en, common), build(es, common)
    except ValidationError as error:
        raise DocsJsonError(f"{class_name}: {_describe(error)}") from None
    if from_en != from_es:
        fields = [key for key, value in from_en if getattr(from_es, key) != value]
        raise DocsJsonError(f"{class_name}: en-US and es-ES differ in {', '.join(fields)}")
    return from_en


def _describe(error: ValidationError) -> str:
    """'products: List should have at least 1 item...', without Pydantic's links."""
    return "; ".join(
        ".".join(str(part) for part in detail["loc"]) + ": " + detail["msg"]
        for detail in error.errors()
    )


def _amounts(value: str) -> tuple[ItemAmount, ...]:
    return tuple(
        ItemAmount(item=item, amount=amount) for item, amount in unreal.item_amounts(value)
    )


def _item(fields: _Fields, common: _Common) -> Item:
    return Item(
        class_name=common.class_name,
        native_class=common.native_class,
        name=common.name(),
        description=common.description(),
        form=fields.parse("mForm", Form),
    )


def _building(fields: _Fields, common: _Common) -> Building:
    return Building(
        class_name=common.class_name,
        native_class=common.native_class,
        name=common.name(),
        description=common.description(),
        power_consumption=fields.optional("mPowerConsumption", unreal.decimal),
        power_production=fields.optional("mPowerProduction", unreal.decimal),
    )


@dataclass(frozen=True)
class _Producers:
    machines: tuple[str, ...]
    handcraftable: bool
    build_gun: bool


def _producers(value: str) -> _Producers:
    machines: list[str] = []
    handcraftable = build_gun = False
    for producer in unreal.class_paths(value):
        if producer in _MANUAL:
            handcraftable = True
        elif producer in _BUILD_GUN:
            build_gun = True
        elif producer.startswith("Build_"):
            machines.append(producer)
        else:
            raise unreal.UnrealFormatError(f"unknown producer {producer}")
    return _Producers(tuple(machines), handcraftable, build_gun)


def _recipe(fields: _Fields, common: _Common) -> Recipe:
    producers = fields.parse("mProducedIn", _producers)
    return Recipe(
        class_name=common.class_name,
        native_class=common.native_class,
        name=common.name(),
        ingredients=fields.parse("mIngredients", _amounts),
        products=fields.parse("mProduct", _amounts),
        duration=fields.parse("mManufactoringDuration", unreal.decimal),  # sic: game's typo
        machines=producers.machines,
        handcraftable=producers.handcraftable,
        build_gun=producers.build_gun,
    )


def _schematic(fields: _Fields, common: _Common) -> Schematic:
    return Schematic(
        class_name=common.class_name,
        native_class=common.native_class,
        name=None if common.unnamed() else common.name(),
        description=common.description(),
        type=fields.parse("mType", SchematicType),
        tier=fields.parse("mTechTier", unreal.integer),
        cost=_cost(fields),
        unlocks_recipes=tuple(
            recipe
            for unlock in fields.records("mUnlocks")
            if "mRecipes" in unlock.raw
            for recipe in unlock.parse("mRecipes", unreal.class_paths)
        ),
        depends_on=tuple(
            dependency
            for record in fields.records("mSchematicDependencies")
            if (dependency := _dependency(record)) is not None
        ),
    )


def _cost(fields: _Fields) -> tuple[ItemAmount, ...]:
    try:
        return fields.parse("mCost", _amounts)
    except DocsJsonError:
        if (fields.class_name, "mCost") in KNOWN_ANOMALIES:
            return ()
        raise


def _dependency(record: _Fields) -> SchematicDependency | None:
    kind = record.text("Class")
    if kind == _GAME_PHASE_DEPENDENCY:
        return None
    if kind != _SCHEMATIC_DEPENDENCY:
        raise record.error("Class", f"unknown dependency {kind}")
    return SchematicDependency(
        schematics=record.parse("mSchematics", unreal.class_paths),
        require_all=record.parse("mRequireAllSchematicsToBePurchased", unreal.boolean),
    )


def _check_machines(recipes: Mapping[str, Recipe], buildings: Mapping[str, Building]) -> None:
    missing = sorted(
        f"{recipe.class_name} -> {machine}"
        for recipe in recipes.values()
        for machine in recipe.machines
        if machine not in buildings
    )
    if missing:
        raise DocsJsonError(f"recipes made in buildings that do not exist: {missing}")
