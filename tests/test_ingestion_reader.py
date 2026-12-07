import codecs
import json
from pathlib import Path
from typing import Any

import pytest

from satisrag.ingestion.reader import DocsJsonError, decode, parse_blocks, read_docs

FIXTURE = Path(__file__).parent / "fixtures" / "docs" / "es-ES.json"
TEXT = "Ensambladora, barra de hierro: 15\u202fMW · ñ €"
NATIVE = "/Script/CoreUObject.Class'/Script/FactoryGame.{}'"


ENCODINGS = {
    "utf-8": lambda text: text.encode("utf-8"),
    "utf-8 with BOM": lambda text: codecs.BOM_UTF8 + text.encode("utf-8"),
    "utf-16 LE with BOM": lambda text: codecs.BOM_UTF16_LE + text.encode("utf-16-le"),
    "utf-16 BE with BOM": lambda text: codecs.BOM_UTF16_BE + text.encode("utf-16-be"),
}


@pytest.mark.parametrize("encoding", ENCODINGS)
def test_decode_gives_the_same_text_in_every_encoding(encoding: str) -> None:
    assert decode(ENCODINGS[encoding](TEXT)) == TEXT


@pytest.mark.parametrize("encoding", ENCODINGS)
def test_read_docs_gives_the_same_blocks_in_every_encoding(encoding: str, tmp_path: Path) -> None:
    path = tmp_path / "Docs.json"
    path.write_bytes(ENCODINGS[encoding](FIXTURE.read_text(encoding="utf-8")))
    assert read_docs(path) == read_docs(FIXTURE)


def test_decode_rejects_bytes_that_are_not_utf8() -> None:
    with pytest.raises(DocsJsonError, match="not UTF-8 or UTF-16"):
        decode("Montaje de piezas, ñ".encode("latin-1"))


def test_decode_rejects_a_broken_utf16_file() -> None:
    with pytest.raises(DocsJsonError, match="not UTF-8 or UTF-16"):
        decode(codecs.BOM_UTF16_LE + "[]".encode("utf-16-le")[:-1])


def test_read_docs_names_the_file_on_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "en-US.json"
    path.write_text('[{"NativeClass": ', encoding="utf-8")
    with pytest.raises(DocsJsonError, match=r"en-US\.json: not valid JSON"):
        read_docs(path)


def test_read_docs_names_the_file_on_bad_encoding(tmp_path: Path) -> None:
    path = tmp_path / "es-ES.json"
    path.write_bytes('["Montaje de piezas, ñ"]'.encode("latin-1"))
    with pytest.raises(DocsJsonError, match=r"es-ES\.json: not UTF-8 or UTF-16"):
        read_docs(path)


def test_utf16_without_bom_is_not_supported(tmp_path: Path) -> None:
    path = tmp_path / "es-ES.json"
    path.write_bytes("[]".encode("utf-16-le"))  # valid UTF-8 bytes, but "[\0]\0" is not JSON
    with pytest.raises(DocsJsonError, match=r"es-ES\.json: not valid JSON"):
        read_docs(path)


def test_read_docs_names_the_file_on_bad_structure(tmp_path: Path) -> None:
    path = tmp_path / "en-US.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(DocsJsonError, match=r"en-US\.json: the top level is not a list"):
        read_docs(path)


def block(family: str, *class_names: str) -> dict[str, Any]:
    return {
        "NativeClass": NATIVE.format(family),
        "Classes": [{"ClassName": n} for n in class_names],
    }


def test_parse_blocks_keeps_the_short_native_class() -> None:
    blocks = parse_blocks([block("FGRecipe", "Recipe_A_C", "Recipe_B_C"), block("FGSchematic")])
    assert [b.native_class for b in blocks] == ["FGRecipe", "FGSchematic"]
    assert [c["ClassName"] for c in blocks[0].classes] == ["Recipe_A_C", "Recipe_B_C"]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "the top level is not a list"),
        (["FGRecipe"], "block 0: expected exactly the keys"),
        ([{"NativeClass": NATIVE.format("FGRecipe")}], "block 0: expected exactly the keys"),
        ([{**block("FGRecipe"), "Extra": 1}], "block 0: expected exactly the keys"),
        ([{"NativeClass": "FGRecipe", "Classes": []}], "block 0: unexpected NativeClass"),
        ([{"NativeClass": 3, "Classes": []}], "block 0: unexpected NativeClass"),
        ([{"NativeClass": NATIVE.format("FGRecipe"), "Classes": {}}], "Classes is not a list"),
        ([{"NativeClass": NATIVE.format("FGRecipe"), "Classes": ["x"]}], "without ClassName"),
        ([{"NativeClass": NATIVE.format("FGRecipe"), "Classes": [{}]}], "without ClassName"),
        ([block("FGRecipe"), block("FGRecipe", "A_C", "A_C")], "block 1: duplicated class A_C"),
        ([block("FGRecipe", "A_C"), block("FGSchematic", "A_C")], "block 1: duplicated class A_C"),
    ],
)
def test_parse_blocks_rejects_other_structures(data: object, message: str) -> None:
    with pytest.raises(DocsJsonError, match=message):
        parse_blocks(json.loads(json.dumps(data)))
