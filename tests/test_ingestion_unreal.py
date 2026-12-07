from decimal import Decimal

import pytest

from satisrag.ingestion import unreal
from satisrag.ingestion.unreal import UnrealFormatError

BLUEPRINT = "/Script/Engine.BlueprintGeneratedClass"
ROD = f"{BLUEPRINT}'/Game/FactoryGame/Resource/Parts/IronRod/Desc_IronRod.Desc_IronRod_C'"
SCREW = f"{BLUEPRINT}'/Game/FactoryGame/Resource/Parts/IronScrew/Desc_IronScrew.Desc_IronScrew_C'"
ASSEMBLER = (
    "/Game/FactoryGame/Buildable/Factory/AssemblerMk1/Build_AssemblerMk1.Build_AssemblerMk1_C"
)
WORKBENCH = (
    "/Game/FactoryGame/Buildable/-Shared/WorkBench/BP_WorkBenchComponent.BP_WorkBenchComponent_C"
)
NATIVE = "/Script/FactoryGame.FGBuildableAutomatedWorkBench"
ROTOR_INGREDIENTS = f'((ItemClass="{ROD}",Amount=5),(ItemClass="{SCREW}",Amount=25))'


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (ROD, "Desc_IronRod_C"),
        (ASSEMBLER, "Build_AssemblerMk1_C"),
        (WORKBENCH, "BP_WorkBenchComponent_C"),
        (NATIVE, "FGBuildableAutomatedWorkBench"),
        (
            "/Game/FactoryGame/Schematics/Progression/Schematic_2-1.Schematic_2-1_C",
            "Schematic_2-1_C",
        ),
    ],
)
def test_class_name_reads_every_path_shape(path: str, expected: str) -> None:
    assert unreal.class_name(path) == expected


@pytest.mark.parametrize(
    "path",
    [
        "",
        "Desc_IronRod_C",
        "/Game/FactoryGame/Desc_IronRod",
        ROD[:-1],  # the closing quote is missing
        ROD.replace("BlueprintGeneratedClass", "Class"),
        "/Script/OtherGame.FGBuildGun",
        f" {ASSEMBLER}",
    ],
)
def test_class_name_rejects_unknown_shapes(path: str) -> None:
    with pytest.raises(UnrealFormatError, match="not an asset path"):
        unreal.class_name(path)


def test_item_amounts_reads_a_list() -> None:
    assert unreal.item_amounts(ROTOR_INGREDIENTS) == (
        ("Desc_IronRod_C", 5),
        ("Desc_IronScrew_C", 25),
    )


def test_item_amounts_reads_a_single_item() -> None:
    assert unreal.item_amounts(f'((ItemClass="{ROD}",Amount=1))') == (("Desc_IronRod_C", 1),)


def test_an_empty_string_is_an_empty_list() -> None:
    assert unreal.item_amounts("") == ()
    assert unreal.class_paths("") == ()


@pytest.mark.parametrize(
    "value",
    [
        "()",
        "garbage",
        f'((ItemClass="{ROD}"))',  # no Amount
        f'((ItemClass="{ROD}",Amount=5), (ItemClass="{SCREW}",Amount=25))',  # space
        f'((ItemClass="{ROD}",Amount=5),)',
        f'(ItemClass="{ROD}",Amount=5)',  # not inside a list
        f'((ItemClass="{ROD}",Amount=-5))',
        f'((ItemClass="{ROD}",Amount=1.5))',
        f'((Amount=5,ItemClass="{ROD}"))',
        f"{ROTOR_INGREDIENTS} ",
    ],
)
def test_item_amounts_rejects_other_shapes(value: str) -> None:
    with pytest.raises(UnrealFormatError, match="not a list of item amounts"):
        unreal.item_amounts(value)


def test_item_amounts_rejects_a_bad_path_inside_a_good_list() -> None:
    with pytest.raises(UnrealFormatError, match="not an asset path"):
        unreal.item_amounts('((ItemClass="Desc_IronRod_C",Amount=5))')


def test_class_paths_reads_a_list() -> None:
    value = f'("{ASSEMBLER}","{WORKBENCH}","{NATIVE}")'
    assert unreal.class_paths(value) == (
        "Build_AssemblerMk1_C",
        "BP_WorkBenchComponent_C",
        "FGBuildableAutomatedWorkBench",
    )


@pytest.mark.parametrize(
    "value",
    [
        "()",
        f'"{ASSEMBLER}"',
        f"({ASSEMBLER})",
        f'("{ASSEMBLER}",)',
        f'("{ASSEMBLER}", "{NATIVE}")',
        f'(("{ASSEMBLER}"))',
        f'("{ASSEMBLER}") ',
    ],
)
def test_class_paths_rejects_other_shapes(value: str) -> None:
    with pytest.raises(UnrealFormatError, match="not a list of asset paths"):
        unreal.class_paths(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("15.000000", Decimal(15)), ("0.800000", Decimal("0.8")), ("2", Decimal(2))],
)
def test_decimal_is_exact(value: str, expected: Decimal) -> None:
    parsed = unreal.decimal(value)
    assert isinstance(parsed, Decimal)
    assert parsed == expected


@pytest.mark.parametrize("value", ["", "-1.000000", "1e3", ".5", "1.", "1,5", "NaN", "inf", " 1"])
def test_decimal_rejects_other_shapes(value: str) -> None:
    with pytest.raises(UnrealFormatError, match="not a non-negative decimal"):
        unreal.decimal(value)


def test_integer() -> None:
    assert unreal.integer("0") == 0
    assert unreal.integer("9") == 9


@pytest.mark.parametrize("value", ["", "-1", "1.0", "IX", " 2"])
def test_integer_rejects_other_shapes(value: str) -> None:
    with pytest.raises(UnrealFormatError, match="not a non-negative integer"):
        unreal.integer(value)


def test_boolean() -> None:
    assert unreal.boolean("True") is True
    assert unreal.boolean("False") is False


@pytest.mark.parametrize("value", ["", "true", "1", "Yes"])
def test_boolean_rejects_other_values(value: str) -> None:
    with pytest.raises(UnrealFormatError, match="not True or False"):
        unreal.boolean(value)


def test_long_values_are_shortened_in_errors() -> None:
    with pytest.raises(UnrealFormatError) as error:
        unreal.item_amounts("x" * 500)
    assert len(str(error.value)) < 150
    assert str(error.value).endswith("...'")
