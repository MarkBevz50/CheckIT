"""Quality metrics of a control run: pure functions on plain dicts (unit-tested in back-end/tests).

Definitions (also in PLAN/DIPLOMA_NOTES.md, section "Метрики якості"):

  coverage_ge1 / coverage_ge3   share of the goods items that have at least 1 / at least 3 relevant observations
                                (a relevant match with a price); 3 is the reliability threshold of E4.6
  precision_all                 among the matches the validator accepted as relevant AND the owner has labeled,
                                the share labeled "same" or "analog"; precision_same counts only "same".
                                labeled_share says how much of the accepted matches is labeled; the rest goes to the
                                labeling queue, so the labeled set grows with every run
  recall_labeled                among the labeled pairs ("same"/"analog") that the run actually saw as candidates,
                                the share the validator accepted. Only on labeled pairs: the labeled set is not a
                                random sample, so this is a lower-confidence number
  false alarm                   a tender with overall risk >= medium whose price part is not backed by data
                                (aggregate risk with coverage below the threshold, or per-item deviation from fewer
                                than 3 observations). A score that comes only from documentation findings is
                                "unverified" until quotes are verified (E1.9); it is reported, not counted
  c10                           the expected behavior of C10: no relevant matches at all
"""

import statistics
from typing import Dict, Iterable, List, Optional, Tuple

from app.services.units import analyze_offer, units_mismatch

POSITIVE = ("same", "analog")
MIN_OBSERVATIONS = 3
AGGREGATE_MIN_COVERAGE = 0.6  # equals Settings.aggregate_min_coverage (a test keeps them in sync)
MAX_RATIO = 5.0  # equals Settings.price_max_ratio


def _number(value) -> Optional[float]:
    try:
        number = float(str(value).replace(",", ".").replace(" ", ""))
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def observations(item: dict) -> int:
    """Relevant matches of an item that carry a price."""
    relevant = set(item.get("relevant_urls") or [])
    return sum(1 for c in item.get("candidates", []) if c.get("url") in relevant and _number(c.get("price_on_sale") or c.get("price")))


def ratio(numerator: float, denominator: float) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


def coverage(items: List[dict], k: int) -> Optional[float]:
    return ratio(sum(1 for item in items if observations(item) >= k), len(items))


def priced_offers(item: dict) -> List[dict]:
    """The relevant offers of an item that carry a price."""
    relevant = set(item.get("relevant_urls") or [])
    return [c for c in item.get("candidates", []) if c.get("url") in relevant and _number(c.get("price_on_sale") or c.get("price"))]


def offer_analyses(item: dict) -> List[dict]:
    """Every priced relevant offer analysed per unit of the tender (E2.5): status ok / pack_unknown / mismatch."""
    return [
        analyze_offer(item.get("unit_name"), item.get("name"), c, _number(c.get("price_on_sale") or c.get("price")), item.get("unit_code"))
        for c in priced_offers(item)
    ]


def comparable_count(item: dict) -> int:
    """Offers with a known package (converted or exactly one unit): the observations that may raise an alarm."""
    return sum(1 for a in offer_analyses(item) if a["status"] == "ok")


def comparable_count_legacy(item: dict) -> int:
    """What E1.16 counted as comparable: every offer without an EXPLICIT unit mismatch (an offer with no package at
    all counted as comparable). Kept to show the before and after of E2.5 on the same snapshot."""
    return sum(1 for c in priced_offers(item) if not units_mismatch(item.get("unit_name"), c.get("title"), item.get("name")))


def pack_unknown_item(item: dict) -> bool:
    """The offers exist but too few have a known package: the item cannot raise an alarm because of the packages."""
    analyses = offer_analyses(item)
    known = sum(1 for a in analyses if a["status"] == "ok")
    unknown = sum(1 for a in analyses if a["status"] == "pack_unknown")
    return known < MIN_OBSERVATIONS <= known + unknown


def comparable_coverage(items: List[dict], k: int, legacy: bool = False) -> Optional[float]:
    count = comparable_count_legacy if legacy else comparable_count
    return ratio(sum(1 for item in items if count(item) >= k), len(items))


def label_index(labels: dict, pair_rows: Iterable[dict]) -> Dict[Tuple[str, str], str]:
    """(item_id, url) -> label, from labels.json ("pairs") and the rows that describe the pairs."""
    result = {}
    for row in pair_rows:
        label = labels.get("pairs", {}).get(row["pair_id"])
        if label:
            result[(row["item_id"], row["url"])] = label
    return result


def match_quality(items: List[dict], labeled: Dict[Tuple[str, str], str]) -> dict:
    accepted = [(item["item_id"], url) for item in items for url in set(item.get("relevant_urls") or [])]
    known = [labeled[pair] for pair in accepted if pair in labeled]
    unlabeled = [pair for pair in accepted if pair not in labeled]
    correct = sum(1 for label in known if label in POSITIVE)
    same = sum(1 for label in known if label == "same")

    seen_positive, recalled = 0, 0
    for item in items:
        urls = {c.get("url") for c in item.get("candidates", [])}
        accepted_urls = set(item.get("relevant_urls") or [])
        for url in urls:
            if labeled.get((item["item_id"], url)) in POSITIVE:
                seen_positive += 1
                recalled += url in accepted_urls
    return {
        "accepted": len(accepted), "labeled": len(known), "correct": correct, "same": same,
        "precision_all": ratio(correct, len(known)), "precision_same": ratio(same, len(known)),
        "labeled_share": ratio(len(known), len(accepted)),
        "recall_labeled": ratio(recalled, seen_positive), "recall_n": seen_positive,
        "unlabeled": unlabeled,
    }


def deviation_stands(deviation: dict, item: dict) -> Optional[str]:
    """None when a deviation that scores really stands, else why it does not (the criterion of E1.16, on the converted
    prices of E2.5).

    A false alarm is an alarm that rests on an incomparable comparison, not only on too few observations:
    * fewer than 3 relevant priced offers, or fewer than 3 with a KNOWN package (the others are pack_unknown or cannot
      be converted: another dimension, a set of pieces);
    * the tender price is BELOW the market (it is not evidence of an overstated price);
    * the tender and the market price per unit differ more than MAX_RATIO times: a unit artifact, not a deviation.
    The labeling of pairs checked the PRODUCT but not the unit, so the older criterion was optimistic.
    """
    if observations(item) < MIN_OBSERVATIONS:
        return "few_observations"
    pct = deviation.get("deviation_pct")
    if pct is not None and pct <= 0:
        return "below_market"
    analyses = offer_analyses(item)
    known = [a["unit_price"] for a in analyses if a["status"] == "ok"]
    if len(known) < MIN_OBSERVATIONS:
        return "pack_unknown" if any(a["status"] == "pack_unknown" for a in analyses) else "unit_mismatch"
    tender = _number(deviation.get("tender_price_with_vat") or deviation.get("tender_price"))
    market = statistics.median(known)
    if tender and market and max(tender / market, market / tender) > MAX_RATIO:
        return "ratio_exceeded"
    return None


def assess_alarm(risk: Optional[dict], items: List[dict], min_coverage: float = AGGREGATE_MIN_COVERAGE) -> dict:
    """Classify the overall risk of one tender: none | supported | unsupported | unverified_doc."""
    if not risk:
        return {"level": None, "alarm": False, "class": "no_risk_result"}
    level = risk.get("risk_level")
    alarm = level in ("medium", "high")
    price_score = risk.get("price_risk_score") or 0
    doc_score = risk.get("discriminatory_risk_score") or 0
    breakdown = risk.get("breakdown") or {}
    if not alarm:
        return {"level": level, "alarm": False, "class": "none"}

    price_supported = None
    why: List[str] = []
    if price_score > 0:
        by_name = {item["name"]: item for item in items}
        deviations = [d for d in breakdown.get("price_deviations", []) if d.get("risk_level") in ("high", "medium")]
        if deviations:
            reasons = [deviation_stands(d, by_name.get(d.get("item_name"), {})) for d in deviations]
            price_supported = all(reason is None for reason in reasons)
            why = sorted({reason for reason in reasons if reason})
        else:
            aggregate = breakdown.get("aggregate_risk") or {}
            coverage_share = (aggregate.get("coverage_pct") or 0) / 100.0
            below = aggregate.get("deviation_pct") is not None and aggregate["deviation_pct"] <= 0
            price_supported = aggregate.get("risk_level") in ("high", "medium") and coverage_share >= min_coverage and not below
            why = ["below_market"] if below else []
    if price_supported is False:
        klass = "unsupported"
    elif price_supported is True:
        klass = "supported"
    elif doc_score > 0:
        klass = "unverified_doc"
    else:
        klass = "unsupported"  # a level without any positive component: no evidence at all
    return {"level": level, "alarm": True, "class": klass, "price_score": price_score, "doc_score": doc_score,
            "why_unsupported": why, "criterion": "E1.16"}


def llm_errors(usage: List[dict], parse_failures: int) -> dict:
    calls = len(usage)
    truncated = sum(1 for u in usage if u.get("stop_reason") == "max_tokens")
    return {"calls": calls, "parse_failures": parse_failures, "max_tokens": truncated,
            "error_share": ratio(parse_failures + truncated, calls)}


def expected_behavior(items: List[dict], labeled: Dict[Tuple[str, str], str], rules: dict) -> dict:
    """Per-item expectations: {"C10-01": {"max_accepted": 0}, "C10-03": {"allowed_labels": ["same", "analog"]}}.
    met is True / False, or None when nothing was violated but some accepted match carries no label (cannot be verified)."""
    violated, unverified = set(), 0
    for item in items:
        rule = rules.get(item["item_id"])
        if not rule:
            continue
        accepted = set(item.get("relevant_urls") or [])
        if "max_accepted" in rule and len(accepted) > rule["max_accepted"]:
            violated.add(item["item_id"])
        if "allowed_labels" in rule:
            for url in accepted:
                label = labeled.get((item["item_id"], url))
                if label is None:
                    unverified += 1
                elif label not in rule["allowed_labels"]:
                    violated.add(item["item_id"])
    return {"met": None if (not violated and unverified) else not violated, "violated_items": sorted(violated), "unverified": unverified}


def quality_by_set(items: List[dict], sets: Dict[str, Dict[Tuple[str, str], str]]) -> dict:
    """match_quality of the same items for each label set (the unlabeled list is dropped)."""
    return {name: {k: v for k, v in match_quality(items, index).items() if k != "unlabeled"} for name, index in sets.items()}


def tender_metrics(run: dict, labeled: Dict[Tuple[str, str], str], expected: Optional[dict] = None) -> dict:
    items = run["items"]
    quality = match_quality(items, labeled)
    findings = ((run.get("risk") or {}).get("breakdown") or {}).get("discriminatory_analysis") or {}
    findings = findings.get("discriminatory_requirements", []) if isinstance(findings, dict) else []
    usage = run.get("usage", [])
    metrics = {
        "items": len(items), "coverage_ge1": coverage(items, 1), "coverage_ge3": coverage(items, 3),
        "comparable_ge1": comparable_coverage(items, 1), "comparable_ge3": comparable_coverage(items, 3),
        "comparable_ge1_legacy": comparable_coverage(items, 1, True), "comparable_ge3_legacy": comparable_coverage(items, 3, True),
        "pack_unknown_items": sum(1 for item in items if pack_unknown_item(item)),
        "scored_items": sum(1 for d in ((run.get("risk") or {}).get("breakdown") or {}).get("price_deviations", [])
                            if d.get("risk_level") in ("high", "medium", "low")),
        **{k: v for k, v in quality.items() if k != "unlabeled"},
        "unlabeled_accepted": len(quality["unlabeled"]),
        "alarm": assess_alarm(run.get("risk"), items),
        "doc_findings": len(findings),
        "cost_usd": round(sum(u["cost"] for u in usage), 5),
        "cost_real_usd": round(sum(u["cost"] for u in usage if not u["cached"]), 5),
        "seconds": run.get("seconds"),
        "llm": llm_errors(usage, run.get("parse_failures", 0)),
        "gemini_calls": run.get("gemini_calls", 0),
        "errors": run.get("errors", []),
    }
    if expected is not None and "items" in expected:
        verdict = expected_behavior(items, labeled, expected["items"])
        metrics["expected_behavior_met"] = verdict["met"]
        metrics["expected_violated_items"] = verdict["violated_items"]
        metrics["expected_unverified"] = verdict["unverified"]
        metrics["accepted_matches"] = sum(len(set(item.get("relevant_urls") or [])) for item in items)
    elif expected is not None:
        accepted_pairs = [(item["item_id"], url) for item in items for url in set(item.get("relevant_urls") or [])]
        metrics["expected_behavior_met"] = len(accepted_pairs) == expected.get("relevant_matches", 0)
        metrics["expected_relevant_matches"] = expected.get("relevant_matches", 0)
        metrics["accepted_matches"] = len(accepted_pairs)
        # what the accepted matches are by the labels: false ones ("no") are what false_matches_allowed is about
        metrics["accepted_false"] = sum(1 for pair in accepted_pairs if labeled.get(pair) == "no")
        metrics["accepted_unlabeled"] = sum(1 for pair in accepted_pairs if pair not in labeled)
    return metrics


def summarize(runs: List[dict], per_tender: Dict[str, dict], labeled: Dict[Tuple[str, str], str]) -> dict:
    all_items = [item for run in runs for item in run["items"]]
    quality = match_quality(all_items, labeled)
    alarms = [m["alarm"] for m in per_tender.values()]
    alarm_count = sum(1 for a in alarms if a["alarm"])
    unsupported = sum(1 for a in alarms if a["class"] == "unsupported")
    usage = [u for run in runs for u in run.get("usage", [])]
    seconds = [m["seconds"] for m in per_tender.values() if m.get("seconds")]
    return {
        "tenders": len(runs), "items": len(all_items),
        "coverage_ge1": coverage(all_items, 1), "coverage_ge3": coverage(all_items, 3),
        "comparable_ge1": comparable_coverage(all_items, 1), "comparable_ge3": comparable_coverage(all_items, 3),
        "comparable_ge1_legacy": comparable_coverage(all_items, 1, True), "comparable_ge3_legacy": comparable_coverage(all_items, 3, True),
        "pack_unknown_items": sum(m["pack_unknown_items"] for m in per_tender.values()),
        "scored_items": sum(m["scored_items"] for m in per_tender.values()),
        "scored_share": ratio(sum(m["scored_items"] for m in per_tender.values()), len(all_items)),
        **{k: v for k, v in quality.items() if k != "unlabeled"},
        "unlabeled_accepted": len(quality["unlabeled"]),
        "alarms": alarm_count, "unsupported_alarms": unsupported,
        "unverified_doc_alarms": sum(1 for a in alarms if a["class"] == "unverified_doc"),
        "false_alarm_rate": ratio(unsupported, alarm_count),
        "doc_findings": sum(m["doc_findings"] for m in per_tender.values()),
        "cost_usd": round(sum(u["cost"] for u in usage), 5),
        "cost_real_usd": round(sum(u["cost"] for u in usage if not u["cached"]), 5),
        "cost_per_tender_usd": ratio(sum(u["cost"] for u in usage), len(runs)),
        "seconds_per_tender": round(sum(s["total"] for s in seconds) / len(seconds), 1) if seconds else None,
        "llm": llm_errors(usage, sum(run.get("parse_failures", 0) for run in runs)),
        "gemini_calls": sum(run.get("gemini_calls", 0) for run in runs),
    }
