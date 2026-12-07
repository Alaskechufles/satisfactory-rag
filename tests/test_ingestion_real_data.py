"""Checks on the real Docs.json of game version 1.2. Skipped when data/raw has no game files.

The CI has no game data (it is not ours to publish), so these run only on a developer machine.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from eval.dataset import load_dataset
from satisrag.ingestion import unreal
from satisrag.ingestion.models import GameData, ItemAmount, Name
from satisrag.ingestion.parse import KNOWN_ANOMALIES, load_game_data
from satisrag.ingestion.reader import read_docs

ROOT = Path(__file__).parent.parent
EN = ROOT / "data" / "raw" / "en-US.json"
ES = ROOT / "data" / "raw" / "es-ES.json"
DATASET = ROOT / "eval" / "dataset.jsonl"

pytestmark = pytest.mark.skipif(
    not (EN.exists() and ES.exists()), reason="game data not in data/raw"
)


@pytest.fixture(scope="module")
def game() -> GameData:
    return load_game_data(EN, ES)


def test_counts(game: GameData) -> None:
    assert len(game.items) == 195
    assert len(game.recipes) == 872
    assert len(game.buildings) == 541
    assert len(game.schematics) == 574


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


def test_names_in_both_languages(game: GameData) -> None:
    assert game.buildings["Build_AssemblerMk1_C"].name == Name(en="Assembler", es="Ensambladora")
    assert game.items["Desc_IronRod_C"].name == Name(en="Iron Rod", es="Barra de hierro")


def test_only_known_schematics_have_no_name(game: GameData) -> None:
    unnamed = {name for name, schematic in game.schematics.items() if schematic.name is None}
    assert unnamed == {
        "Schematic_XMassTree_C",
        "Schematic_XMassTree_T1_C",
        "Schematic_XMassTree_T2_C",
        "Schematic_XMassTree_T3_C",
        "Schematic_XMassTree_T4_C",
        "Research_Sulfur_3_2_C",
        "Schematic_Helmet_Mecha_C",
        "Schematic_Helmet_Doggo_C",
        "Schematic_Helmet_Coffee_C",
    }


def test_only_known_recipes_have_no_producer(game: GameData) -> None:
    """Recipes nobody can make; the domain model (F1.2) must leave them out."""
    orphans = {
        name
        for name, recipe in game.recipes.items()
        if not (recipe.machines or recipe.handcraftable or recipe.build_gun)
    }
    assert orphans == {
        "Recipe_SteelWall_8x4_C",
        "Recipe_Wall_Window_8x4_03_Steel_C",
        "Recipe_PillarTop_C",
        "Recipe_JumpPad_C",
        "Recipe_JumpPadTilted_C",
    }


def test_known_anomalies_are_still_anomalous() -> None:
    """When a game update fixes one, its entry in KNOWN_ANOMALIES must go."""
    classes = {c["ClassName"]: c for block in read_docs(EN) for c in block.classes}
    for class_name, field in KNOWN_ANOMALIES:
        value = classes[class_name][field]
        assert isinstance(value, str)
        with pytest.raises(unreal.UnrealFormatError):
            unreal.item_amounts(value)


def test_every_dataset_entity_is_parsed_in_its_kind(game: GameData) -> None:
    """ADR-003: Desc_ is an item, Recipe_ a recipe, Build_ a building, Schematic_ a schematic."""
    kinds = {
        "Desc": game.items,
        "Recipe": game.recipes,
        "Build": game.buildings,
        "Schematic": game.schematics,
    }
    missing = []
    for question in load_dataset(DATASET):
        entities = {*question.expected_entities, *(n.entity for n in question.expected_numbers)}
        missing += [
            f"{question.id}: {entity}"
            for entity in sorted(entities)
            if entity not in kinds[entity.split("_", 1)[0]]
        ]
    assert missing == []
