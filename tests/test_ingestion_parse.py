"""Parsing tests on tests/fixtures/docs: a few real classes of game version 1.2.

The fixture keeps the real IDs, names and numbers, and only the fields the parser reads. The
descriptions are our own text. Schematic_2-1_C keeps two of its five unlocked recipes.
"""

import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from satisrag.ingestion.models import (
    Form,
    GameData,
    ItemAmount,
    Name,
    SchematicDependency,
    SchematicType,
    Text,
)
from satisrag.ingestion.parse import load_game_data, parse_game_data
from satisrag.ingestion.reader import DocsJsonError, parse_blocks

FIXTURES = Path(__file__).parent / "fixtures" / "docs"
NATIVE = "/Script/CoreUObject.Class'/Script/FactoryGame.{}'"
SCHEMATIC_1_1 = (
    "/Script/Engine.BlueprintGeneratedClass'"
    "/Game/FactoryGame/Schematics/Progression/Schematic_1-1.Schematic_1-1_C'"
)
COUPON = (
    "/Script/Engine.BlueprintGeneratedClass'"
    "/Game/FactoryGame/Resource/Parts/ResourceSinkCoupon/Desc_ResourceSinkCoupon.Desc_ResourceSinkCoupon_C'"
)

Raw = list[dict[str, Any]]


def load(language: str) -> Raw:
    data: Raw = json.loads((FIXTURES / f"{language}.json").read_text(encoding="utf-8"))
    return data


@pytest.fixture
def en() -> Raw:
    return load("en-US")


@pytest.fixture
def es() -> Raw:
    return load("es-ES")


def find(data: Raw, class_name: str) -> dict[str, Any]:
    return next(c for block in data for c in block["Classes"] if c["ClassName"] == class_name)


def parse(en: Raw, es: Raw) -> GameData:
    return parse_game_data(parse_blocks(en), parse_blocks(es))


def change(en: Raw, es: Raw, class_name: str, edit: Callable[[dict[str, Any]], object]) -> None:
    """Apply the same edit in both languages."""
    edit(find(en, class_name))
    edit(find(es, class_name))


@pytest.fixture(scope="module")
def game() -> GameData:
    return load_game_data(FIXTURES / "en-US.json", FIXTURES / "es-ES.json")


# --- Acceptance criterion 1: typed entities with both names ---------------------------------


def test_every_parsed_family_is_present(game: GameData) -> None:
    assert set(game.items) == {"Desc_Water_C", "Desc_IronRod_C", "Desc_IronScrew_C", "Desc_Rotor_C"}
    assert set(game.recipes) == {"Recipe_Rotor_C", "Recipe_AssemblerMk1_C"}
    assert set(game.buildings) == {"Build_AssemblerMk1_C"}
    assert set(game.schematics) == {"Schematic_2-1_C"}


def test_ignored_families_are_left_out(game: GameData) -> None:
    parsed = {*game.items, *game.recipes, *game.buildings, *game.schematics}
    assert "Desc_AssemblerMk1_C" not in parsed  # FGBuildingDescriptor


def test_names_come_in_both_languages(game: GameData) -> None:
    assert game.items["Desc_IronRod_C"].name == Name(en="Iron Rod", es="Barra de hierro")
    assert game.buildings["Build_AssemblerMk1_C"].name == Name(en="Assembler", es="Ensambladora")
    assert game.recipes["Recipe_AssemblerMk1_C"].name == Name(en="Assembler", es="Ensambladora")
    assert game.schematics["Schematic_2-1_C"].name == Name(
        en="Part Assembly", es="Montaje de piezas"
    )


def test_descriptions_come_in_both_languages(game: GameData) -> None:
    assert game.items["Desc_Rotor_C"].description == Text(
        en="Test text for Desc_Rotor_C.", es="Texto de prueba para Desc_Rotor_C."
    )


def test_items(game: GameData) -> None:
    assert game.items["Desc_IronRod_C"].form is Form.SOLID
    assert game.items["Desc_Water_C"].form is Form.LIQUID
    assert game.items["Desc_Water_C"].native_class == "FGResourceDescriptor"


def test_buildings(game: GameData) -> None:
    assembler = game.buildings["Build_AssemblerMk1_C"]
    assert assembler.native_class == "FGBuildableManufacturer"
    assert assembler.power_consumption == Decimal(15)
    assert assembler.power_production is None


def test_schematics(game: GameData) -> None:
    schematic = game.schematics["Schematic_2-1_C"]
    assert schematic.type is SchematicType.MILESTONE
    assert schematic.tier == 2
    assert schematic.cost == (
        ItemAmount(item="Desc_Cable_C", amount=200),
        ItemAmount(item="Desc_IronRod_C", amount=200),
        ItemAmount(item="Desc_IronScrew_C", amount=500),
        ItemAmount(item="Desc_IronPlate_C", amount=300),
    )
    assert schematic.unlocks_recipes == ("Recipe_AssemblerMk1_C", "Recipe_Rotor_C")
    assert schematic.depends_on == ()


# --- Acceptance criterion 2: the Rotor recipe -------------------------------------------------


def test_rotor_recipe(game: GameData) -> None:
    rotor = game.recipes["Recipe_Rotor_C"]
    assert rotor.ingredients == (
        ItemAmount(item="Desc_IronRod_C", amount=5),
        ItemAmount(item="Desc_IronScrew_C", amount=25),
    )
    assert rotor.products == (ItemAmount(item="Desc_Rotor_C", amount=1),)
    assert rotor.duration == Decimal(15)
    assert rotor.machines == ("Build_AssemblerMk1_C",)
    assert rotor.handcraftable is True
    assert rotor.build_gun is False


def test_build_gun_recipe(game: GameData) -> None:
    recipe = game.recipes["Recipe_AssemblerMk1_C"]
    assert recipe.build_gun is True
    assert recipe.machines == ()
    assert recipe.handcraftable is False
    assert recipe.products == (ItemAmount(item="Desc_AssemblerMk1_C", amount=1),)


@pytest.mark.parametrize(
    ("produced_in", "handcraftable", "build_gun"),
    [
        ('("/Script/FactoryGame.FGBuildableAutomatedWorkBench")', True, False),
        ('("/Game/A/BP_WorkshopComponent.BP_WorkshopComponent_C")', True, False),
        ('("/Game/A/Build_AutomatedWorkBench.Build_AutomatedWorkBench_C")', True, False),
        ('("/Script/FactoryGame.FGBuildGun")', False, True),
        ("", False, False),
    ],
)
def test_recipe_sources(
    en: Raw, es: Raw, produced_in: str, handcraftable: bool, build_gun: bool
) -> None:
    change(en, es, "Recipe_Rotor_C", lambda c: c.update(mProducedIn=produced_in))
    rotor = parse(en, es).recipes["Recipe_Rotor_C"]
    assert (rotor.machines, rotor.handcraftable, rotor.build_gun) == ((), handcraftable, build_gun)


# --- Acceptance criterion 3: errors name the class and the field ------------------------------


ROD = (
    "/Script/Engine.BlueprintGeneratedClass'"
    "/Game/FactoryGame/Resource/Parts/IronRod/Desc_IronRod.Desc_IronRod_C'"
)


@pytest.mark.parametrize(
    ("class_name", "key", "value", "message"),
    [
        ("Recipe_Rotor_C", "mIngredients", f'((ItemClass="{ROD}"))', "not a list of item amounts"),
        ("Recipe_Rotor_C", "mIngredients", "Iron Rod x5", "not a list of item amounts"),
        ("Recipe_Rotor_C", "mProduct", "Rotor", "not a list of item amounts"),
        ("Recipe_Rotor_C", "mManufactoringDuration", "15,0", "not a non-negative decimal"),
        ("Recipe_Rotor_C", "mProducedIn", '("/Script/FactoryGame.FGX")', "unknown producer FGX"),
        ("Recipe_Rotor_C", "mProducedIn", "Assembler", "not a list of asset paths"),
        ("Desc_IronRod_C", "mForm", "RF_PLASMA", "RF_PLASMA"),
        ("Build_AssemblerMk1_C", "mPowerConsumption", "-15.000000", "non-negative decimal"),
        ("Schematic_2-1_C", "mType", "EST_Unknown", "EST_Unknown"),
        ("Schematic_2-1_C", "mTechTier", "two", "not a non-negative integer"),
        ("Schematic_2-1_C", "mTechTier", 2, "expected a string, got int"),
        ("Schematic_2-1_C", "mCost", f'((ItemClass="{ROD}"))', "not a list of item amounts"),
        ("Schematic_2-1_C", "mUnlocks", "", "expected a list of objects"),
        ("Schematic_2-1_C", "mUnlocks", ["x"], "expected a list of objects"),
    ],
)
def test_a_value_with_another_format_names_class_and_field(
    en: Raw, es: Raw, class_name: str, key: str, value: object, message: str
) -> None:
    change(en, es, class_name, lambda c: c.update({key: value}))
    with pytest.raises(DocsJsonError, match=rf"^{class_name}\.{key} \(en-US\): .*{message}"):
        parse(en, es)


@pytest.mark.parametrize(
    ("class_name", "key"),
    [
        ("Desc_IronRod_C", "mForm"),
        ("Desc_IronRod_C", "mDisplayName"),
        ("Desc_IronRod_C", "mDescription"),
        ("Recipe_Rotor_C", "mIngredients"),
        ("Schematic_2-1_C", "mSchematicDependencies"),
    ],
)
def test_a_missing_field_names_class_and_field(en: Raw, es: Raw, class_name: str, key: str) -> None:
    change(en, es, class_name, lambda c: c.pop(key))
    with pytest.raises(DocsJsonError, match=rf"^{class_name}\.{key} \(en-US\): missing"):
        parse(en, es)


def test_a_missing_optional_field_is_none(en: Raw, es: Raw) -> None:
    change(en, es, "Build_AssemblerMk1_C", lambda c: c.pop("mPowerConsumption"))
    assert parse(en, es).buildings["Build_AssemblerMk1_C"].power_consumption is None


def test_errors_in_nested_records_give_their_position(en: Raw, es: Raw) -> None:
    unlocks = [{"Class": "BP_UnlockInfoOnly_C"}, {"Class": "BP_UnlockRecipe_C", "mRecipes": "x"}]
    change(en, es, "Schematic_2-1_C", lambda c: c.update(mUnlocks=unlocks))
    with pytest.raises(DocsJsonError, match=r"^Schematic_2-1_C\.mUnlocks\[1\]\.mRecipes \(en-US\)"):
        parse(en, es)


def test_an_error_in_the_spanish_file_says_so(en: Raw, es: Raw) -> None:
    find(es, "Recipe_Rotor_C")["mIngredients"] = "garbage"
    with pytest.raises(DocsJsonError, match=r"^Recipe_Rotor_C\.mIngredients \(es-ES\)"):
        parse(en, es)


@pytest.mark.parametrize(
    ("class_name", "key", "value", "message"),
    [
        ("Recipe_Rotor_C", "mProduct", "", r"Recipe_Rotor_C: products: Tuple should have at least"),
        (
            "Recipe_Rotor_C",
            "mManufactoringDuration",
            "0.000000",
            r"Recipe_Rotor_C: duration: Input should be greater than 0",
        ),
        (
            "Recipe_Rotor_C",
            "mIngredients",
            f'((ItemClass="{ROD}",Amount=0))',
            r"Recipe_Rotor_C\.mIngredients \(en-US\): amount: Input should be greater than or",
        ),
        ("Desc_IronRod_C", "mDisplayName", "", r"Desc_IronRod_C\.mDisplayName \(en-US\): empty$"),
    ],
)
def test_a_value_outside_its_range_names_class_and_field(
    en: Raw, es: Raw, class_name: str, key: str, value: str, message: str
) -> None:
    change(en, es, class_name, lambda c: c.update({key: value}))
    with pytest.raises(DocsJsonError, match=f"^{message}"):
        parse(en, es)


# --- English and Spanish must describe the same game ------------------------------------------


def test_different_numbers_in_each_language_fail(en: Raw, es: Raw) -> None:
    ingredients = find(es, "Recipe_Rotor_C")["mIngredients"]
    find(es, "Recipe_Rotor_C")["mIngredients"] = ingredients.replace("Amount=25", "Amount=24")
    with pytest.raises(
        DocsJsonError, match=r"^Recipe_Rotor_C: en-US and es-ES differ in ingredients$"
    ):
        parse(en, es)


def test_every_differing_field_is_named(en: Raw, es: Raw) -> None:
    find(es, "Schematic_2-1_C").update(mTechTier="3", mType="EST_MAM")
    with pytest.raises(DocsJsonError, match=r"differ in type, tier$"):
        parse(en, es)


def test_a_class_in_only_one_language_fails(en: Raw, es: Raw) -> None:
    en[0]["Classes"].append({"ClassName": "Desc_NewThing_C"})
    with pytest.raises(DocsJsonError, match=r"Desc_NewThing_C only in en-US"):
        parse(en, es)
    with pytest.raises(DocsJsonError, match=r"Desc_NewThing_C only in es-ES"):
        parse(es, en)


def test_a_class_of_another_family_in_each_language_fails(en: Raw, es: Raw) -> None:
    assert es[0]["Classes"][0]["ClassName"] == "Desc_Water_C"
    es[0]["NativeClass"] = NATIVE.format("FGItemDescriptor")
    with pytest.raises(
        DocsJsonError, match="Desc_Water_C is FGResourceDescriptor in en-US and FGItemDescriptor"
    ):
        parse(en, es)


# --- Strictness beyond single fields -----------------------------------------------------------


def test_an_unknown_family_fails(en: Raw, es: Raw) -> None:
    for data in (en, es):
        data.append({"NativeClass": NATIVE.format("FGNewThing"), "Classes": [{"ClassName": "X_C"}]})
    with pytest.raises(DocsJsonError, match="unknown NativeClass families: FGNewThing; add"):
        parse(en, es)


def test_an_empty_unknown_family_is_harmless(en: Raw, es: Raw) -> None:
    for data in (en, es):
        data.append({"NativeClass": NATIVE.format("FGNewThing"), "Classes": []})
    assert parse(en, es) == parse(load("en-US"), load("es-ES"))


def test_a_machine_must_be_a_parsed_building(en: Raw, es: Raw) -> None:
    constructor = '("/Game/A/Build_ConstructorMk1.Build_ConstructorMk1_C")'
    change(en, es, "Recipe_Rotor_C", lambda c: c.update(mProducedIn=constructor))
    with pytest.raises(DocsJsonError, match="Recipe_Rotor_C -> Build_ConstructorMk1_C"):
        parse(en, es)


def test_a_schematic_without_name_in_both_languages_has_none(en: Raw, es: Raw) -> None:
    change(en, es, "Schematic_2-1_C", lambda c: c.update(mDisplayName=""))
    assert parse(en, es).schematics["Schematic_2-1_C"].name is None


def test_a_schematic_without_name_in_one_language_fails(en: Raw, es: Raw) -> None:
    find(es, "Schematic_2-1_C")["mDisplayName"] = ""
    with pytest.raises(DocsJsonError, match=r"^Schematic_2-1_C\.mDisplayName \(es-ES\): empty$"):
        parse(en, es)


def test_schematic_dependencies(en: Raw, es: Raw) -> None:
    dependencies = [
        {
            "Class": "BP_SchematicPurchasedDependency_C",
            "mSchematics": f'("{SCHEMATIC_1_1}")',
            "mRequireAllSchematicsToBePurchased": "False",
        },
        {
            "Class": "BP_GamePhaseReachedDependency_C",
            "mGamePhase": "EGP_Victory",
            "mOnlyAllowInSelectedPhase": "False",
        },
    ]
    change(en, es, "Schematic_2-1_C", lambda c: c.update(mSchematicDependencies=dependencies))
    assert parse(en, es).schematics["Schematic_2-1_C"].depends_on == (
        SchematicDependency(schematics=("Schematic_1-1_C",), require_all=False),
    )


def test_an_unknown_dependency_fails(en: Raw, es: Raw) -> None:
    dependencies = [{"Class": "BP_NewDependency_C"}]
    change(en, es, "Schematic_2-1_C", lambda c: c.update(mSchematicDependencies=dependencies))
    with pytest.raises(
        DocsJsonError,
        match=r"^Schematic_2-1_C\.mSchematicDependencies\[0\]\.Class \(en-US\): unknown",
    ):
        parse(en, es)


def test_unlocks_without_recipes_are_skipped(en: Raw, es: Raw) -> None:
    def add_unlock(raw: dict[str, Any]) -> None:
        raw["mUnlocks"] = [{"Class": "BP_UnlockInfoOnly_C"}, *raw["mUnlocks"]]

    change(en, es, "Schematic_2-1_C", add_unlock)
    unlocked = parse(en, es).schematics["Schematic_2-1_C"].unlocks_recipes
    assert unlocked == ("Recipe_AssemblerMk1_C", "Recipe_Rotor_C")


def test_a_known_anomaly_is_accepted_only_where_it_is_known(en: Raw, es: Raw) -> None:
    cost_without_amount = f'((ItemClass="{COUPON}"))'
    change(en, es, "Schematic_2-1_C", lambda c: c.update(mCost=cost_without_amount))
    with pytest.raises(DocsJsonError, match=r"^Schematic_2-1_C\.mCost"):
        parse(en, es)
    change(en, es, "Schematic_2-1_C", lambda c: c.update(ClassName="Schematic_Goat_C"))
    assert parse(en, es).schematics["Schematic_Goat_C"].cost == ()
