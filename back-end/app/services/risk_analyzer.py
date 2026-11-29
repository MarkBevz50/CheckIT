"""
AI-powered corruption risk analysis for tenders.

Provides:
- Price deviation analysis (tender price vs market median)
- Discriminatory requirements detection via Gemini LLM
- Overall risk score calculation
"""

import json
import logging
from app.core.config import settings
import re
import statistics
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def calculate_price_deviation(
    tender_items: List[Dict[str, Any]],
    matched_items: List[Dict[str, Any]],
    min_observations: int = 3,
    vat_rate: float = 0.20,
) -> List[Dict[str, Any]]:
    """Compare tender unit prices (brought to the price WITH VAT, see ``price_with_vat``) with median store prices.

    A deviation scores only when it rests on at least ``min_observations`` market prices (the same threshold as the
    market estimate of E4.6); with fewer the item gets ``insufficient_data``: the deviation is shown as a reference
    and adds no points.

    For each tender item that has store matches, compute:
      - median_market_price: median of effective store prices
      - deviation_pct: percentage difference (positive = tender is more expensive)
      - risk_level: "high" if deviation > 20%, "medium" if > 10%, "low" otherwise

    Returns a list of per-item risk assessments.
    """
    results = []

    for group in matched_items:
        tender_item = group.get("tender_item", {})
        matches = group.get("matches", [])
        item_name = tender_item.get("name", "")
        price_source = tender_item.get("price_source", "tender")

        # Market-estimated prices are themselves derived from store listings, so
        # comparing them against the store median is tautological. Skip them
        # from risk scoring but keep a visible placeholder in the breakdown so
        # the UI can show why no score was computed.
        if price_source == "market_estimate":
            results.append({
                "item_name": item_name,
                "tender_price": None,  # not a tender price: the screen must not show "Тендер: X ₴"
                "median_market_price": None,
                "deviation_pct": None,
                "risk_level": "excluded",
                "price_source": price_source,
                "reason": "Ціна оцінена з ринку — виключено з ризик-аналізу",
            })
            continue

        if price_source == "unknown":
            results.append({
                "item_name": item_name,
                "tender_price": None,
                "median_market_price": None,
                "deviation_pct": None,
                "risk_level": "excluded",
                "price_source": price_source,
                "reason": "Ціна не вказана — виключено з ризик-аналізу",
            })
            continue

        tender_price = None
        raw = tender_item.get("unit_price")
        if raw is not None:
            try:
                tender_price = float(raw)
            except (ValueError, TypeError):
                pass

        if not tender_price or tender_price <= 0:
            results.append({
                "item_name": item_name,
                "tender_price": tender_price,
                "median_market_price": None,
                "deviation_pct": None,
                "risk_level": "unknown",
                "reason": "Тендерна ціна відсутня або нульова",
            })
            continue

        if not matches:
            results.append({
                "item_name": item_name,
                "tender_price": tender_price,
                "median_market_price": None,
                "deviation_pct": None,
                "risk_level": "unknown",
                "reason": "Немає ринкових даних для порівняння",
            })
            continue

        # Collect effective prices from matched store products
        market_prices = []
        for m in matches:
            ep = m.get("price_on_sale") or m.get("price")
            if ep is not None:
                try:
                    market_prices.append(float(ep))
                except (ValueError, TypeError):
                    pass

        if not market_prices:
            results.append({
                "item_name": item_name,
                "tender_price": tender_price,
                "median_market_price": None,
                "deviation_pct": None,
                "risk_level": "unknown",
                "reason": "Жоден ринковий товар не має ціни",
            })
            continue

        # the tender price in the basis of the stores: with VAT, as it is really paid (E1.8)
        tender_price_net = tender_price
        tender_price, vat_basis, vat_approximate = price_with_vat(tender_price, tender_item, vat_rate)
        vat_text = {
            "unknown": " (база ПДВ невідома, порівняння неточне)",
        }.get(vat_basis, " (ціну без ПДВ перераховано за ставкою, порівняння наближене)" if vat_approximate else "")

        median_price = statistics.median(market_prices)
        if median_price <= 0:
            results.append({
                "item_name": item_name,
                "tender_price": tender_price,
                "median_market_price": median_price,
                "deviation_pct": None,
                "risk_level": "unknown",
                "reason": "Медіанна ринкова ціна нульова",
            })
            continue

        deviation_pct = round((tender_price - median_price) / median_price * 100, 1)

        if len(market_prices) < min_observations:
            results.append({
                "item_name": item_name,
                "tender_price": tender_price_net,
                "tender_price_with_vat": round(tender_price, 2),
                "price_basis": vat_basis,
                "median_market_price": round(median_price, 2),
                "deviation_pct": deviation_pct,
                "observations": len(market_prices),
                "risk_level": "insufficient_data",
                "reason": (
                    f"Недостатньо даних: {len(market_prices)} із {min_observations} потрібних спостережень, "
                    f"відхилення {deviation_pct}% подано лише як довідку{vat_text}"
                ),
            })
            continue

        if abs(deviation_pct) > 20:
            risk_level = "high"
        elif abs(deviation_pct) > 10:
            risk_level = "medium"
        else:
            risk_level = "low"

        results.append({
            "item_name": item_name,
            "tender_price": tender_price_net,
            "tender_price_with_vat": round(tender_price, 2),
            "price_basis": vat_basis,
            "median_market_price": round(median_price, 2),
            "deviation_pct": deviation_pct,
            "observations": len(market_prices),
            "risk_level": risk_level,
            "reason": (
                f"Тендерна ціна {'вище' if deviation_pct > 0 else 'нижче'} "
                f"ринкової на {abs(deviation_pct)}%{vat_text}"
            ),
        })

    return results


async def analyze_discriminatory_requirements(specification_text: str) -> Optional[Dict[str, Any]]:
    """Detect potentially discriminatory requirements in tender specs.

    Tries Claude first; falls back to Gemini on failure / unavailability.
    Looks for requirements that may point to a specific supplier:
    - Overly specific brand/model requirements
    - Unique technical parameters only one vendor satisfies
    - Unusual packaging, color, or certification requirements

    Returns dict with findings or None if all LLMs are unavailable.
    """
    if not specification_text or len(specification_text.strip()) < 50:
        return {
            "discriminatory_requirements": [],
            "summary": "Текст специфікації занадто короткий для аналізу",
            "overall_risk": "low",
        }

    # Primary: Claude (cached system prompt)
    if settings.anthropic_api_key:
        from app.services import claude_validator
        result = await claude_validator.analyze_discriminatory_requirements(
            specification_text
        )
        if result is not None:
            return result
        logger.info(
            "Claude discriminatory analysis returned None — falling back to Gemini"
        )

    # Fallback: Gemini (legacy path)
    from app.services.gemini_validator import _get_model

    model = _get_model()
    if not model:
        logger.warning(
            "Neither Claude nor Gemini available — discriminatory analysis skipped"
        )
        return None

    prompt = f"""Ти — експерт з аналізу тендерної документації в Україні на предмет можливих корупційних ризиків.

ЗАДАЧА: Проаналізуй текст тендерної специфікації та знайди вимоги, які можуть вказувати на конкретного постачальника або обмежувати конкуренцію.

Шукай наступні ознаки:
1. Вказівка конкретного бренду/виробника без формулювання "або еквівалент"
2. Надмірно специфічні технічні параметри (наприклад, точний відтінок кольору, специфічна форма кнопки)
3. Вимоги до сертифікації, якою володіє лише один постачальник
4. Нестандартні вимоги до пакування або маркування
5. Необґрунтовано короткі терміни поставки
6. Вимоги до досвіду, що відсікають більшість учасників
7. Посилання на конкретні ТУ замість ДСТУ/ГОСТ

Поверни JSON об'єкт:
{{
  "discriminatory_requirements": [
    {{
      "text": "цитата з тексту",
      "type": "brand_lock|specific_parameter|certification|packaging|deadline|experience|other",
      "severity": "high|medium|low",
      "explanation": "чому це може бути дискримінаційним"
    }}
  ],
  "summary": "загальний висновок про рівень ризику дискримінації",
  "overall_risk": "high|medium|low"
}}

Якщо дискримінаційних вимог не знайдено — поверни порожній масив discriminatory_requirements з overall_risk = "low".

Текст специфікації:
{specification_text[:25000]}"""

    try:
        response = await model.generate_content_async(prompt)
        logger.info(f"Gemini discriminatory analysis response: {response.text[:300]}")

        try:
            data = json.loads(response.text)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

        match = re.search(r"\{.*\}", response.text, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass

        logger.warning(
            f"Could not parse Gemini discriminatory analysis: {response.text[:200]}"
        )
        return None

    except Exception as e:
        logger.error(f"Gemini discriminatory analysis failed: {e}")
        return None


def _positive_float(value) -> Optional[float]:
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if number > 0 else None


def price_with_vat(price: float, item: Dict[str, Any], vat_rate: float = 0.20):
    """Bring a tender item price to the price the state actually pays, i.e. with VAT (E1.8).

    Principle: stores show prices with VAT, so we compare the price per unit that is really paid. Returns
    ``(price with VAT, basis, approximate)``; the basis comes from the import (``price_vat_basis``):

    * ``included``: the price already has VAT, unchanged
    * ``contract_factor``: without VAT, the supplier charges it; multiplied by amount / amountNet of the contract
    * ``no_vat_payer``: amount == amountNet in the contract, the supplier does not pay VAT, so the price IS the price
      paid and is NOT multiplied
    * ``rate_estimate``: without VAT and no contract: multiplied by (1 + vat_rate); approximate (the participant may
      not be a VAT payer)
    * ``unknown``: no VAT flag in the data: compared as it is, the comparison is inexact

    Rows saved before E1.8 have no basis: it is derived from ``price_vat_included``.
    """
    basis = item.get("price_vat_basis")
    if basis is None:
        flag = item.get("price_vat_included")
        basis = "included" if flag is True else "rate_estimate" if flag is False else "unknown"
    if basis == "contract_factor" and _positive_float(item.get("price_vat_factor")):
        return price * float(item["price_vat_factor"]), basis, False
    if basis == "contract_factor":  # a factor was promised but is missing: do not guess
        return price, "unknown", False
    if basis == "rate_estimate":
        return price * (1 + vat_rate), basis, True
    if basis in ("included", "no_vat_payer"):
        return price, basis, False
    return price, "unknown", False


def _vat_note(unknown: int, approximate: int, vat_rate: float) -> str:
    notes = []
    if unknown:
        notes.append(f"База ПДВ невідома для {unknown} з порівнюваних цін: порівняння неточне.")
    if approximate:
        notes.append(
            f"Ціни без ПДВ перераховано за ставкою {vat_rate * 100:g} %: порівняння наближене "
            "(учасник може бути неплатником ПДВ)."
        )
    if not notes:
        notes.append("Усі ціни порівняно в одній базі: з ПДВ, фактично сплачена ціна за одиницю.")
    return " ".join(notes)


def _market_unit_price(matches: List[Dict[str, Any]]) -> Optional[float]:
    prices = []
    for m in matches:
        price = _positive_float(m.get("price_on_sale") or m.get("price"))
        if price is not None:
            prices.append(price)
    return statistics.median(prices) if prices else None


def _aggregate_level(deviation_pct: float) -> str:
    if abs(deviation_pct) > 25:
        return "high"
    if abs(deviation_pct) > 12:
        return "medium"
    return "low"


def _aggregate_reason(deviation_pct: float, subject: str) -> str:
    if deviation_pct > 0:
        return f"{subject} на {abs(deviation_pct)}% вищий за сумарну ринкову оцінку"
    if deviation_pct < 0:
        return f"{subject} на {abs(deviation_pct)}% нижчий за сумарну ринкову оцінку"
    return f"{subject} співпадає з ринковою оцінкою"


def calculate_aggregate_risk(
    matched_items: List[Dict[str, Any]],
    tender_total: Optional[float],
    min_coverage: float = 0.6,
    vat_rate: float = 0.20,
    tender_vat_included: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    """Compare the tender's cost with the market estimate of the same items (E1.10), in one VAT basis (E1.8).

    Two paths, reported in ``path``:

    * ``tender_prices``: items that carry a tender price (``price_source`` tender or contract). The tender cost
      (unit price with VAT x quantity) of the items WITH a market estimate is compared with the market cost of
      those same items. Coverage is the share of the priced items' tender cost that has an estimate.
    * ``market_only``: no item has a tender price (typical for open tenders). The tender budget is compared with
      the sum of market price x quantity, and only when EVERY item has a market estimate. A budget without VAT is
      multiplied by (1 + vat_rate) and the comparison is marked approximate.

    A coverage below ``min_coverage`` gives ``insufficient_data``: no score, the coverage is shown. Returns
    ``None`` when there are no items to compare at all.
    """
    rows = []
    for group in matched_items:
        item = group.get("tender_item", {})
        quantity = _positive_float(item.get("quantity"))
        if quantity is None:
            continue
        has_tender_price = item.get("price_source", "tender") in ("tender", "contract")
        unit_price = _positive_float(item.get("unit_price")) if has_tender_price else None
        basis, approximate = None, False
        if unit_price is not None:
            unit_price, basis, approximate = price_with_vat(unit_price, item, vat_rate)
        market_price = _market_unit_price(group.get("matches", []))
        rows.append((quantity, unit_price, market_price, basis, approximate))
    if not rows:
        return None

    priced = [r for r in rows if r[1] is not None]
    unknown = approximate_count = 0
    if priced:
        path = "tender_prices"
        total_value = sum(q * p for q, p, _, _, _ in priced)
        estimated = [r for r in priced if r[2] is not None]
        tender_part = sum(q * p for q, p, _, _, _ in estimated)
        market_total = sum(q * m for q, _, m, _, _ in estimated)
        coverage = tender_part / total_value if total_value else 0.0
        compared_tender = tender_part
        items_total, items_with_estimate = len(priced), len(estimated)
        basis_kind = "value"
        subject = "Тендерна вартість позицій з ринковою оцінкою"
        unknown = sum(1 for r in estimated if r[3] == "unknown")
        approximate_count = sum(1 for r in estimated if r[4])
    else:
        path = "market_only"
        estimated = [r for r in rows if r[2] is not None]
        market_total = sum(q * m for q, _, m, _, _ in estimated)
        items_total, items_with_estimate = len(rows), len(estimated)
        coverage = items_with_estimate / items_total
        basis_kind = "items"
        compared_tender = _positive_float(tender_total)
        subject = "Тендерний бюджет"
        if compared_tender is not None:
            if tender_vat_included is False:
                compared_tender *= 1 + vat_rate
                approximate_count = 1
            elif tender_vat_included is None:
                unknown = 1

    result: Dict[str, Any] = {
        "path": path,
        "coverage_basis": basis_kind,
        "coverage_pct": round(coverage * 100, 1),
        "min_coverage_pct": round(min_coverage * 100, 1),
        "items_with_estimate": items_with_estimate,
        "items_total": items_total,
        "vat_basis_normalized": unknown == 0,
        "vat_approximate": approximate_count > 0,
        "vat_unknown_count": unknown,
        "vat_note": _vat_note(unknown, approximate_count, vat_rate),
        "tender_total": round(compared_tender, 2) if compared_tender else None,
        "market_total": round(market_total, 2) if market_total else None,
        "deviation_pct": None,
    }

    if market_total <= 0 or not compared_tender:
        result["risk_level"] = "insufficient_data"
        result["reason"] = (
            "Недостатньо даних: немає ринкової оцінки" if market_total <= 0 else "Недостатньо даних: немає бюджету тендера"
        )
        return result

    deviation_pct = round((compared_tender - market_total) / market_total * 100, 1)
    result["deviation_pct"] = deviation_pct
    enough = coverage >= min_coverage if path == "tender_prices" else items_with_estimate == items_total
    if not enough:
        result["risk_level"] = "insufficient_data"
        if path == "tender_prices":
            result["reason"] = (
                f"Недостатньо даних: ринкова оцінка є лише для {result['coverage_pct']}% вартості позицій "
                f"(потрібно не менше {result['min_coverage_pct']}%)"
            )
        else:
            result["reason"] = (
                f"Недостатньо даних: ринкова оцінка є лише для {items_with_estimate} з {items_total} позицій "
                "(для порівняння з бюджетом потрібна для всіх)"
            )
        return result

    result["risk_level"] = _aggregate_level(deviation_pct)
    result["reason"] = _aggregate_reason(deviation_pct, subject)
    return result


def calculate_overall_risk_score(
    price_risks: List[Dict[str, Any]],
    discriminatory_analysis: Optional[Dict[str, Any]] = None,
    aggregate_risk: Optional[Dict[str, Any]] = None,
    doc_findings_in_score: bool = False,
) -> Dict[str, Any]:
    """Calculate an overall risk score (0-100) based on price and discriminatory analyses.

    Scoring:
    - Price deviation contributes up to 50 points
    - Discriminatory requirements contribute up to 50 points, but only when ``doc_findings_in_score`` is true
      (E1.10: the documentation analysis is not accurate enough yet; findings are shown apart, without points)
    - When per-item prices are missing, falls back to ``aggregate_risk`` —
      the tender budget vs. the sum of market estimates.

    Returns a summary dict with score, level, and breakdown.
    """
    price_score = 0
    excluded_count = 0
    if price_risks:
        high_count = sum(1 for r in price_risks if r.get("risk_level") == "high")
        medium_count = sum(1 for r in price_risks if r.get("risk_level") == "medium")
        total_assessed = sum(1 for r in price_risks if r.get("risk_level") in ("high", "medium", "low"))
        excluded_count = sum(1 for r in price_risks if r.get("risk_level") == "excluded")

        if total_assessed > 0:
            price_score = min(50, round(
                (high_count * 50 + medium_count * 25) / total_assessed
            ))

    # Fallback: if we have no per-item assessment at all, derive the price
    # score from the aggregate budget vs. market estimate.
    if price_score == 0 and aggregate_risk:
        agg_level = aggregate_risk.get("risk_level")
        if agg_level == "high":
            price_score = 40
        elif agg_level == "medium":
            price_score = 20
        elif agg_level == "low":
            price_score = 5

    discrim_score = 0
    if discriminatory_analysis and doc_findings_in_score:
        overall = discriminatory_analysis.get("overall_risk", "low")
        if overall == "high":
            discrim_score = 50
        elif overall == "medium":
            discrim_score = 25

        # Additional per-finding scoring
        findings = discriminatory_analysis.get("discriminatory_requirements", [])
        high_findings = sum(1 for f in findings if f.get("severity") == "high")
        medium_findings = sum(1 for f in findings if f.get("severity") == "medium")
        finding_score = min(50, high_findings * 15 + medium_findings * 8)
        discrim_score = max(discrim_score, finding_score)

    total_score = min(100, price_score + discrim_score)

    price_assessable = any(r.get("risk_level") in ("high", "medium", "low") for r in price_risks or []) or bool(
        aggregate_risk and aggregate_risk.get("risk_level") in ("high", "medium", "low")
    )
    if total_score >= 60:
        level = "high"
    elif total_score >= 30:
        level = "medium"
    elif not price_assessable and discrim_score == 0:
        level = "insufficient_data"
    else:
        level = "low"

    return {
        "risk_score": total_score,
        "risk_level": level,
        "price_risk_score": price_score,
        "discriminatory_risk_score": discrim_score,
        "excluded_items_count": excluded_count,
        "documentation_findings_in_score": doc_findings_in_score,
        "breakdown": {
            "price_deviations": price_risks,
            "discriminatory_analysis": discriminatory_analysis,
            "aggregate_risk": aggregate_risk,
        },
    }
