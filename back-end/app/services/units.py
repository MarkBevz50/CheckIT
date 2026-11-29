"""Units of measure for comparability checks (E1.16): no LLM, only what the tender unit and the store title say.

This is NOT the unit normalization of E2.5 (it does not convert prices). It only detects an EXPLICIT mismatch between
the unit a tender item is priced in and the package a store offer is priced for, so that an incomparable pair does not
reach the risk score: a tender price per square metre against a roll of 20 square metres, a price per kilogram against a
350 g pack.
"""

import re
from typing import List, Optional, Tuple

_NUMBER = r"(\d+(?:[.,]\d+)?)"

# (dimension, pattern, amount of the base unit in one matched unit); base units: m2, m, g, ml, piece
_PACK_PATTERNS = [
    ("area", re.compile(_NUMBER + r"\s*(?:кв\.?\s?м|м\s?2|м²|м\^2)", re.I), 1.0),
    ("mass", re.compile(_NUMBER + r"\s*(?:кг|кілограм\w*|kg)(?![\w/\\])", re.I), 1000.0),
    ("mass", re.compile(_NUMBER + r"\s*(?:г|гр|грам\w*|g)(?![\w/\\])", re.I), 1.0),
    ("volume", re.compile(_NUMBER + r"\s*(?:л|літр\w*|l)(?![\w/\\])", re.I), 1000.0),
    ("volume", re.compile(_NUMBER + r"\s*(?:мл|ml)(?![\w/\\])", re.I), 1.0),
    ("length", re.compile(_NUMBER + r"\s*(?:м\.?\s?п\.?|м)(?![\wº²/\\])", re.I), 1.0),
    ("piece", re.compile(_NUMBER + r"\s*(?:шт|штук\w*|од)(?![\w])", re.I), 1.0),
]

_TOLERANCE = 0.05  # 1000 g and 1 kg are the same pack; 1.05 kg is not worth a fuss


def _to_float(text: str) -> float:
    return float(text.replace(",", "."))


def tender_unit(unit_name: Optional[str]) -> Optional[Tuple[str, float]]:
    """(dimension, amount of the base unit in one tender unit) or None when the unit is not a plain measure."""
    name = (unit_name or "").lower().strip()
    if not name:
        return None
    if "квадрат" in name or name in ("м2", "м²", "кв.м", "кв. м"):
        return "area", 1.0
    if "кілограм" in name or name in ("кг", "kg"):
        return "mass", 1000.0
    if "тонн" in name or name == "т":
        return "mass", 1_000_000.0
    if "грам" in name or name in ("г", "гр"):
        return "mass", 1.0
    if "мілілітр" in name or name == "мл":
        return "volume", 1.0
    if "літр" in name or name == "л":
        return "volume", 1000.0
    if "метр" in name or name in ("м", "м.п.", "п.м."):
        return "length", 1.0
    if "штук" in name or name in ("шт", "шт.", "од.", "одиниця"):
        return "piece", 1.0
    return None


def offer_packs(title: Optional[str]) -> List[Tuple[str, float]]:
    """Package sizes a store title declares: [("mass", 350.0), ...] in base units (g, ml, m, m2, pieces)."""
    packs = []
    text = title or ""
    for dimension, pattern, factor in _PACK_PATTERNS:
        for match in pattern.finditer(text):
            try:
                packs.append((dimension, _to_float(match.group(1)) * factor))
            except ValueError:
                continue
    return packs


_MEASURES = ("area", "length", "mass", "volume")
_NAME_TOLERANCE = 0.10  # a 10.5 kg item and a 10 kg offer are the same pack; 5.3 kg and 600 ml are not


def _declared_measures(text: Optional[str]) -> List[Tuple[str, float]]:
    return [(kind, amount) for kind, amount in offer_packs(text) if kind in _MEASURES]


def _size_mismatch(item_name: Optional[str], title: Optional[str]) -> Optional[str]:
    """The tender item is a piece (or a package) whose size is in its NAME ("... 5,3кг"): the offer must declare a
    pack of the same dimension and about the same size. A different dimension (mass against volume) counts as a
    mismatch; an offer that declares no pack at all is not judged."""
    wanted = _declared_measures(item_name)
    offered = _declared_measures(title)
    if not wanted or not offered:
        return None
    for kind, amount in offered:
        for want_kind, want_amount in wanted:
            if kind == want_kind and abs(amount - want_amount) <= _NAME_TOLERANCE * want_amount:
                return None
    return "розмір або вимір упаковки інший, ніж у назві позиції тендера"


def units_mismatch(unit_name: Optional[str], title: Optional[str], item_name: Optional[str] = None) -> Optional[str]:
    """Why a store offer is NOT priced for the tender unit, or None when no mismatch is explicit.

    * the tender unit is a measure (m2, m, kg, l) and the title declares a pack of the same dimension of another size
      (20 m2 roll, 350 g pack, 1.5 l bottle)
    * the tender unit is m2 and the title declares only a length (a roll "1.5 x 50 m")
    * the tender unit is a measure and the title declares a count of pieces above one (a set of 10 pcs)
    * the tender unit is a piece and the title declares a set of several pieces
    * the tender unit is a piece or a package and the NAME of the item declares a size (a 5.3 kg canister), while the
      title declares another size or another dimension (600 ml, a different measure than mass)
    A title that declares nothing recognizable is not a mismatch: absence of evidence is not evidence.
    """
    unit = tender_unit(unit_name)
    if unit is None:
        return _size_mismatch(item_name, title)
    dimension, base = unit
    packs = offer_packs(title)
    counts = [amount for kind, amount in packs if kind == "piece" and amount > 1]
    if dimension == "piece":
        return f"набір із {counts[0]:g} шт" if counts else _size_mismatch(item_name, title)
    same = [amount for kind, amount in packs if kind == dimension]
    if same:
        if any(abs(amount - base) <= _TOLERANCE * base for amount in same):
            return None
        return "упаковка іншого розміру, ніж одиниця тендера"
    if dimension == "area" and any(kind == "length" for kind, _ in packs):
        return "ціна за рулон чи довжину, а не за м²"
    if counts:
        return f"ціна за набір із {counts[0]:g} шт"
    return None
