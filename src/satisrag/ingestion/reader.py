"""Reading a Docs.json file: bytes, text, JSON and finally the list of class blocks."""

import codecs
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_NATIVE_CLASS = re.compile(r"/Script/CoreUObject\.Class'/Script/FactoryGame\.(\w+)'")

RawClass = Mapping[str, object]


class DocsJsonError(ValueError):
    """Docs.json does not have the structure or the values this code knows how to read."""


@dataclass(frozen=True)
class Block:
    """The classes of one C++ family, such as every FGRecipe."""

    native_class: str
    """Short name: FGRecipe, not /Script/CoreUObject.Class'/Script/FactoryGame.FGRecipe'."""
    classes: tuple[RawClass, ...]


def decode(data: bytes) -> str:
    """Text of a Docs.json file in UTF-8, UTF-8 with BOM or UTF-16 with BOM.

    The game has shipped the file as UTF-16 in older versions and as UTF-8 in 1.x. The BOM, a
    marker at the start of the file, tells them apart; without one the text must be UTF-8.
    """
    try:
        if data.startswith(codecs.BOM_UTF8):
            return data[len(codecs.BOM_UTF8) :].decode("utf-8")
        if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return data.decode("utf-16")  # reads the byte order from the BOM and drops it
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DocsJsonError(f"not UTF-8 or UTF-16 text: {error}") from None


def parse_blocks(data: object) -> tuple[Block, ...]:
    """Check the outer structure of a decoded Docs.json and split it into blocks."""
    if not isinstance(data, list):
        raise DocsJsonError("the top level is not a list")
    blocks: list[Block] = []
    seen: set[str] = set()
    for position, block in enumerate(data):
        where = f"block {position}"
        if not isinstance(block, dict) or block.keys() != {"NativeClass", "Classes"}:
            raise DocsJsonError(f"{where}: expected exactly the keys NativeClass and Classes")
        native = block["NativeClass"]
        match = _NATIVE_CLASS.fullmatch(native) if isinstance(native, str) else None
        if match is None:
            raise DocsJsonError(f"{where}: unexpected NativeClass {native!r}")
        classes = block["Classes"]
        if not isinstance(classes, list):
            raise DocsJsonError(f"{where}: Classes is not a list")
        for raw in classes:
            name = raw.get("ClassName") if isinstance(raw, dict) else None
            if not isinstance(name, str):
                raise DocsJsonError(f"{where}: a class without ClassName")
            if name in seen:
                raise DocsJsonError(f"{where}: duplicated class {name}")
            seen.add(name)
        blocks.append(Block(native_class=match[1], classes=tuple(classes)))
    return tuple(blocks)


def read_docs(path: Path) -> tuple[Block, ...]:
    """Read and check the outer structure of one Docs.json file. Errors name the file."""
    try:
        text = decode(path.read_bytes())
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise DocsJsonError(f"not valid JSON: {error}") from None
        return parse_blocks(data)
    except DocsJsonError as error:
        raise DocsJsonError(f"{path.name}: {error}") from None
