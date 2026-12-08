from app.financial_intelligence.analysis import run_deterministic_analysis


def _record(
    metric_name,
    value,
    year,
    *,
    currency="USD",
    company="Example Corp",
    segment=None,
):
    return {
        "company_name": company,
        "metric_name": metric_name,
        "normalized_value": str(value),
        "reporting_period": f"FY{year}",
        "fiscal_year": year,
        "period_type": "annual",
        "currency": currency,
        "segment": segment,
        "geographic_scope": None,
        "source_id": f"S{year}",
    }


def test_revenue_growth_uses_dynamic_records():
    records = [
        _record("total_revenue", 100, 2023),
        _record("total_revenue", 125, 2024),
        _record("total_revenue", 150, 2025),
    ]

    result = run_deterministic_analysis(records, "year_over_year_growth")

    assert [row["value"] for row in result["result"]] == ["25.00", "20.00"]
    assert result["warnings"] == []


def test_net_margin_uses_matching_period_and_currency():
    records = [
        _record("total_revenue", 100, 2025),
        _record("net_income", 12, 2025),
        _record("net_income", 9, 2024),
        _record("total_revenue", 90, 2024),
    ]

    result = run_deterministic_analysis(records, "net_profit_margin")

    assert {row["reporting_period"]: row["value"] for row in result["result"]} == {
        "FY2024": "10.00",
        "FY2025": "12.00",
    }


def test_ratio_does_not_match_unverified_currency_or_unit():
    records = [
        _record("net_income", 12, 2025, currency=None),
        _record("total_revenue", 100, 2025, currency=None),
    ]

    result = run_deterministic_analysis(records, "net_profit_margin")

    assert result["result"] == []
    assert any("Missing compatible" in warning for warning in result["warnings"])


def test_financial_ratio_requires_explicit_debt_operand():
    records = [
        _record("total_debt", 50, 2025),
        _record("shareholders_equity", 100, 2025),
    ]

    result = run_deterministic_analysis(records, "debt_to_equity")

    assert result["result"][0]["value"] == "0.50"


def test_segment_contribution_matches_consolidated_revenue():
    records = [
        _record("segment_revenue", 40, 2025, segment="Energy"),
        _record("total_revenue", 100, 2025),
    ]

    result = run_deterministic_analysis(records, "segment_revenue_contribution")

    assert result["result"][0]["value"] == "40.00"


def test_missing_currency_prevents_cross_period_absolute_comparison():
    records = [
        _record("total_revenue", 100, 2024, currency=None),
        _record("total_revenue", 150, 2025, currency=None),
    ]

    result = run_deterministic_analysis(records, "absolute_change")

    assert result["result"] == []
    assert any("currency" in warning for warning in result["warnings"])


def test_zero_starting_value_has_no_percentage_change():
    records = [
        _record("total_revenue", 0, 2024),
        _record("total_revenue", 10, 2025),
    ]

    result = run_deterministic_analysis(records, "percentage_change")

    assert result["result"] == []
    assert any("zero" in warning for warning in result["warnings"])
