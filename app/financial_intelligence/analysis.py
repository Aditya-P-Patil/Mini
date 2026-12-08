from collections import defaultdict
from decimal import Decimal, InvalidOperation
from itertools import product

from app.financial_intelligence.calculations import (
    CALCULATION_REGISTRY,
    CALCULATION_SPECS,
)


_METRIC_OPERANDS = {
    "gross_profit_margin": ("gross_profit", "total_revenue"),
    "operating_profit_margin": ("operating_income", "total_revenue"),
    "net_profit_margin": ("net_income", "total_revenue"),
    "current_ratio": ("current_assets", "current_liabilities"),
    "quick_ratio": (
        "cash_and_equivalents",
        "short_term_investments",
        "accounts_receivable",
        "current_liabilities",
    ),
    "cash_ratio": (
        "cash_and_equivalents",
        "short_term_investments",
        "current_liabilities",
    ),
    "working_capital": ("current_assets", "current_liabilities"),
    "debt_to_equity": ("total_debt", "shareholders_equity"),
    "debt_to_assets": ("total_debt", "total_assets"),
    "equity_to_assets": ("shareholders_equity", "total_assets"),
    "net_debt": ("total_debt", "cash_and_equivalents"),
    "interest_coverage": ("operating_income", "interest_expense"),
    "free_cash_flow": ("operating_cash_flow", "capital_expenditure"),
    "operating_cash_flow_margin": ("operating_cash_flow", "total_revenue"),
}
_MARGIN_TO_OPERANDS = {
    "gross_margin_change": ("gross_profit", "total_revenue"),
    "operating_margin_change": ("operating_income", "total_revenue"),
    "net_margin_change": ("net_income", "total_revenue"),
}


def _decimal(value):
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return number if number.is_finite() else None


def _same_reporting_basis(
    left: dict,
    right: dict,
    *,
    compare_segment: bool = True,
    compare_period: bool = True,
) -> bool:
    left_currency = (left.get("currency") or "").upper()
    right_currency = (right.get("currency") or "").upper()
    currencies_compatible = (
        left_currency == right_currency and bool(left_currency)
    ) or (
        not left_currency
        and not right_currency
        and left.get("document_id") == right.get("document_id")
        and left.get("original_unit")
        and left.get("original_unit") == right.get("original_unit")
        and str(left.get("scale") or "1") == str(right.get("scale") or "1")
    )
    periods_compatible = (
        not compare_period
        or (
            left.get("reporting_period") == right.get("reporting_period")
            and left.get("period_type") == right.get("period_type")
        )
    )
    return (
        left.get("company_name") == right.get("company_name")
        and periods_compatible
        and currencies_compatible
        and (
            not compare_segment
            or (left.get("segment") or "").casefold()
            == (right.get("segment") or "").casefold()
        )
        and (left.get("geographic_scope") or "").casefold()
        == (right.get("geographic_scope") or "").casefold()
    )


def _select_records(
    records: list[dict],
    *,
    metric_name: str | None,
    company_name: str | None,
    reporting_period: str | None,
) -> list[dict]:
    selected = records
    if metric_name:
        selected = [
            record for record in selected
            if record.get("metric_name") == metric_name
        ]
    if company_name:
        selected = [
            record for record in selected
            if (record.get("company_name") or "").casefold() == company_name.casefold()
        ]
    if reporting_period:
        selected = [
            record for record in selected
            if record.get("reporting_period") == reporting_period
        ]
    return selected


def _basis_group(record: dict) -> tuple:
    currency = (record.get("currency") or "").upper()
    unknown_context = (
        (
            record.get("document_id"),
            record.get("original_unit"),
            str(record.get("scale") or "1"),
        )
        if not currency
        and record.get("document_id") is not None
        and record.get("original_unit")
        else ("unverified", record.get("source_id"))
    )
    return (
        record.get("company_name"),
        currency,
        record.get("period_type"),
        (record.get("segment") or "").casefold(),
        (record.get("geographic_scope") or "").casefold(),
        None if currency else unknown_context,
    )


def _period_sort_key(record: dict) -> tuple:
    return (
        record.get("fiscal_year") or 0,
        record.get("period_end") or "",
        record.get("reporting_period") or "",
    )


def _source_ids(records: list[dict]) -> list[str]:
    return sorted(
        {
            record.get("source_id")
            for record in records
            if record.get("source_id")
        }
    )


def _matching_operands(
    records: list[dict],
    metric_names: tuple[str, ...],
    *,
    company_name: str | None,
    reporting_period: str,
) -> tuple[dict, ...] | None:
    candidates = []
    for metric_name in metric_names:
        matching = [
            record for record in records
            if record.get("metric_name") == metric_name
            and record.get("reporting_period") == reporting_period
            and (
                not company_name
                or (record.get("company_name") or "").casefold() == company_name.casefold()
            )
        ]
        if not matching:
            return None
        candidates.append(matching)
    for operands in product(*candidates):
        if all(
            _same_reporting_basis(
                operands[0],
                operand,
                compare_segment=False,
            )
            for operand in operands[1:]
        ):
            return operands
    return None


def _result_value(value, operands, calculation, *, unit=None) -> dict:
    return {
        "company_name": operands[0].get("company_name"),
        "reporting_period": operands[0].get("reporting_period"),
        "currency": operands[0].get("currency"),
        "value": str(value),
        "unit": unit or (
            "%" if calculation.endswith("margin") or calculation.endswith("_assets")
            else "ratio"
        ),
        "source_ids": _source_ids(list(operands)),
    }


def _run_operand_calculation(
    records: list[dict],
    calculation: str,
    *,
    company_name: str | None,
    reporting_period: str | None,
) -> dict:
    if calculation == "free_cash_flow_margin":
        operand_metrics = (
            "operating_cash_flow",
            "capital_expenditure",
            "total_revenue",
        )
    else:
        operand_metrics = _METRIC_OPERANDS[calculation]
    periods = sorted(
        {
            record.get("reporting_period")
            for record in records
            if record.get("metric_name") in operand_metrics
            and (not reporting_period or record.get("reporting_period") == reporting_period)
            and (
                not company_name
                or (record.get("company_name") or "").casefold() == company_name.casefold()
            )
        }
    )
    results = []
    warnings = []
    for period in periods:
        operands = _matching_operands(
            records,
            operand_metrics,
            company_name=company_name,
            reporting_period=period,
        )
        if operands is None:
            warnings.append(
                f"Missing compatible operands for {calculation} in {period}."
            )
            continue
        values = [_decimal(item.get("normalized_value")) for item in operands]
        if any(value is None for value in values):
            warnings.append(f"A value was missing for {calculation} in {period}.")
            continue
        if calculation == "free_cash_flow_margin":
            free_cash_flow = CALCULATION_REGISTRY["free_cash_flow"](*values[:2])
            value = (
                CALCULATION_REGISTRY["free_cash_flow_margin"](free_cash_flow, values[2])
                if free_cash_flow is not None
                else None
            )
        else:
            value = CALCULATION_REGISTRY[calculation](*values)
        if value is None:
            warnings.append(f"{calculation} was undefined for {period}.")
            continue
        unit = (
            "reported_unit"
            if calculation in {"working_capital", "net_debt", "free_cash_flow"}
            else "percentage_points"
            if calculation.endswith("_change")
            else None
        )
        results.append(_result_value(value, operands, calculation, unit=unit))
    if not results and not warnings:
        warnings.append("No compatible operands were available.")
    return {
        "calculation": calculation,
        "status": "available" if results else "insufficient_data",
        "result": results,
        "warnings": warnings,
    }


def _run_margin_change(
    records: list[dict],
    calculation: str,
    *,
    metric_name: str | None,
    company_name: str | None,
) -> dict:
    margin_calculation = {
        "gross_margin_change": "gross_profit_margin",
        "operating_margin_change": "operating_profit_margin",
        "net_margin_change": "net_profit_margin",
    }[calculation]
    margins = run_deterministic_analysis(
        records,
        margin_calculation,
        company_name=company_name,
    )
    grouped = defaultdict(list)
    for item in margins["result"] or []:
        grouped[(item.get("company_name"), item.get("currency"))].append(item)
    results = []
    warnings = list(margins["warnings"])
    for group in grouped.values():
        group.sort(key=lambda item: item.get("reporting_period") or "")
        for start, end in zip(group, group[1:]):
            value = _decimal(end.get("value")) - _decimal(start.get("value"))
            results.append(
                {
                    "company_name": end.get("company_name"),
                    "start_period": start.get("reporting_period"),
                    "end_period": end.get("reporting_period"),
                    "value": str(value),
                    "unit": "percentage_points",
                    "source_ids": sorted(set(start.get("source_ids", [])) | set(end.get("source_ids", []))),
                }
            )
    if not results and not warnings:
        warnings.append("At least two compatible reporting periods are required.")
    return {
        "calculation": calculation,
        "status": "available" if results else "insufficient_data",
        "result": results,
        "warnings": warnings,
    }


def _run_period_change(
    selected: list[dict],
    calculation: str,
) -> dict:
    groups = defaultdict(list)
    warnings = []
    for record in selected:
        if (
            not record.get("currency")
            and not (
                record.get("document_id") is not None
                and record.get("original_unit")
            )
        ):
            warnings.append(
                "A period comparison was skipped because currency or a common "
                "same-document unit basis was not established."
            )
            continue
        groups[_basis_group(record)].append(record)
    results = []
    for group in groups.values():
        group.sort(key=_period_sort_key)
        if calculation == "year_over_year_growth":
            if group[0].get("period_type") == "quarterly":
                pairs = [
                    (start, end)
                    for start in group
                    for end in group
                    if start.get("period_end")
                    and end.get("period_end")
                    and start.get("fiscal_year")
                    and end.get("fiscal_year") == start.get("fiscal_year") + 1
                    and start.get("period_end", "")[5:] == end.get("period_end", "")[5:]
                ]
            else:
                pairs = [
                    (start, end)
                    for start, end in zip(group, group[1:])
                    if start.get("fiscal_year")
                    and end.get("fiscal_year") == start.get("fiscal_year") + 1
                ]
        elif calculation == "quarter_over_quarter_growth":
            pairs = [
                (start, end)
                for start, end in zip(group, group[1:])
                if start.get("period_type") == "quarterly"
                and end.get("period_type") == "quarterly"
            ]
        elif calculation == "compound_annual_growth_rate":
            pairs = [(group[0], group[-1])] if len(group) >= 2 else []
        else:
            pairs = list(zip(group, group[1:]))
        for start, end in pairs:
            start_value = _decimal(start.get("normalized_value"))
            end_value = _decimal(end.get("normalized_value"))
            if start_value is None or end_value is None:
                continue
            if calculation == "absolute_change":
                value = CALCULATION_REGISTRY[calculation](start_value, end_value)
            elif calculation == "compound_annual_growth_rate":
                years = (end.get("fiscal_year") or 0) - (start.get("fiscal_year") or 0)
                value = CALCULATION_REGISTRY[calculation](start_value, end_value, years)
            else:
                value = CALCULATION_REGISTRY["percentage_change"](start_value, end_value)
            if value is None:
                reason = (
                    "the starting value is zero"
                    if start_value == 0
                    else "its starting value or duration is invalid"
                )
                warnings.append(
                    f"{calculation} was undefined from {start.get('reporting_period')} "
                    f"because {reason}."
                )
                continue
            results.append(
                {
                    "company_name": start.get("company_name"),
                    "metric_name": start.get("metric_name"),
                    "start_period": start.get("reporting_period"),
                    "end_period": end.get("reporting_period"),
                    "start_value": str(start_value),
                    "end_value": str(end_value),
                    "value": str(value),
                    "unit": (
                        start.get("currency") or "reported_unit"
                        if calculation == "absolute_change"
                        else "%"
                    ),
                    "source_ids": _source_ids([start, end]),
                }
            )
    if not results and not warnings:
        warnings.append("At least two compatible reporting periods are required.")
    return {
        "calculation": calculation,
        "status": "available" if results else "insufficient_data",
        "result": results,
        "warnings": warnings,
    }


def run_deterministic_analysis(
    records: list[dict],
    calculation: str,
    *,
    metric_name: str | None = None,
    company_name: str | None = None,
    reporting_period: str | None = None,
) -> dict:
    """Run an allowlisted calculation using only validated extracted records."""
    if calculation not in CALCULATION_REGISTRY and calculation != "historical_trend":
        raise ValueError(f"Unsupported calculation: {calculation}")
    selected = _select_records(
        records,
        metric_name=metric_name,
        company_name=company_name,
        reporting_period=reporting_period,
    )
    if not selected:
        return {
            "calculation": calculation,
            "status": "insufficient_data",
            "result": None,
            "warnings": ["No compatible financial records were available."],
        }

    if calculation in _METRIC_OPERANDS or calculation == "free_cash_flow_margin":
        return _run_operand_calculation(
            records,
            calculation,
            company_name=company_name,
            reporting_period=reporting_period,
        )

    if calculation in _MARGIN_TO_OPERANDS:
        return _run_margin_change(
            records,
            calculation,
            metric_name=metric_name,
            company_name=company_name,
        )

    if calculation == "segment_revenue_contribution":
        results = []
        warnings = []
        for segment in selected:
            if segment.get("metric_name") != "segment_revenue":
                continue
            total = next(
                (
                    record for record in records
                    if record.get("metric_name") == "total_revenue"
                    and _same_reporting_basis(
                        segment,
                        record,
                        compare_segment=False,
                    )
                ),
                None,
            )
            if total is None:
                warnings.append(
                    f"Total revenue is missing for {segment.get('reporting_period')}."
                )
                continue
            value = CALCULATION_REGISTRY[calculation](
                _decimal(segment.get("normalized_value")),
                _decimal(total.get("normalized_value")),
            )
            if value is not None:
                results.append(
                    {
                        "company_name": segment.get("company_name"),
                        "segment": segment.get("segment"),
                        "reporting_period": segment.get("reporting_period"),
                        "value": str(value),
                        "unit": "%",
                        "source_ids": _source_ids([segment, total]),
                    }
                )
        if not results and not warnings:
            warnings.append("No compatible segment revenue records were available.")
        return {
            "calculation": calculation,
            "status": "available" if results else "insufficient_data",
            "result": results,
            "warnings": warnings,
        }

    if calculation in {
        "absolute_change",
        "percentage_change",
        "year_over_year_growth",
        "quarter_over_quarter_growth",
        "compound_annual_growth_rate",
    }:
        return _run_period_change(selected, calculation)

    if calculation == "company_comparison":
        grouped = defaultdict(list)
        for record in selected:
            if not record.get("currency"):
                continue
            key = (
                record.get("metric_name"),
                record.get("reporting_period"),
                record.get("period_type"),
                record.get("currency"),
                (record.get("segment") or "").casefold(),
                (record.get("geographic_scope") or "").casefold(),
            )
            grouped[key].append(record)
        results = [
            {
                "metric_name": group[0].get("metric_name"),
                "reporting_period": group[0].get("reporting_period"),
                "currency": group[0].get("currency"),
                "companies": [
                    {
                        "company_name": record.get("company_name"),
                        "value": str(record.get("normalized_value")),
                        "source_id": record.get("source_id"),
                    }
                    for record in group
                ],
            }
            for group in grouped.values()
            if len({record.get("company_name") for record in group}) >= 2
        ]
        warnings = [] if results else [
            "At least two companies with the same metric, period and currency are required."
        ]
        return {
            "calculation": calculation,
            "status": "available" if results else "insufficient_data",
            "result": results,
            "warnings": warnings,
        }

    trend = [
        {
            "company_name": record.get("company_name"),
            "metric_name": record.get("metric_name"),
            "reporting_period": record.get("reporting_period"),
            "value": str(record.get("normalized_value")),
            "currency": record.get("currency"),
            "source_id": record.get("source_id"),
        }
        for record in sorted(selected, key=_period_sort_key)
    ]
    return {
        "calculation": "historical_trend",
        "status": "available" if trend else "insufficient_data",
        "result": trend,
        "warnings": [],
    }


def calculation_availability(records: list[dict]) -> list[dict]:
    """Describe which allowlisted calculations can run on a dataset snapshot."""
    available_metrics = {
        record.get("metric_name")
        for record in records
        if record.get("metric_name")
    }
    results = []
    for calculation, spec in CALCULATION_SPECS.items():
        operands = spec["operands"]
        missing_operands = (
            []
            if operands == ["selected_metric"]
            else [name for name in operands if name not in available_metrics]
        )
        try:
            calculated = run_deterministic_analysis(records, calculation)
        except ValueError:
            calculated = {
                "status": "insufficient_data",
                "result": None,
                "warnings": ["The calculation is not supported by this dataset."],
            }
        is_available = (
            calculated["status"] == "available"
            and not missing_operands
        )
        results.append(
            {
                "calculation": calculation,
                "label": calculation.replace("_", " ").title(),
                "available": is_available,
                "status": "available" if is_available else "insufficient_data",
                "required_operands": operands,
                "missing_operands": missing_operands,
                "period_requirement": spec["periods"],
                "description": spec["description"],
                "warnings": calculated.get("warnings", []),
            }
        )
    return results


def deterministic_insights(records: list[dict]) -> list[dict]:
    """Return a few evidence-linked observations without calling a model."""
    insights = []
    for metric_name in (
        "total_revenue",
        "net_income",
        "operating_cash_flow",
    ):
        comparison = run_deterministic_analysis(
            records,
            "year_over_year_growth",
            metric_name=metric_name,
        )
        for item in comparison.get("result") or []:
            insights.append(
                {
                    "kind": "year_over_year_change",
                    "text": (
                        f"{item['company_name']} {metric_name.replace('_', ' ')} "
                        f"changed {item['value']}% from {item['start_period']} "
                        f"to {item['end_period']}."
                    ),
                    "source_ids": item["source_ids"],
                    "metric_name": metric_name,
                    "start_period": item["start_period"],
                    "end_period": item["end_period"],
                    "value": item["value"],
                }
            )
    insights.sort(
        key=lambda item: (
            item["metric_name"] != "total_revenue",
            item["end_period"],
        ),
        reverse=True,
    )
    return insights[:5]
