import re
from decimal import Decimal, InvalidOperation

from app.financial_intelligence.schemas import FinancialRecord
from app.services.financial_context import resolve_currency
from app.services.financial_periods import (
    parse_period_columns,
    parse_statement_scale,
)


_ROW_METRICS = {
    "cash and cash equivalents": ("cash_and_equivalents", None),
    "cash and equivalents": ("cash_and_equivalents", None),
    "short term investments": ("short_term_investments", None),
    "accounts receivable net": ("accounts_receivable", None),
    "accounts receivable": ("accounts_receivable", None),
    "inventory": ("inventory", None),
    "total revenue": ("total_revenue", None),
    "total revenues": ("total_revenue", None),
    "net sales": ("total_revenue", None),
    "total automotive revenues": ("segment_revenue", "Automotive"),
    "energy generation and storage": ("segment_revenue", "Energy generation and storage"),
    "services and other": ("segment_revenue", "Services and other"),
    "gross profit": ("gross_profit", None),
    "total cost of revenues": ("cost_of_revenue", None),
    "total cost of revenue": ("cost_of_revenue", None),
    "total operating expenses": ("operating_expenses", None),
    "income from operations": ("operating_income", None),
    "operating income": ("operating_income", None),
    "interest expense": ("interest_expense", None),
    "net income": ("net_income", None),
    "total liabilities and equity": ("total_liabilities_and_equity", None),
    "total assets": ("total_assets", None),
    "total current assets": ("current_assets", None),
    "total current liabilities": ("current_liabilities", None),
    "total liabilities": ("total_liabilities", None),
    "total stockholders' equity": ("shareholders_equity", None),
    "total stockholders’ equity": ("shareholders_equity", None),
    "total stockholders equity": ("shareholders_equity", None),
    "total shareholders' equity": ("shareholders_equity", None),
    "shareholders' equity": ("shareholders_equity", None),
    "net cash provided by operating activities": ("operating_cash_flow", None),
    "net cash used in operating activities": ("operating_cash_flow", None),
    "net cash provided by investing activities": ("investing_cash_flow", None),
    "net cash used in investing activities": ("investing_cash_flow", None),
    "net cash provided by financing activities": ("financing_cash_flow", None),
    "net cash used in financing activities": ("financing_cash_flow", None),
    "purchases of property and equipment excluding finance leases, net of sales": ("capital_expenditure", None),
}
_NUMBER_PATTERN = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?")
_STATEMENT_PATTERN = re.compile(
    r"\b(?:consolidated\s+)?(?:statements?\s+of\s+(?:operations|income|comprehensive income|cash flows)|balance sheets?)\b",
    re.I,
)
_NON_FINANCIAL_LABELS = {
    "tesla, inc.",
    "revenues",
    "revenue",
    "assets",
    "liabilities",
    "equity",
    "operating expenses",
    "cost of revenues",
    "cash flows from operating activities",
    "cash flows from investing activities",
    "cash flows from financing activities",
}


def _clean_label(line: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9'’]+", " ", line.casefold()).split())


def _number_line(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped or stripped in {"$", "€", "£", "¥"}:
        return []
    matches = list(_NUMBER_PATTERN.finditer(stripped.replace("−", "-")))
    if not matches:
        return None
    remainder = _NUMBER_PATTERN.sub("", stripped.replace("−", "-"))
    remainder = re.sub(r"[$€£¥\s,.;:]", "", remainder)
    if remainder:
        return None
    return [match.group(0) for match in matches]


def _statement_type(page_text: str) -> str | None:
    match = _STATEMENT_PATTERN.search(" ".join(page_text.splitlines()[:6]))
    if not match:
        return None
    label = match.group(0).casefold()
    if "balance sheet" in label:
        return "balance_sheet"
    if "cash flow" in label:
        return "cash_flow"
    if "comprehensive" in label:
        return "comprehensive_income"
    return "income_statement"


def _row_values(lines: list[str], start: int, expected_count: int) -> list[str]:
    values = []
    for line in lines[start + 1: start + 16]:
        label = _clean_label(line)
        if label in _ROW_METRICS or label in _NON_FINANCIAL_LABELS:
            break
        numbers = _number_line(line)
        if numbers is None:
            break
        values.extend(numbers)
        if len(values) >= expected_count:
            return values[:expected_count]
    return values


def extract_statement_records(
    sources: list[dict],
    *,
    context_pages: list[dict] | None = None,
) -> tuple[list[FinancialRecord], list[str]]:
    """Extract facts from clearly labeled statement tables in stored page text."""
    records: list[FinancialRecord] = []
    warnings: list[str] = []
    contextual_pages = context_pages or []
    for source in sources:
        page_text = source.get("text", "")
        statement_type = _statement_type(page_text)
        periods, period_header = parse_period_columns(page_text)
        if not statement_type or not periods:
            continue
        scale_label, scale_value = parse_statement_scale(page_text)
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        company_name = lines[0] if lines else ""
        if not company_name or len(company_name) > 160:
            warnings.append(
                f"Page {source.get('page_number')} was skipped: company heading was not identifiable."
            )
            continue

        for index, line in enumerate(lines):
            label = _clean_label(line)
            metric = _ROW_METRICS.get(label)
            if metric is None or label in _NON_FINANCIAL_LABELS:
                continue
            metric_name, segment = metric
            values = _row_values(lines, index, len(periods))
            if len(values) != len(periods):
                continue
            currency, currency_method, currency_evidence = resolve_currency(
                f"{line} {' '.join(lines[index + 1:index + 1 + len(periods) * 2])}",
                contextual_pages,
            )
            row_excerpt = " ".join(
                [line, *lines[index + 1:index + 1 + len(periods) * 2]]
            )[:800]
            original_unit = (
                f"{currency} {scale_label}".strip()
                if currency and scale_label
                else scale_label
            )
            for value, period in zip(values, periods):
                try:
                    numeric = Decimal(
                        value.replace(",", "").replace("(", "-").replace(")", "")
                    )
                except InvalidOperation:
                    continue
                source_id = source["source_id"]
                evidence_references = [
                    {
                        "source_id": source_id,
                        "document_id": source["document_id"],
                        "chunk_id": source["chunk_id"],
                        "filename": source.get("filename"),
                        "page_number": source["page_number"],
                        "row_excerpt": row_excerpt,
                        "period_header": period_header or period["period_header"],
                    }
                ]
                records.append(
                    FinancialRecord(
                        company_name=company_name,
                        ticker=None,
                        metric_name=metric_name,
                        original_metric_label=line,
                        reporting_period=period["reporting_period"],
                        fiscal_year=period["fiscal_year"],
                        fiscal_quarter=period["fiscal_quarter"],
                        period_type=period["period_type"],
                        period_start=period["period_start"],
                        period_end=period["period_end"],
                        period_duration_months=period["period_duration_months"],
                        reported_value=value,
                        normalized_value=numeric * Decimal(scale_value),
                        currency=currency,
                        currency_resolution_method=currency_method,
                        currency_evidence=currency_evidence,
                        original_unit=original_unit,
                        scale=Decimal(scale_value),
                        segment=segment,
                        geographic_scope=None,
                        statement_type=statement_type,
                        record_role="supplementary",
                        document_id=source["document_id"],
                        chunk_id=source["chunk_id"],
                        page_number=source["page_number"],
                        source_id=source_id,
                        supporting_evidence=row_excerpt,
                        evidence_references=evidence_references,
                    )
                )
    grouped = {}
    values_by_group = {}
    for record in records:
        key = (
            record.company_name.casefold(),
            record.metric_name,
            record.reporting_period,
            record.period_type,
            (record.currency or "").upper(),
            (record.segment or "").casefold(),
            (record.geographic_scope or "").casefold(),
        )
        values_by_group.setdefault(key, set()).add(record.normalized_value)
        if key not in grouped:
            grouped[key] = record
            continue
        existing = grouped[key]
        known = {
            repr(reference)
            for reference in existing.evidence_references
        }
        existing.evidence_references.extend(
            reference
            for reference in record.evidence_references
            if repr(reference) not in known
        )
    conflicts = {
        key for key, values in values_by_group.items()
        if len(values) > 1
    }
    if conflicts:
        warnings.append(
            f"{len(conflicts)} conflicting table fact group(s) were excluded."
        )
    return [
        record for key, record in grouped.items()
        if key not in conflicts
    ], warnings
