"""Units of measure for comparability checks (E1.16): no LLM, only what the tender unit and the store title say.

This is NOT the unit normalization of E2.5 (it does not convert prices). It only detects an EXPLICIT mismatch between
the unit a tender item is priced in and the package a store offer is priced for, so that an incomparable pair does not
reach the risk score: a tender price per square metre against a roll of 20 square metres, a price per kilogram against a
350 g pack.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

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


# Prozorro unit codes (UN/ECE Recommendation 20) of the plain measures; any other code (a package, a set, a pair, a box, a
# roll) falls back to the name and is logged once, so that the table can grow from real data (E1.17)
UNIT_CODES = {
    "KGM": ("mass", 1000.0), "GRM": ("mass", 1.0), "TNE": ("mass", 1_000_000.0),
    "LTR": ("volume", 1000.0), "MLT": ("volume", 1.0),
    "MTK": ("area", 1.0), "MTR": ("length", 1.0),
    "PCE": ("piece", 1.0), "H87": ("piece", 1.0),
}
_unknown_codes_logged = set()


def tender_unit(unit_name: Optional[str], unit_code: Optional[str] = None) -> Optional[Tuple[str, float]]:
    """(dimension, amount of the base unit in one tender unit) or None when the unit is not a plain measure.

    The Prozorro unit code decides first (it does not depend on how the name is written); a code outside the table
    falls back to the name.
    """
    code = (unit_code or "").strip().upper()
    if code in UNIT_CODES:
        return UNIT_CODES[code]
    if code and code not in _unknown_codes_logged:
        _unknown_codes_logged.add(code)
        logger.warning(f"Unit code {code!r} is not in the table, the unit name {unit_name!r} is used instead")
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


# ---- E2.5: the price of an offer per unit of the tender ------------------------------------------------------------

_RANGE = re.compile(_NUMBER + r"\s*[-\u2013\u2014]\s*" + _NUMBER + r"\s*(?:кг|г|гр|л|мл|kg|g|l|ml|м)\b", re.I)
_MULTIPACK = [
    re.compile(_NUMBER + r"\s*(?:кг|кілограм\w*|kg|г|гр|грам\w*|g|л|літр\w*|l|мл|ml)\s*[xх\u00d7*]\s*(\d+)\b", re.I),
    re.compile(r"\b(\d+)\s*[xх\u00d7*]\s*" + _NUMBER + r"\s*(?:кг|кілограм\w*|kg|г|гр|грам\w*|g|л|літр\w*|l|мл|ml)", re.I),
]
_WEIGHED_WORDS = re.compile(r"\bваго(?:ве|вий|ва|ві)\b|на\s+вагу|\bваг\.", re.I)
_SIZE_TOLERANCE = 0.01


def _distinct(amounts: List[float]) -> List[float]:
    out: List[float] = []
    for amount in sorted(amounts):
        if not out or abs(amount - out[-1]) > _SIZE_TOLERANCE * out[-1]:
            out.append(amount)
    return out


def _fmt_pack(dimension: str, amount: float) -> str:
    if dimension == "mass":
        text = f"{amount / 1000:g} кг" if amount >= 1000 else f"{amount:g} г"
    elif dimension == "volume":
        text = f"{amount / 1000:g} л" if amount >= 1000 else f"{amount:g} мл"
    elif dimension == "area":
        text = f"{amount:g} м²"
    elif dimension == "length":
        text = f"{amount:g} м"
    else:
        text = f"{amount:g} шт"
    return text.replace(".", ",")  # decimal comma, as the interface shows numbers


def _result(status: str, **fields: Any) -> Dict[str, Any]:
    base = {"status": status, "reason": None, "pack": None, "pack_source": None, "factor": None, "unit_price": None}
    base.update(fields)
    return base


def analyze_offer(
    unit_name: Optional[str],
    item_name: Optional[str],
    offer: Dict[str, Any],
    price: float,
    unit_code: Optional[str] = None,
) -> Dict[str, Any]:
    """The price of one store offer per unit of the tender, and how sure we are about the package (E2.5).

    ``status``:
    * ``ok``: the package is known, ``unit_price`` is the price per tender unit (``factor`` = how much the price was
      multiplied, 1 when the package is exactly one unit);
    * ``pack_unknown``: the tender unit is a measure (kg, g, l, ml, m2, m) and the offer does not say what package its
      price is for (nothing declared, several sizes, only a range of weight), or the unit is not a measure: it is
      not compared and cannot raise an alarm;
    * ``mismatch``: the offer is priced for something else (another dimension, a set of pieces) and cannot be converted.

    Where the size comes from (``pack_source``): ``field`` (structured data of the store: Silpo gives the ratio, the
    displayed size and a flag of sold-by-weight), ``title_word`` (the unambiguous words "вагове" or "на вагу": the
    price is per kilogram), ``title`` (one unambiguous package in the title, also "900 г х 10 шт"). A range of weight in
    the title ("0,7-1,5 кг") is NOT enough: without a field or a word it stays ``pack_unknown``.
    """
    title = offer.get("title") or ""
    unit = tender_unit(unit_name, unit_code)

    if unit is None:  # a package, a set, a pair, a roll: no price conversion, only the size in the item name is compared
        mismatch = _size_mismatch(item_name, title)
        if mismatch:
            return _result("mismatch", reason=mismatch)
        return _result("ok", pack="як у тендері", factor=1.0, unit_price=price)

    dimension, base = unit
    packs = offer_packs(title)
    counts = [amount for kind, amount in packs if kind == "piece" and amount > 1]

    if dimension == "piece":
        if counts:  # a set of N pieces: the price per piece
            return _result("ok", pack=f"набір {counts[0]:g} шт", pack_source="title", factor=1 / counts[0], unit_price=price / counts[0])
        mismatch = _size_mismatch(item_name, title)
        if mismatch:
            return _result("mismatch", reason=mismatch)
        return _result("ok", pack="штука", factor=1.0, unit_price=price)

    # the tender unit is a measure: the package of the offer decides
    weighed_field = offer.get("sold_by_weight") is True or str(offer.get("ratio") or "").strip().lower() in ("кг", "kg")
    size_text = offer.get("size_text")
    field_packs = [amount for kind, amount in offer_packs(size_text) if kind == dimension] if size_text else []

    if weighed_field and dimension == "mass":  # structured data: the price is per kilogram
        return _result("ok", pack="1 кг (ваговий)", pack_source="field", factor=base / 1000.0, unit_price=price * base / 1000.0)
    if len(_distinct(field_packs)) == 1:
        amount = _distinct(field_packs)[0]
        return _result("ok", pack=_fmt_pack(dimension, amount), pack_source="field", factor=base / amount, unit_price=price * base / amount)

    if dimension == "mass" and _WEIGHED_WORDS.search(title):  # an unambiguous word: the price is per kilogram
        return _result("ok", pack="1 кг (ваговий)", pack_source="title_word", factor=base / 1000.0, unit_price=price * base / 1000.0)

    same = _distinct([amount for kind, amount in packs if kind == dimension])
    if len(same) == 1:
        if _RANGE.search(title):
            return _result("pack_unknown", reason="у назві лише діапазон ваги без підтвердження")
        amount = same[0]
        for pattern in _MULTIPACK:
            found = pattern.search(title)
            if found:
                numbers = [float(x.replace(",", ".")) for x in found.groups()]
                amount = amount * (numbers[-1] if pattern is _MULTIPACK[0] else numbers[0])
                break
        return _result("ok", pack=_fmt_pack(dimension, amount), pack_source="title", factor=base / amount, unit_price=price * base / amount)
    if len(same) > 1:
        return _result("pack_unknown", reason="у назві кілька різних розмірів")

    other = [kind for kind, _ in packs if kind in _MEASURES and kind != dimension]
    if other:
        return _result("mismatch", reason="вимір упаковки інший, ніж одиниця тендера")
    if counts:
        return _result("mismatch", reason=f"ціна за набір із {counts[0]:g} шт")
    return _result("pack_unknown", reason="розмір упаковки не вказано")
