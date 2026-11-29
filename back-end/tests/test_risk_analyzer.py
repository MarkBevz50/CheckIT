"""risk_analyzer: price deviation, aggregate risk and the overall score."""

import pytest

from app.services.risk_analyzer import (
    price_with_vat,
    calculate_aggregate_risk,
    calculate_overall_risk_score,
    calculate_price_deviation,
)


def group(name="Сир", price=100.0, source="tender", quantity=1, market=()):
    return {
        "tender_item": {"name": name, "unit_price": price, "price_source": source, "quantity": quantity},
        "matches": [{"price": p} for p in market],
    }


def assess(g):
    # the older tests use one market price: the minimum is lowered to 1 here, E1.13 tests below use the default
    return calculate_price_deviation([], [g], min_observations=1)[0]


def assess_default(g):
    return calculate_price_deviation([], [g])[0]


# ---- calculate_price_deviation ----------------------------------------

@pytest.mark.parametrize(
    "tender_price, market, level, deviation",
    [
        (100.0, [100.0], "low", 0.0),
        (110.0, [100.0], "low", 10.0),  # exactly 10% is still low
        (111.0, [100.0], "medium", 11.0),
        (120.0, [100.0], "medium", 20.0),  # exactly 20% is still medium
        (121.0, [100.0], "high", 21.0),
        (79.0, [100.0], "low", -21.0),  # cheaper than the market adds no risk (E1.16: information only)
        (100.0, [95.0, 100.0, 140.0], "low", 0.0),  # median, not mean
    ],
)
def test_deviation_thresholds(tender_price, market, level, deviation):
    result = assess(group(price=tender_price, market=market))
    assert result["risk_level"] == level
    assert result["deviation_pct"] == deviation


def test_median_market_price_is_reported():
    result = assess(group(price=100.0, market=[80.0, 100.0, 120.0]))
    assert result["median_market_price"] == 100.0


def test_reason_says_higher_or_lower():
    assert "вище" in assess(group(price=150.0, market=[100.0]))["reason"]
    assert "нижча" in assess(group(price=50.0, market=[100.0]))["reason"]


def test_sale_price_wins_over_regular_price():
    g = group(price=100.0)
    g["matches"] = [{"price": 200.0, "price_on_sale": 100.0}]
    assert assess(g)["deviation_pct"] == 0.0


@pytest.mark.parametrize("source", ["market_estimate", "unknown"])
def test_estimated_and_unknown_prices_are_excluded(source):
    result = assess(group(source=source, market=[100.0]))
    assert result["risk_level"] == "excluded"
    assert result["deviation_pct"] is None


@pytest.mark.parametrize("price", [None, 0, -5, "abc"])
def test_missing_or_invalid_tender_price_is_unknown(price):
    assert assess(group(price=price, market=[100.0]))["risk_level"] == "unknown"


def test_no_matches_is_unknown():
    result = assess(group(market=[]))
    assert result["risk_level"] == "unknown"
    assert "ринкових даних" in result["reason"]


def test_matches_without_prices_are_unknown():
    g = group()
    g["matches"] = [{"price": None}, {"price": "abc"}, {}]
    assert assess(g)["risk_level"] == "unknown"


def test_zero_median_is_unknown():
    assert assess(group(price=50.0, market=[0.0, 0.0]))["risk_level"] == "unknown"


def test_each_group_gets_its_own_result():
    results = calculate_price_deviation([], [group("a", 100, market=[100]), group("b", 200, market=[100])], min_observations=1)
    assert [r["item_name"] for r in results] == ["a", "b"]
    assert [r["risk_level"] for r in results] == ["low", "high"]


def agg(groups, total, **kwargs):
    """The aggregate with the minimum of observations lowered to 1: the older tests use a single market price."""
    kwargs.setdefault("min_observations", 1)
    return calculate_aggregate_risk(groups, total, **kwargs)


# ---- calculate_aggregate_risk -----------------------------------------
# Path "tender_prices": items carry tender prices. Path "market_only": none does, the budget is compared.

def test_aggregate_without_items_is_none():
    assert agg([], 1000.0) is None
    assert agg([group(quantity=0, market=[100.0])], 1000.0) is None


@pytest.mark.parametrize(
    "tender_price, level",
    [(100.0, "low"), (112.0, "low"), (113.0, "medium"), (125.0, "medium"), (126.0, "high"), (70.0, "low")]  # below the market adds no risk,
)
def test_aggregate_thresholds_on_tender_prices(tender_price, level):
    # market total = median 100 * quantity 10 = 1000
    result = agg([group(price=tender_price, quantity=10, market=[100.0])], None)
    assert result["path"] == "tender_prices"
    assert result["risk_level"] == level
    assert result["market_total"] == 1000.0
    assert result["coverage_pct"] == 100.0


def test_tender_prices_path_compares_only_items_with_an_estimate():
    # b has no estimate: its tender cost (1000) must not inflate the comparison (the E1.10 bug: +197%)
    groups = [group("a", price=100.0, quantity=1, market=[100.0]), group("b", price=1000.0, quantity=1, market=[])]
    result = agg(groups, 5000.0, min_coverage=0.0)
    assert result["tender_total"] == 100.0
    assert result["deviation_pct"] == 0.0
    assert result["risk_level"] == "low"


def test_tender_prices_coverage_is_by_value_and_below_the_minimum_is_insufficient():
    groups = [group("a", price=100.0, quantity=3, market=[200.0]), group("b", price=100.0, quantity=7, market=[])]
    result = agg(groups, 1000.0, min_coverage=0.6)
    assert result["coverage_pct"] == 30.0
    assert result["risk_level"] == "insufficient_data"
    assert "не менше 60.0%" in result["reason"]
    assert result["deviation_pct"] == -50.0  # still shown, but not scored


def test_tender_prices_coverage_at_the_minimum_is_enough():
    groups = [group("a", price=100.0, quantity=6, market=[100.0]), group("b", price=100.0, quantity=4, market=[])]
    assert agg(groups, 1000.0, min_coverage=0.6)["risk_level"] == "low"


def test_tender_prices_with_a_double_price_and_full_coverage_is_high():
    result = agg([group(price=200.0, quantity=5, market=[100.0])], 1000.0)
    assert result["risk_level"] == "high"
    assert result["deviation_pct"] == 100.0


def test_market_only_path_when_no_item_has_a_tender_price():
    groups = [group("a", price=None, source="unknown", quantity=10, market=[100.0]),
              group("b", price=None, source="unknown", quantity=5, market=[200.0])]
    result = agg(groups, 3000.0)
    assert result["path"] == "market_only"
    assert result["market_total"] == 2000.0
    assert result["deviation_pct"] == 50.0
    assert result["risk_level"] == "high"
    assert result["coverage_basis"] == "items"


def test_market_only_path_needs_an_estimate_for_every_item():
    groups = [group("a", price=None, source="unknown", quantity=10, market=[100.0]),
              group("b", price=None, source="unknown", quantity=5, market=[])]
    result = agg(groups, 3000.0)
    assert result["path"] == "market_only"
    assert result["risk_level"] == "insufficient_data"
    assert result["items_with_estimate"] == 1 and result["items_total"] == 2
    assert "для всіх" in result["reason"]


@pytest.mark.parametrize("budget", [None, 0, -1])
def test_market_only_path_needs_a_budget(budget):
    result = agg([group(price=None, source="unknown", quantity=2, market=[100.0])], budget)
    assert result["path"] == "market_only"
    assert result["risk_level"] == "insufficient_data"


def test_market_estimate_prices_are_not_tender_prices():
    # an old imported market_estimate price is not a tender price: the item goes to the market_only path
    result = agg([group(price=9999.0, source="market_estimate", quantity=1, market=[100.0])], 100.0)
    assert result["path"] == "market_only"


def test_aggregate_says_that_the_vat_basis_is_not_normalized():
    result = agg([group(quantity=1, market=[100.0])], None)
    assert result["vat_basis_normalized"] is False
    assert "ПДВ" in result["vat_note"]


def test_aggregate_reason_texts():
    groups = lambda price: [group(price=price, quantity=1, market=[100.0])]  # noqa: E731
    assert "вищий" in agg(groups(150.0), None)["reason"]
    assert "нижчий" in agg(groups(50.0), None)["reason"]
    assert "співпадає" in agg(groups(100.0), None)["reason"]


# ---- calculate_overall_risk_score -------------------------------------

def risk(level):
    return {"risk_level": level}


def test_empty_inputs_give_zero_score():
    result = calculate_overall_risk_score([])
    assert result["risk_score"] == 0
    assert result["risk_level"] == "insufficient_data"  # nothing could be assessed: not "low"


def test_price_score_counts_high_and_medium_among_assessed():
    # 1 high (50) + 1 medium (25) + 2 low over 4 assessed items -> round(75 / 4) = 19
    result = calculate_overall_risk_score([risk("high"), risk("medium"), risk("low"), risk("low")])
    assert result["price_risk_score"] == 19
    assert result["risk_level"] == "low"


def test_price_score_is_capped_at_50():
    assert calculate_overall_risk_score([risk("high")] * 3)["price_risk_score"] == 50


def test_excluded_and_unknown_items_are_not_assessed():
    result = calculate_overall_risk_score([risk("excluded"), risk("excluded"), risk("unknown")])
    assert result["price_risk_score"] == 0
    assert result["excluded_items_count"] == 2


@pytest.mark.parametrize("level, score", [("high", 40), ("medium", 20), ("low", 5)])
def test_aggregate_risk_is_the_fallback_when_no_item_is_assessed(level, score):
    result = calculate_overall_risk_score([risk("excluded")], aggregate_risk=risk(level))
    assert result["price_risk_score"] == score


def test_aggregate_risk_is_ignored_when_items_were_assessed():
    result = calculate_overall_risk_score([risk("high")], aggregate_risk=risk("low"))
    assert result["price_risk_score"] == 50


@pytest.mark.parametrize("overall, score", [("high", 50), ("medium", 25), ("low", 0)])
def test_discriminatory_overall_level(overall, score):
    result = calculate_overall_risk_score([], {"overall_risk": overall}, doc_findings_in_score=True)
    assert result["discriminatory_risk_score"] == score


def test_discriminatory_findings_can_raise_the_score():
    analysis = {
        "overall_risk": "low",
        "discriminatory_requirements": [{"severity": "high"}, {"severity": "high"}, {"severity": "medium"}],
    }
    # 2 * 15 + 8 = 38 beats the overall level (0)
    assert calculate_overall_risk_score([], analysis, doc_findings_in_score=True)["discriminatory_risk_score"] == 38


def test_discriminatory_score_is_capped_at_50():
    analysis = {"overall_risk": "low", "discriminatory_requirements": [{"severity": "high"}] * 10}
    assert calculate_overall_risk_score([], analysis, doc_findings_in_score=True)["discriminatory_risk_score"] == 50


@pytest.mark.parametrize(
    "price, discrim, level",
    [
        (None, None, "insufficient_data"),
        ("high", None, "medium"),  # 50 -> medium
        ("medium", {"overall_risk": "medium"}, "medium"),  # 25 + 25 = 50
        ("high", {"overall_risk": "high"}, "high"),  # 100
        (None, {"overall_risk": "medium"}, "low"),  # 25 -> low
    ],
)
def test_overall_level_from_combined_score(price, discrim, level):
    price_risks = [risk(price)] if price else []
    result = calculate_overall_risk_score(price_risks, discrim, doc_findings_in_score=True)
    assert result["risk_level"] == level


def test_total_score_is_capped_at_100():
    analysis = {"overall_risk": "high", "discriminatory_requirements": [{"severity": "high"}] * 5}
    assert calculate_overall_risk_score([risk("high")], analysis, doc_findings_in_score=True)["risk_score"] == 100


def test_breakdown_contains_all_inputs():
    prices, analysis, aggregate = [risk("low")], {"overall_risk": "low"}, {"risk_level": "low"}
    breakdown = calculate_overall_risk_score(prices, analysis, aggregate)["breakdown"]
    assert breakdown == {
        "price_deviations": prices,
        "discriminatory_analysis": analysis,
        "aggregate_risk": aggregate,
    }


# ---- E1.10: documentation findings outside the score, insufficient data ----

FINDINGS = {"overall_risk": "high", "discriminatory_requirements": [{"severity": "high"}] * 4}


def test_documentation_findings_do_not_add_points_by_default():
    with_doc = calculate_overall_risk_score([risk("low")], FINDINGS)
    price_only = calculate_overall_risk_score([risk("low")], None)
    assert with_doc["discriminatory_risk_score"] == 0
    assert with_doc["risk_score"] == price_only["risk_score"]
    assert with_doc["risk_level"] == price_only["risk_level"]
    assert with_doc["documentation_findings_in_score"] is False
    # the findings are still in the breakdown for the separate block
    assert with_doc["breakdown"]["discriminatory_analysis"] == FINDINGS


def test_documentation_findings_add_points_when_the_flag_is_on():
    result = calculate_overall_risk_score([risk("low")], FINDINGS, doc_findings_in_score=True)
    assert result["discriminatory_risk_score"] == 50
    assert result["documentation_findings_in_score"] is True


def test_insufficient_aggregate_adds_no_points_and_gives_insufficient_level():
    aggregate = agg(
        [group("a", price=100.0, quantity=1, market=[300.0]), group("b", price=900.0, quantity=1, market=[])], 1000.0
    )
    assert aggregate["risk_level"] == "insufficient_data"
    result = calculate_overall_risk_score([risk("unknown")], None, aggregate)
    assert result["price_risk_score"] == 0
    assert result["risk_level"] == "insufficient_data"


def test_aggregate_with_enough_data_still_gives_a_normal_level():
    aggregate = agg([group(price=200.0, quantity=1, market=[100.0])], None)
    result = calculate_overall_risk_score([], None, aggregate)
    assert result["price_risk_score"] == 40
    assert result["risk_level"] == "medium"


def test_eval_report_uses_the_same_coverage_threshold_as_the_settings():
    import sys
    from pathlib import Path

    from app.core.config import Settings

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval"))
    from quality import metrics

    assert metrics.AGGREGATE_MIN_COVERAGE == Settings.model_fields["aggregate_min_coverage"].default


# ---- E1.11: market estimates and contract prices ----------------------------

def test_a_market_estimate_item_does_not_expose_a_tender_price():
    result = assess(group(price=77.0, source="market_estimate", market=[100.0]))
    assert result["risk_level"] == "excluded"
    assert result["tender_price"] is None  # the screen must not show "Тендер: 77 ₴" for a price that is not the tender's


def test_a_contract_price_counts_as_a_tender_price_in_the_aggregate():
    result = agg([group(price=200.0, source="contract", quantity=5, market=[100.0])], None)
    assert result["path"] == "tender_prices"
    assert result["risk_level"] == "high"


# ---- E1.13: minimum observations per item -----------------------------------

def test_two_observations_give_no_points_but_a_reference_deviation():
    result = assess_default(group(price=200.0, market=[100.0, 100.0]))
    assert result["risk_level"] == "insufficient_data"
    assert result["deviation_pct"] == 100.0  # shown as a reference
    assert result["observations"] == 2
    assert "2 із 3" in result["reason"]
    assert calculate_overall_risk_score([result])["price_risk_score"] == 0


def test_three_observations_score():
    result = assess_default(group(price=200.0, market=[100.0, 100.0, 100.0]))
    assert result["risk_level"] == "high"
    assert result["observations"] == 3
    assert calculate_overall_risk_score([result])["price_risk_score"] == 50


def test_the_minimum_is_configurable():
    g = group(price=200.0, market=[100.0, 100.0])
    assert calculate_price_deviation([], [g], min_observations=2)[0]["risk_level"] == "high"
    assert calculate_price_deviation([], [g], min_observations=5)[0]["risk_level"] == "insufficient_data"


def test_the_eval_report_uses_the_same_minimum_as_the_settings():
    import sys
    from pathlib import Path

    from app.core.config import Settings

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval"))
    from quality import metrics

    assert metrics.MIN_OBSERVATIONS == Settings.model_fields["price_min_observations"].default


# ---- E1.8: one VAT basis ----------------------------------------------------

def vat_group(basis, price=100.0, factor=None, market=(120.0, 120.0, 120.0), quantity=1):
    g = group(price=price, quantity=quantity, market=list(market), source="contract")
    g["tender_item"].update({"price_vat_basis": basis, "price_vat_factor": factor})
    return g


def test_price_with_vat_for_every_basis():
    rate = 0.2
    assert price_with_vat(100.0, {"price_vat_basis": "included"}, rate) == (100.0, "included", False)
    assert price_with_vat(100.0, {"price_vat_basis": "contract_factor", "price_vat_factor": 1.07}, rate) == (107.0, "contract_factor", False)
    assert price_with_vat(100.0, {"price_vat_basis": "no_vat_payer", "price_vat_factor": 1.0}, rate) == (100.0, "no_vat_payer", False)
    assert price_with_vat(100.0, {"price_vat_basis": "rate_estimate"}, rate) == (120.0, "rate_estimate", True)
    assert price_with_vat(100.0, {"price_vat_basis": "unknown"}, rate) == (100.0, "unknown", False)


def test_a_contract_factor_without_the_factor_is_not_guessed():
    assert price_with_vat(100.0, {"price_vat_basis": "contract_factor"}, 0.2) == (100.0, "unknown", False)


def test_rows_saved_before_e18_derive_the_basis_from_the_flag():
    assert price_with_vat(100.0, {"price_vat_included": True}, 0.2)[1] == "included"
    assert price_with_vat(100.0, {"price_vat_included": False}, 0.2)[1:] == ("rate_estimate", True)
    assert price_with_vat(100.0, {}, 0.2)[1] == "unknown"


def test_a_price_without_vat_from_a_vat_payer_contract_is_compared_with_vat():
    # 100 without VAT x 1.2 (factor from the contract) = 120 against the stores' 120: no deviation (it was -16.7%)
    result = calculate_price_deviation([], [vat_group("contract_factor", factor=1.2)])[0]
    assert result["deviation_pct"] == 0.0
    assert result["tender_price"] == 100.0 and result["tender_price_with_vat"] == 120.0
    assert result["price_basis"] == "contract_factor"
    assert "наближене" not in result["reason"] and "невідома" not in result["reason"]


def test_a_non_vat_payer_price_is_not_multiplied():
    result = calculate_price_deviation([], [vat_group("no_vat_payer", factor=1.0)])[0]
    assert result["tender_price_with_vat"] == 100.0
    assert result["deviation_pct"] == -16.7  # the state really pays 100 against stores' 120


def test_the_rate_estimate_is_marked_approximate_and_unknown_is_marked_inexact():
    approx = calculate_price_deviation([], [vat_group("rate_estimate")])[0]
    assert approx["tender_price_with_vat"] == 120.0 and "наближене" in approx["reason"]
    unknown = calculate_price_deviation([], [vat_group("unknown")])[0]
    assert unknown["tender_price_with_vat"] == 100.0 and "невідома" in unknown["reason"]


def test_the_aggregate_compares_in_the_vat_basis_and_reports_it():
    exact = agg([vat_group("contract_factor", factor=1.2)], None)
    assert exact["deviation_pct"] == 0.0 and exact["vat_basis_normalized"] is True and exact["vat_approximate"] is False
    approx = agg([vat_group("rate_estimate")], None)
    assert approx["deviation_pct"] == 0.0 and approx["vat_approximate"] is True and "неплатником" in approx["vat_note"]
    unknown = agg([vat_group("unknown")], None)
    assert unknown["vat_basis_normalized"] is False and unknown["vat_unknown_count"] == 1


def market_only_group():
    g = group(price=None, source="unknown", quantity=10, market=[100.0, 100.0, 100.0])
    return g


@pytest.mark.parametrize(
    "vat_included, budget_compared, approximate, normalized",
    [(True, 1200.0, False, True), (False, 1440.0, True, True), (None, 1200.0, False, False)],
)
def test_the_market_only_budget_is_brought_to_the_price_with_vat(vat_included, budget_compared, approximate, normalized):
    # market total 1000; the budget is 1200 with VAT, or 1200 without VAT (1440 with 20% VAT, approximate), or unknown
    result = agg([market_only_group()], 1200.0, tender_vat_included=vat_included)
    assert result["path"] == "market_only"
    assert result["tender_total"] == budget_compared
    assert result["vat_approximate"] is approximate
    assert result["vat_basis_normalized"] is normalized


# ---- E1.16: comparability guards ---------------------------------------------

def cgroup(price=100.0, unit="кілограм", offers=(), quantity=1, source="tender"):
    """offers: (price, title) pairs."""
    g = group(price=price, quantity=quantity, source=source)
    g["tender_item"]["unit_name"] = unit
    g["tender_item"]["price_vat_basis"] = "included"
    g["matches"] = [{"price": p, "title": title} for p, title in offers]
    return g


def prices(*values, title="Борошно 1 кг"):  # a known package: exactly one unit
    return [(v, title) for v in values]


def one(g, **kwargs):
    return calculate_price_deviation([], [g], **kwargs)[0]


def test_a_price_below_the_market_adds_no_risk_and_is_marked_as_information():
    # 40 against a market of 100: -60% (abs() used to make it "high"); the ratio is 2.5, below the limit of 5
    result = one(cgroup(price=40.0, offers=prices(100.0, 100.0, 100.0)))
    assert result["risk_level"] == "low" and result["below_market"] is True
    assert result["deviation_pct"] == -60.0
    assert "не ознака завищення" in result["reason"] and "розбіжність одиниць" in result["reason"]
    assert calculate_overall_risk_score([result])["price_risk_score"] == 0


def test_a_price_above_the_market_still_scores():
    result = one(cgroup(price=160.0, offers=prices(100.0, 100.0, 100.0)))
    assert result["risk_level"] == "high" and "below_market" not in result


def test_unit_mismatch_excludes_the_item_when_too_few_comparable_offers_remain():
    # the offers are priced per metre of a roll (a length), the tender per m2: another dimension, no conversion
    offers = [(428.0, "Мембрана 20 м"), (1149.0, "Мембрана 50 м"), (990.0, "Мембрана 30 м")]
    result = one(cgroup(price=24.5, unit="метр квадратний", offers=offers))
    assert result["risk_level"] == "incomparable" and result["excluded_reason"] == "unit_mismatch"
    assert "перевірте одиниці" in result["reason"]
    assert calculate_overall_risk_score([result])["price_risk_score"] == 0


def test_unit_mismatched_offers_are_dropped_and_the_rest_decide():
    offers = prices(100.0, 100.0, 100.0) + [(350.0, "Борошно 10 шт")]  # per kg tender: a set of pieces is dropped
    result = one(cgroup(price=100.0, offers=offers))
    assert result["risk_level"] == "low" and result["observations"] == 3


def test_too_few_offers_overall_is_insufficient_data_not_a_unit_mismatch():
    result = one(cgroup(price=100.0, offers=[(100.0, "Борошно 10 шт"), (110.0, "Борошно 10 шт")]))
    assert result["risk_level"] == "insufficient_data"


@pytest.mark.parametrize("tender_price, deviation", [(520.0, 420.0), (16.0, -84.0)])
def test_a_gap_of_more_than_5_times_in_either_direction_is_incomparable(tender_price, deviation):
    result = one(cgroup(price=tender_price, offers=prices(100.0, 100.0, 100.0)))
    assert result["risk_level"] == "incomparable" and result["excluded_reason"] == "ratio_exceeded"
    assert "понад 5 разів" in result["reason"]
    assert result["deviation_pct"] == pytest.approx(tender_price - 100.0, abs=0.2)


def test_a_gap_of_exactly_5_times_is_still_compared():
    assert one(cgroup(price=500.0, offers=prices(100.0, 100.0, 100.0)))["risk_level"] == "high"


def test_a_heterogeneous_market_is_not_scored():
    # prices 100, 200, 300: the coefficient of variation is 50%, above 33%
    result = one(cgroup(price=210.0, offers=prices(100.0, 200.0, 300.0)))
    assert result["risk_level"] == "incomparable" and result["excluded_reason"] == "market_heterogeneous"
    assert "сильно різняться" in result["reason"] and "50%" in result["reason"]


def test_a_homogeneous_market_is_scored():
    # 100, 110, 120: CV about 9%
    assert one(cgroup(price=150.0, offers=prices(100.0, 110.0, 120.0)))["risk_level"] == "high"


def test_the_limits_are_configurable():
    g = cgroup(price=210.0, offers=prices(100.0, 200.0, 300.0))
    assert one(g, max_cv=0.6)["risk_level"] != "incomparable"
    g = cgroup(price=300.0, offers=prices(100.0, 100.0, 100.0))
    assert one(g, max_ratio=10.0)["risk_level"] == "high"


def test_the_summary_says_how_many_items_were_scored_and_why_the_others_were_not():
    items = [
        cgroup(price=160.0, offers=prices(100.0, 100.0, 100.0)),                       # scored, high
        cgroup(price=40.0, offers=prices(100.0, 100.0, 100.0)),                        # scored, below the market
        cgroup(price=600.0, offers=prices(100.0, 100.0, 100.0)),                       # ratio
        cgroup(price=210.0, offers=prices(100.0, 200.0, 300.0)),                       # heterogeneous
        cgroup(price=100.0, offers=prices(100.0)),                                     # insufficient
        group(price=None, source="unknown", market=[100.0]),                           # no price
    ]
    summary = calculate_overall_risk_score(calculate_price_deviation([], items))["price_summary"]
    assert summary["items_total"] == 6 and summary["items_scored"] == 2 and summary["items_below_market"] == 1
    assert summary["items_excluded"] == {"ratio_exceeded": 1, "market_heterogeneous": 1}
    assert summary["items_insufficient"] == 1 and summary["items_without_price"] == 1


# aggregate

def test_the_aggregate_counts_coverage_after_the_exclusions_and_lists_them():
    comparable = cgroup(price=100.0, quantity=6, offers=prices(100.0, 100.0, 100.0))
    heterogeneous = cgroup(price=100.0, quantity=4, offers=prices(100.0, 200.0, 300.0))
    result = calculate_aggregate_risk([comparable, heterogeneous], None, min_coverage=0.7)
    # only 600 of the 1000 tender cost has a comparable estimate: 60% is below the 70% minimum
    assert result["coverage_pct"] == 60.0 and result["risk_level"] == "insufficient_data"
    assert result["items_excluded"] == {"market_heterogeneous": 1}


def test_the_aggregate_excludes_a_unit_mismatch_and_a_huge_gap():
    ok = cgroup(price=100.0, quantity=1, offers=prices(100.0, 100.0, 100.0))
    gap = cgroup(price=1.0, quantity=1, offers=prices(100.0, 100.0, 100.0))
    mismatch = cgroup(price=5.0, unit="метр квадратний", quantity=1, offers=[(400.0, "Мембрана 20 м")] * 3)
    result = calculate_aggregate_risk([ok, gap, mismatch], None, min_coverage=0.0)
    assert result["items_excluded"] == {"ratio_exceeded": 1, "unit_mismatch": 1}
    assert result["items_with_estimate"] == 1


def test_a_budget_below_the_market_is_information_not_risk():
    result = calculate_aggregate_risk([cgroup(price=40.0, quantity=10, offers=prices(100.0, 100.0, 100.0))], None)
    assert result["risk_level"] == "low" and result["below_market"] is True
    assert result["deviation_pct"] == -60.0 and "не ознака завищення" in result["reason"]
    assert calculate_overall_risk_score([], None, result)["price_risk_score"] == 0  # E1.19: no fallback points for a budget below the market


def test_the_ratio_rule_does_not_apply_to_the_market_only_budget():
    # without item prices there is no tender price to compare an item with; only the budget vs the market sum
    g = cgroup(price=None, source="unknown", quantity=10, offers=prices(100.0, 100.0, 100.0))
    result = calculate_aggregate_risk([g], 8000.0, tender_vat_included=True)
    assert result["path"] == "market_only" and result["risk_level"] == "high"


# ---- E2.5: conversion of the package, pack_unknown, the guards on converted prices ----------------------------------

def offers_of(*pairs):
    return [(price, title) for price, title in pairs]


def test_the_guards_work_on_the_converted_price_per_unit_not_on_the_raw_price():
    # raw prices 35, 100, 50 for 350 g, 1 kg, 500 g: all 100 per kg after the conversion
    offers = offers_of((35.0, "Сир 350 г"), (100.0, "Сир 1 кг"), (50.0, "Сир 500 г"))
    result = one(cgroup(price=300.0, offers=offers))
    # raw ratio would be 300 / 50 = 6 (above 5) and the raw CV about 52%; on 100 per kg: ratio 3, CV 0
    assert result["risk_level"] == "high" and result["median_market_price"] == 100.0
    assert result["observations"] == 3 and result["converted_count"] == 2


def test_the_ratio_limit_still_catches_a_real_gap_after_the_conversion():
    offers = offers_of((35.0, "Сир 350 г"), (100.0, "Сир 1 кг"), (50.0, "Сир 500 г"))
    result = one(cgroup(price=700.0, offers=offers))  # 7 times the converted median of 100
    assert result["risk_level"] == "incomparable" and result["excluded_reason"] == "ratio_exceeded"


def test_the_cv_is_computed_on_converted_prices():
    # 350 g for 35 (= 100 per kg), 1 kg for 200, 500 g for 150 (= 300 per kg): CV 50% on converted prices
    offers = offers_of((35.0, "Сир 350 г"), (200.0, "Сир 1 кг"), (150.0, "Сир 500 г"))
    result = one(cgroup(price=210.0, offers=offers))
    assert result["risk_level"] == "incomparable" and result["excluded_reason"] == "market_heterogeneous"


def test_each_observation_is_listed_with_its_raw_price_pack_source_factor_and_converted_price():
    offers = [(35.0, "Сир 350 г"), (100.0, "Сир 1 кг"), (50.0, "Сир 500 г"), (80.0, "Сир")]
    g = cgroup(price=120.0, offers=offers)
    for number, m in enumerate(g["matches"]):
        m.update({"url": f"https://shop/{number}", "store_name": "Магазин"})
    detail = {d["url"]: d for d in one(g)["observations_detail"]}
    first = detail["https://shop/0"]
    assert first["raw_price"] == 35.0 and first["pack"] == "350 г" and first["pack_source"] == "title"
    assert first["factor"] == pytest.approx(1000 / 350, rel=1e-3) and first["unit_price"] == pytest.approx(100.0)
    assert first["store"] == "Магазин" and first["status"] == "ok"
    assert detail["https://shop/3"]["status"] == "pack_unknown" and detail["https://shop/3"]["unit_price"] is None
    assert "розмір упаковки не вказано" in detail["https://shop/3"]["reason"]


def test_offers_without_a_package_are_pack_unknown_and_never_raise_an_alarm():
    # a measure unit in the tender (kg), offers say nothing about the package: counted, not compared
    result = one(cgroup(price=500.0, offers=[(100.0, "Борошно"), (110.0, "Борошно пшеничне"), (120.0, "Борошно вищого сорту")]))
    assert result["risk_level"] == "insufficient_data" and result["insufficient_reason"] == "pack_unknown"
    assert result["pack_unknown_count"] == 3 and result["observations"] == 0
    assert "розмір упаковки не вказано" in result["reason"]
    assert calculate_overall_risk_score([result])["price_risk_score"] == 0


def test_two_known_and_two_unknown_offers_are_still_not_enough_for_an_alarm():
    offers = offers_of((100.0, "Борошно 1 кг"), (100.0, "Борошно 1 кг"), (500.0, "Борошно"), (500.0, "Борошно"))
    result = one(cgroup(price=500.0, offers=offers))
    assert result["risk_level"] == "insufficient_data" and result["insufficient_reason"] == "pack_unknown"
    assert result["observations"] == 2 and result["pack_unknown_count"] == 2


def test_three_known_offers_decide_and_unknown_ones_do_not_move_the_estimate():
    offers = offers_of((100.0, "Борошно 1 кг"), (100.0, "Борошно 1 кг"), (100.0, "Борошно 1 кг"), (900.0, "Борошно"), (900.0, "Борошно"))
    result = one(cgroup(price=160.0, offers=offers))
    assert result["risk_level"] == "high" and result["median_market_price"] == 100.0
    assert result["observations"] == 3 and result["pack_unknown_count"] == 2


def test_a_piece_tender_does_not_need_a_declared_package():
    result = one(cgroup(price=160.0, unit="штука", offers=offers_of((100.0, "Ручка"), (100.0, "Ручка"), (100.0, "Ручка"))))
    assert result["risk_level"] == "high" and result.get("insufficient_reason") is None


def test_the_unit_code_of_the_item_decides_the_unit():
    g = cgroup(price=160.0, unit="щось незрозуміле", offers=offers_of((100.0, "Борошно 1 кг"),) * 3)
    g["tender_item"]["unit_code"] = "KGM"
    assert one(g)["risk_level"] == "high"


def test_the_summary_counts_pack_unknown_items_and_converted_offers():
    items = [
        cgroup(price=160.0, offers=offers_of((35.0, "Сир 350 г"), (100.0, "Сир 1 кг"), (50.0, "Сир 500 г"))),  # scored, 2 converted
        cgroup(price=500.0, offers=offers_of((100.0, "Борошно"), (110.0, "Борошно"), (120.0, "Борошно"))),  # pack unknown
    ]
    summary = calculate_overall_risk_score(calculate_price_deviation([], items))["price_summary"]
    assert summary["items_pack_unknown"] == 1 and summary["offers_converted"] == 2 and summary["items_scored"] == 1


# ---- E1.19: items below the market are not in the denominator of the score -----------------------------------------

def c04_like():
    """One overstated item (160 against 100) and two below the market (40 against 100): the C04 shape."""
    return [
        cgroup(price=160.0, quantity=10, offers=prices(100.0, 100.0, 100.0)),
        cgroup(price=40.0, quantity=1, offers=prices(100.0, 100.0, 100.0)),
        cgroup(price=40.0, quantity=1, offers=prices(100.0, 100.0, 100.0)),
    ]


def test_items_below_the_market_do_not_dilute_an_overstated_item():
    results = calculate_price_deviation([], c04_like())
    assert [r["risk_level"] for r in results] == ["high", "low", "low"] and [bool(r.get("below_market")) for r in results] == [False, True, True]
    result = calculate_overall_risk_score(results)
    assert result["price_risk_score"] == 50  # 50 / 1 item in the denominator, not 50 / 3 = 17
    assert result["risk_level"] == "medium"


def test_the_summary_keeps_them_in_the_coverage_but_not_in_the_score():
    summary = calculate_overall_risk_score(calculate_price_deviation([], c04_like()))["price_summary"]
    assert summary["items_scored"] == 3 and summary["items_below_market"] == 2
    assert summary["items_in_score"] == 1  # "estimate based on one item"


def test_the_summary_gives_the_value_share_of_the_items_that_raised_the_alarm():
    summary = calculate_overall_risk_score(calculate_price_deviation([], c04_like()))["price_summary"]
    # tender costs: 160 x 10 = 1600 (alarm), 40, 40 -> 1600 / 1680
    assert summary["alarm_items"] == 1
    assert summary["priced_cost"] == 1680.0 and summary["alarm_cost"] == 1600.0
    assert summary["alarm_value_share"] == pytest.approx(1600 / 1680, abs=1e-4)


def test_a_tender_with_only_items_below_the_market_scores_nothing_and_is_not_an_alarm():
    items = [cgroup(price=40.0, offers=prices(100.0, 100.0, 100.0)) for _ in range(3)]
    result = calculate_overall_risk_score(calculate_price_deviation([], items))
    assert result["price_risk_score"] == 0 and result["risk_level"] == "low"
    assert result["price_summary"]["items_in_score"] == 0 and result["price_summary"]["alarm_items"] == 0
    assert result["price_summary"]["alarm_value_share"] == 0.0


def test_a_below_market_aggregate_gives_no_fallback_points():
    aggregate = {"risk_level": "low", "below_market": True}
    assert calculate_overall_risk_score([], None, aggregate)["price_risk_score"] == 0
    assert calculate_overall_risk_score([], None, {"risk_level": "low"})["price_risk_score"] == 5  # unchanged without the flag


def test_a_medium_item_alone_still_scores_by_the_old_formula():
    items = [cgroup(price=115.0, offers=prices(100.0, 100.0, 100.0)), cgroup(price=100.0, offers=prices(100.0, 100.0, 100.0))]
    result = calculate_overall_risk_score(calculate_price_deviation([], items))
    assert result["price_risk_score"] == 12  # (25 + 0) / 2 = 12.5, rounded by Python to 12: a price equal to the market is not "below": it stays in the denominator
