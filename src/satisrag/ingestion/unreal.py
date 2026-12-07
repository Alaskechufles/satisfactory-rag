"""Parsers for the Unreal Engine text formats found inside Docs.json values.

Every parser matches the whole value or raises UnrealFormatError. A lenient search would turn
an unknown format into an empty list: a recipe without ingredients, and later a calculator
that answers "0 machines" without any warning.
"""

import re
from decimal import Decimal

# One asset reference. The three shapes seen in Docs.json:
#   /Script/Engine.BlueprintGeneratedClass'/Game/.../Desc_IronRod.Desc_IronRod_C'
#   /Game/FactoryGame/Buildable/Factory/AssemblerMk1/Build_AssemblerMk1.Build_AssemblerMk1_C
#   /Script/FactoryGame.FGBuildableAutomatedWorkBench
_ASSET_PATH = re.compile(
    r"/Script/Engine\.BlueprintGeneratedClass'/Game/[\w/-]+\.(?P<quoted>[\w-]+)'"
    r"|/Game/[\w/-]+\.(?P<plain>[\w-]+)"
    r"|/Script/FactoryGame\.(?P<native>\w+)"
)
_AMOUNT = r'\(ItemClass="([^"]+)",Amount=(\d+)\)'
_AMOUNT_LIST = re.compile(rf"\({_AMOUNT}(?:,{_AMOUNT})*\)")
_AMOUNT_ITEM = re.compile(_AMOUNT)
_PATH_LIST = re.compile(r'\("[^"]+"(?:,"[^"]+")*\)')
_PATH_ITEM = re.compile(r'"([^"]+)"')
_DECIMAL = re.compile(r"\d+(?:\.\d+)?")
_INTEGER = re.compile(r"\d+")
_BOOLEANS = {"True": True, "False": False}


class UnrealFormatError(ValueError):
    """A value does not have the shape its field is known to have."""


def class_name(path: str) -> str:
    """The class at the end of an asset path: '/Game/.../Build_X.Build_X_C' -> 'Build_X_C'."""
    match = _ASSET_PATH.fullmatch(path)
    if match is None:
        raise UnrealFormatError(f"not an asset path: {_shorten(path)}")
    return match["quoted"] or match["plain"] or match["native"]


def item_amounts(value: str) -> tuple[tuple[str, int], ...]:
    """'((ItemClass="...Desc_IronRod_C'",Amount=5),...)' -> (('Desc_IronRod_C', 5), ...).

    An empty string is an empty list.
    """
    if value == "":
        return ()
    if _AMOUNT_LIST.fullmatch(value) is None:
        raise UnrealFormatError(f"not a list of item amounts: {_shorten(value)}")
    return tuple((class_name(path), int(amount)) for path, amount in _AMOUNT_ITEM.findall(value))


def class_paths(value: str) -> tuple[str, ...]:
    """'("/Game/.../Build_X.Build_X_C","/Script/FactoryGame.FGY")' -> ('Build_X_C', 'FGY').

    An empty string is an empty list.
    """
    if value == "":
        return ()
    if _PATH_LIST.fullmatch(value) is None:
        raise UnrealFormatError(f"not a list of asset paths: {_shorten(value)}")
    return tuple(class_name(path) for path in _PATH_ITEM.findall(value))


def decimal(value: str) -> Decimal:
    """'15.000000' -> Decimal('15.000000'): exact, unlike float."""
    if _DECIMAL.fullmatch(value) is None:
        raise UnrealFormatError(f"not a non-negative decimal: {_shorten(value)}")
    return Decimal(value)


def integer(value: str) -> int:
    """'3' -> 3."""
    if _INTEGER.fullmatch(value) is None:
        raise UnrealFormatError(f"not a non-negative integer: {_shorten(value)}")
    return int(value)


def boolean(value: str) -> bool:
    """'True' -> True, 'False' -> False."""
    try:
        return _BOOLEANS[value]
    except KeyError:
        raise UnrealFormatError(f"not True or False: {_shorten(value)}") from None


def _shorten(value: str) -> str:
    return repr(value if len(value) <= 80 else value[:77] + "...")
