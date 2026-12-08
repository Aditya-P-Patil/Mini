import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pydantic import ValidationError

from app.financial_intelligence.schemas import FinancialExtraction, FinancialRecord
from app.services.financial_context import resolve_currency
from app.services.financial_periods import parse_explicit_period


_METRIC_ALIASES = {
    "total_revenue": ("total revenue", "revenue", "net sales", "sales"),
    "gross_profit": ("gross profit",),
    "operating_income": ("operating income", "income from operations", "operating profit", "ebit"),
    "net_income": ("net income", "net profit"),
    "cost_of_revenue": ("cost of revenue", "cost of sales", "cost of goods sold"),
    "operating_expenses": ("operating expenses", "total operating expenses"),
    "total_assets": ("total assets",),
    "total_liabilities": ("total liabilities",),
    "current_assets": ("current assets",),
    "current_liabilities": ("current liabilities",),
    "cash_and_equivalents": ("cash and cash equivalents", "cash equivalents"),
    "short_term_investments": ("short-term investments", "short term investments"),
    "accounts_receivable": ("accounts receivable",),
    "inventory": ("inventory",),
    "interest_expense": ("interest expense",),
    "shareholders_equity": ("shareholders' equity", "shareholders’ equity", "total equity", "stockholders' equity"),
    "operating_cash_flow": ("operating cash flow", "cash provided by operating activities", "net cash from operating activities"),
    "investing_cash_flow": ("investing cash flow", "cash used in investing activities", "net cash from investing activities"),
    "financing_cash_flow": ("financing cash flow", "cash provided by financing activities", "net cash from financing activities"),
    "capital_expenditure": ("capital expenditure", "capital expenditures", "capital spending", "purchases of property"),
    "total_debt": ("total debt", "long-term debt and current portion", "total borrowings"),
    "segment_revenue": ("segment revenue", "revenue"),
}
_SCALE_WORDS = {
    "thousand": Decimal("1000"),
    "million": Decimal("1000000"),
    "billion": Decimal("1000000000"),
}
_CURRENCY_MARKERS = {
    "USD": (r"\bUSD\b", r"\bU\.?S\.? dollars?\b"),
    "EUR": (r"\bEUR\b", r"\beuros?\b"),
    "GBP": (r"\bGBP\b", r"\bBritish pounds?\b"),
    "JPY": (r"\bJPY\b", r"\bJapanese yen\b"),
    "CAD": (r"\bCAD\b", r"\bCanadian dollars?\b"),
    "AUD": (r"\bAUD\b", r"\bAustralian dollars?\b"),
}


def _normalized_text(value: str) -> str:
    return " ".join(value.casefold().split())


def _evidence_matches_source(evidence: str, source_text: str) -> bool:
    normalized_evidence = _normalized_text(evidence)
    normalized_source = _normalized_text(source_text)
    if normalized_evidence in normalized_source:
        return True
    segments = [
        _normalized_text(segment)
        for segment in re.split(r"\.{3,}|…", evidence)
        if segment.strip()
    ]
    if len(segments) < 2 or any(len(segment) < 12 for segment in segments):
        return False
    cursor = 0
    for segment in segments:
        position = normalized_source.find(segment, cursor)
        if position < 0:
            return False
        cursor = position + len(segment)
    return True


def _canonical_metric(metric_name: str, original_label: str, segment: str | None) -> str:
    normalized = _normalized_text(metric_name.replace("_", " "))
    label = _normalized_text(original_label)
    if segment and "revenue" in label:
        return "segment_revenue"
    for canonical, aliases in _METRIC_ALIASES.items():
        if normalized == canonical.replace("_", " ") or any(
            alias in label or alias in normalized for alias in aliases
        ):
            return canonical
    slug = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    return slug or "other"


def _parse_reported_value(value: str) -> Decimal:
    cleaned = value.strip().replace("−", "-").replace("\u00a0", " ")
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")
    cleaned = re.sub(r"[$€£¥]", "", cleaned)
    cleaned = re.sub(
        r"\b(?:USD|EUR|GBP|JPY|CAD|AUD|CHF|CNY|INR)\b",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = cleaned.replace("%", "").replace(" ", "").strip()
    comma_positions = [index for index, character in enumerate(cleaned) if character == ","]
    dot_positions = [index for index, character in enumerate(cleaned) if character == "."]
    if comma_positions and dot_positions:
        decimal_separator = "," if comma_positions[-1] > dot_positions[-1] else "."
        grouping_separator = "." if decimal_separator == "," else ","
        cleaned = cleaned.replace(grouping_separator, "")
        if decimal_separator == ",":
            cleaned = cleaned.replace(",", ".")
    elif comma_positions:
        groups = cleaned.split(",")
        if len(groups) > 1 and len(groups[-1]) in {1, 2}:
            cleaned = "".join(groups[:-1]) + "." + groups[-1]
        elif len(groups) > 1 and all(len(group) == 3 for group in groups[1:]):
            cleaned = "".join(groups)
        else:
            raise ValueError(f"Ambiguous financial value: {value}")
    elif len(dot_positions) > 1:
        groups = cleaned.split(".")
        if all(len(group) == 3 for group in groups[1:]):
            cleaned = "".join(groups)
        else:
            cleaned = "".join(groups[:-1]) + "." + groups[-1]
    try:
        number = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid financial value: {value}") from exc
    if not number.is_finite():
        raise ValueError("Financial values must be finite.")
    return -number if negative else number


def _value_supported(value: str, text: str) -> bool:
    try:
        target = _parse_reported_value(value)
    except ValueError:
        return False
    candidates = re.findall(
        r"(?<![A-Za-z])\(?-?\s*[$€£¥]?\d[\d.,\s]*%?\)?",
        text,
    )
    for candidate in candidates:
        try:
            if _parse_reported_value(candidate) == target:
                return True
        except ValueError:
            continue
    return False


def _currency_supported(currency: str | None, text: str) -> str | None:
    if not currency:
        for code, patterns in _CURRENCY_MARKERS.items():
            if any(re.search(pattern, text, flags=re.I) for pattern in patterns):
                return code
        return None
    code = currency.strip().upper()
    if code not in _CURRENCY_MARKERS and code not in {"CHF", "CNY", "INR"}:
        return None
    if code in _CURRENCY_MARKERS:
        patterns = _CURRENCY_MARKERS[code]
    else:
        patterns = {
            "CHF": (r"\bCHF\b", r"\bSwiss francs?\b"),
            "CNY": (r"\bCNY\b", r"\bChinese yuan\b|\brenminbi\b"),
            "INR": (r"\bINR\b", r"\bIndian rupees?\b"),
        }[code]
    if not any(re.search(pattern, text, flags=re.I) for pattern in patterns):
        return None
    return code


def _scale_supported(unit: str | None, evidence: str, source_text: str) -> Decimal:
    if not unit:
        return Decimal("1")
    normalized_unit = unit.casefold()
    expanded_scale_words = {
        **_SCALE_WORDS,
        "lakh": Decimal("100000"),
        "crore": Decimal("10000000"),
        "trillion": Decimal("1000000000000"),
    }
    for word, multiplier in expanded_scale_words.items():
        scale_pattern = rf"\b{word}s?\b"
        if re.search(scale_pattern, normalized_unit):
            if re.search(scale_pattern, evidence, flags=re.I) or re.search(
                scale_pattern, source_text, flags=re.I
            ):
                return multiplier
            raise ValueError(f"Reported scale '{word}' is not supported by its source.")
    return Decimal("1")


def validate_extraction(
    extraction: FinancialExtraction,
    sources: list[dict],
    question: str,
    contextual_sources: list[dict] | None = None,
) -> tuple[list[FinancialRecord], list[str]]:
    """Validate extracted facts against actual retrieved evidence and provenance."""
    source_by_id = {source["source_id"]: source for source in sources}
    valid_records: list[FinancialRecord] = []
    warnings: list[str] = []
    for index, fact in enumerate(extraction.facts, start=1):
        source = source_by_id.get(fact.source_id)
        if source is None:
            warnings.append(f"Fact {index} was excluded: source ID was not retrieved.")
            continue
        excerpt = _normalized_text(fact.supporting_evidence)
        source_text = source.get("text", "")
        passage = _normalized_text(source_text)
        if len(excerpt) < 20 or not _evidence_matches_source(
            fact.supporting_evidence,
            source.get("text", ""),
        ):
            warnings.append(f"Fact {index} was excluded: evidence excerpt does not match the cited passage.")
            continue
        if not (
            _value_supported(fact.reported_value, fact.supporting_evidence)
            or _value_supported(fact.reported_value, source_text)
        ):
            warnings.append(f"Fact {index} was excluded: reported value is absent from its evidence.")
            continue
        if fact.fiscal_year and not re.search(
            rf"\b{fact.fiscal_year}\b",
            f"{fact.supporting_evidence} {source_text}",
        ):
            warnings.append(f"Fact {index} was excluded: fiscal year is absent from its evidence.")
            continue
        original_label = _normalized_text(fact.original_metric_label)
        if not original_label or (
            original_label not in excerpt and original_label not in passage
        ):
            warnings.append(f"Fact {index} was excluded: metric label is absent from its evidence.")
            continue
        reporting_period = _normalized_text(fact.reporting_period)
        if fact.fiscal_year:
            period_supported = re.search(
                rf"\b{fact.fiscal_year}\b",
                f"{fact.supporting_evidence} {source_text}",
            )
        else:
            period_supported = reporting_period in excerpt or reporting_period in passage
        if not period_supported:
            warnings.append(f"Fact {index} was excluded: reporting period is absent from its evidence.")
            continue
        quarter = re.search(r"\bQ([1-4])\b", fact.reporting_period, re.I)
        if quarter:
            quarter_names = {
                "1": "first",
                "2": "second",
                "3": "third",
                "4": "fourth",
            }
            quarter_number = quarter.group(1)
            quarter_supported = re.search(
                rf"\b(?:Q{quarter_number}|{quarter_names[quarter_number]} quarter)\b",
                f"{fact.supporting_evidence} {source_text}",
                re.I,
            )
            if not quarter_supported:
                warnings.append(f"Fact {index} was excluded: quarter is absent from its evidence.")
                continue
        if fact.segment and _normalized_text(fact.segment) not in excerpt and _normalized_text(
            fact.segment
        ) not in passage:
            warnings.append(f"Fact {index} was excluded: segment is absent from its evidence.")
            continue
        if fact.geographic_scope and _normalized_text(
            fact.geographic_scope
        ) not in excerpt and _normalized_text(fact.geographic_scope) not in passage:
            warnings.append(f"Fact {index} was excluded: geographic scope is absent from its evidence.")
            continue
        if fact.company_name.casefold() not in question.casefold() and (
            fact.company_name.casefold() not in passage
        ):
            warnings.append(f"Fact {index} was excluded: company is not supported by the question or passage.")
            continue
        try:
            scale = _scale_supported(
                fact.original_unit,
                fact.supporting_evidence,
                source.get("text", ""),
            )
            reported_value = _parse_reported_value(fact.reported_value)
        except ValueError as exc:
            warnings.append(f"Fact {index} was excluded: {exc}")
            continue
        direct_currency_text = f"{fact.supporting_evidence} {source_text}"
        currency = _currency_supported(fact.currency, direct_currency_text)
        currency_method = "source_explicit" if currency else None
        currency_evidence = []
        if currency is None:
            contextual_currency, currency_method, currency_evidence = resolve_currency(
                direct_currency_text,
                contextual_sources or [],
            )
            currency = (
                contextual_currency
                if not fact.currency or contextual_currency == fact.currency.upper()
                else None
            )
        if fact.currency and currency is None:
            warnings.append(
                f"Fact {index} currency was omitted because it is not supported by its evidence."
            )
        if fact.period_type == "annual" and fact.fiscal_year is None:
            warnings.append(f"Fact {index} was excluded: annual fact has no evidenced fiscal year.")
            continue
        period_details = parse_explicit_period(
            fact.reporting_period,
            f"{fact.supporting_evidence} {source_text}",
        )
        if fact.period_end and period_details["period_end"] != fact.period_end:
            warnings.append(
                f"Fact {index} period end was omitted because its ISO date is not supported."
            )
        period_end = period_details["period_end"] or (
            fact.period_end if fact.period_end and fact.period_end in source_text else None
        )
        period_start = period_details["period_start"] or (
            fact.period_start if fact.period_start and fact.period_start in source_text else None
        )
        if fact.ticker and not re.search(
            rf"\b{re.escape(fact.ticker)}\b",
            f"{passage} {question}",
            re.I,
        ):
            fact.ticker = None
        metric_name = _canonical_metric(
            fact.metric_name,
            fact.original_metric_label,
            fact.segment,
        )
        try:
            record = FinancialRecord(
                company_name=fact.company_name.strip(),
                ticker=fact.ticker,
                metric_name=metric_name,
                original_metric_label=fact.original_metric_label.strip(),
                reporting_period=fact.reporting_period.strip(),
                fiscal_year=fact.fiscal_year,
                period_type=(
                    period_details["period_type"]
                    if period_details["period_type"] != "other"
                    else fact.period_type
                ),
                period_start=period_start,
                period_end=period_end,
                period_duration_months=period_details["period_duration_months"],
                reported_value=fact.reported_value.strip(),
                normalized_value=reported_value * scale,
                currency=currency,
                currency_resolution_method=currency_method,
                currency_evidence=currency_evidence,
                original_unit=fact.original_unit,
                scale=scale,
                segment=fact.segment,
                geographic_scope=fact.geographic_scope,
                document_id=source["document_id"],
                chunk_id=source["chunk_id"],
                page_number=source["page_number"],
                source_id=source["source_id"],
                supporting_evidence=fact.supporting_evidence.strip(),
            )
        except ValidationError as exc:
            warnings.append(f"Fact {index} was excluded: invalid structured record ({exc}).")
            continue
        valid_records.append(record)

    conflict_keys: dict[tuple, set[Decimal]] = defaultdict(set)
    for record in valid_records:
        key = (
            record.company_name.casefold(),
            record.metric_name,
            record.reporting_period,
            record.period_type,
            (record.currency or "").upper(),
            (record.segment or "").casefold(),
            (record.geographic_scope or "").casefold(),
        )
        conflict_keys[key].add(record.normalized_value)
    conflicting = {key for key, values in conflict_keys.items() if len(values) > 1}
    if conflicting:
        warnings.append(
            f"{len(conflicting)} conflicting financial record group(s) were excluded from calculations."
        )

    deduplicated: dict[tuple, FinancialRecord] = {}
    for record in valid_records:
        key = (
            record.company_name.casefold(),
            record.metric_name,
            record.reporting_period,
            record.period_type,
            (record.currency or "").upper(),
            (record.segment or "").casefold(),
            (record.geographic_scope or "").casefold(),
        )
        if key in conflicting:
            continue
        deduplicated.setdefault(key + (record.normalized_value,), record)

    return list(deduplicated.values()), warnings
