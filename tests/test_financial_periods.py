from app.services.financial_periods import (
    parse_explicit_period,
    parse_period_columns,
    parse_statement_scale,
)


def test_annual_columns_recover_year_end_and_each_period():
    text = """Example Corp
Consolidated Statements of Operations
(in millions, except per share data)
Year Ended December 31,
2025
2024
2023
Total revenue
1
2
3
"""

    periods, header = parse_period_columns(text)

    assert [period["reporting_period"] for period in periods] == [
        "FY2025",
        "FY2024",
        "FY2023",
    ]
    assert [period["period_end"] for period in periods] == [
        "2025-12-31",
        "2024-12-31",
        "2023-12-31",
    ]
    assert all(period["period_start"] == f"{period['fiscal_year']}-01-01" for period in periods)
    assert "Year Ended December 31" in header


def test_balance_sheet_columns_are_point_in_time():
    text = """Example Corp
Consolidated Balance Sheets
December 31,
2025
December 31,
2024
Total assets
10
8
"""

    periods, _ = parse_period_columns(text)

    assert [period["period_type"] for period in periods] == [
        "point_in_time",
        "point_in_time",
    ]
    assert [period["period_end"] for period in periods] == [
        "2025-12-31",
        "2024-12-31",
    ]


def test_explicit_period_is_derived_from_source_and_units_are_plural_safe():
    period = parse_explicit_period(
        "FY2025",
        "Year Ended December 31,\n2025\nTotal revenue\n1,200",
    )

    assert period == {
        "period_type": "annual",
        "period_start": "2025-01-01",
        "period_end": "2025-12-31",
        "period_duration_months": 12,
    }
    assert parse_statement_scale("(in millions)") == ("millions", 1_000_000)
