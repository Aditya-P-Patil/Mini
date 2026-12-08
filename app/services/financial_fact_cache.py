import hashlib
import json
import re
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.financial_intelligence.schemas import FinancialRecord
from app.models import Document, DocumentChunk, DocumentPage, FinancialFact


EXTRACTION_VERSION = "2"
_STATEMENT_TERMS = (
    "%statement of operations%",
    "%statement of income%",
    "%comprehensive income%",
    "%balance sheet%",
    "%cash flow%",
    "%income statement%",
)
_CURRENCY_TERMS = (
    "%u.s. dollar%",
    "%u.s. dollars%",
    "%united states dollar%",
    "%usd%",
    "%reporting currency%",
    "%presentation currency%",
)
_CURRENCY_EVIDENCE_PATTERN = re.compile(
    r"\b(?:reported|presented|expressed|measured|denominated)\s+in\s+"
    r"(?:the\s+)?(?:U\.?S\.?\s+dollars?|euros?|British pounds?)\b|"
    r"\b(?:reporting|presentation) currency\b",
    re.I,
)


def _document_version(document: Document) -> str:
    value = "|".join(
        (
            str(document.id),
            document.filename,
            str(document.page_count),
            document.uploaded_at.isoformat() if document.uploaded_at else "",
        )
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _stable_reference(reference: dict) -> dict:
    return {
        key: reference[key]
        for key in (
            "document_id",
            "chunk_id",
            "filename",
            "page_number",
            "row_excerpt",
            "period_header",
            "supporting_evidence",
        )
        if key in reference
    }


def _fact_fingerprint(record: FinancialRecord) -> str:
    values = {
        "company_name": record.company_name.casefold(),
        "metric_name": record.metric_name,
        "reporting_period": record.reporting_period,
        "period_type": record.period_type,
        "normalized_value": str(record.normalized_value),
        "currency": record.currency,
        "original_unit": record.original_unit,
        "segment": (record.segment or "").casefold(),
        "geographic_scope": (record.geographic_scope or "").casefold(),
    }
    return hashlib.sha256(
        json.dumps(values, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def save_financial_facts(
    db: Session,
    records: list[FinancialRecord],
    sources: list[dict],
) -> int:
    """Persist validated facts without committing the caller's transaction."""
    source_by_id = {source["source_id"]: source for source in sources}
    saved = 0
    for record in records:
        document = db.get(Document, record.document_id)
        if document is None:
            continue
        references = [
            _stable_reference(reference)
            for reference in record.evidence_references
        ]
        if not references:
            source = source_by_id.get(record.source_id, {})
            references = [
                _stable_reference(
                    {
                        "document_id": record.document_id,
                        "chunk_id": record.chunk_id,
                        "filename": source.get("filename"),
                        "page_number": record.page_number,
                        "supporting_evidence": record.supporting_evidence,
                    }
                )
            ]

        fingerprint = _fact_fingerprint(record)
        existing = db.scalar(
            select(FinancialFact).where(
                FinancialFact.document_id == record.document_id,
                FinancialFact.fact_fingerprint == fingerprint,
            )
        )
        if existing is not None:
            known = {
                json.dumps(item, sort_keys=True, separators=(",", ":"))
                for item in existing.evidence_references
            }
            existing.evidence_references = [
                *existing.evidence_references,
                *(
                    reference
                    for reference in references
                    if json.dumps(reference, sort_keys=True, separators=(",", ":"))
                    not in known
                ),
            ]
            continue

        db.add(
            FinancialFact(
                document_id=record.document_id,
                fact_fingerprint=fingerprint,
                document_version=_document_version(document),
                extraction_version=EXTRACTION_VERSION,
                company_name=record.company_name,
                ticker=record.ticker,
                metric_name=record.metric_name,
                original_metric_label=record.original_metric_label,
                reporting_period=record.reporting_period,
                fiscal_year=record.fiscal_year,
                fiscal_quarter=record.fiscal_quarter,
                period_type=record.period_type,
                period_start=record.period_start,
                period_end=record.period_end,
                period_duration_months=record.period_duration_months,
                reported_value=record.reported_value,
                normalized_value=record.normalized_value,
                currency=record.currency,
                currency_resolution_method=record.currency_resolution_method,
                currency_evidence=record.currency_evidence,
                original_unit=record.original_unit,
                scale=record.scale,
                segment=record.segment,
                geographic_scope=record.geographic_scope,
                statement_type=record.statement_type,
                record_role=record.record_role,
                supporting_evidence=record.supporting_evidence,
                evidence_references=references,
            )
        )
        saved += 1
    db.flush()
    return saved


def load_financial_context_pages(
    db: Session,
    document_ids: list[int],
    *,
    limit: int = 100,
) -> tuple[list[dict], list[dict]]:
    """Load bounded statement and currency context from already stored pages."""
    document_ids = list(dict.fromkeys(document_ids))[:8]
    if not document_ids:
        return [], []

    statement_filter = or_(
        *(DocumentPage.text.ilike(term) for term in _STATEMENT_TERMS)
    )
    currency_filter = or_(
        *(DocumentPage.text.ilike(term) for term in _CURRENCY_TERMS)
    )
    statement_rows = db.execute(
        select(DocumentPage, Document.filename)
        .join(Document, Document.id == DocumentPage.document_id)
        .where(
            DocumentPage.document_id.in_(document_ids),
            statement_filter,
        )
        .order_by(DocumentPage.document_id, DocumentPage.page_number)
        .limit(limit)
    ).all()
    currency_rows = db.execute(
        select(DocumentPage, Document.filename)
        .join(Document, Document.id == DocumentPage.document_id)
        .where(
            DocumentPage.document_id.in_(document_ids),
            currency_filter,
        )
        .order_by(DocumentPage.document_id, DocumentPage.page_number)
        .limit(limit)
    ).all()

    def page_payload(row) -> dict:
        page, filename = row
        return {
            "document_id": page.document_id,
            "filename": filename,
            "page_number": page.page_number,
            "text": page.text,
        }

    statement_pages = [page_payload(row) for row in statement_rows]
    currency_pages = [
        page_payload(row)
        for row in currency_rows
        if _CURRENCY_EVIDENCE_PATTERN.search(row[0].text)
    ]
    return statement_pages, currency_pages


def _page_source(
    db: Session,
    page: dict,
    source_ids: dict[tuple[int, int, int], str],
) -> tuple[dict | None, str | None]:
    chunk = db.scalar(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == page["document_id"],
            DocumentChunk.page_number == page["page_number"],
        )
        .order_by(DocumentChunk.chunk_index)
        .limit(1)
    )
    if chunk is None:
        return None, None
    key = (page["document_id"], page["page_number"], chunk.id)
    source_id = source_ids.setdefault(key, f"S{len(source_ids) + 1}")
    return (
        {
            "source_id": source_id,
            "chunk_id": chunk.id,
            "document_id": page["document_id"],
            "filename": page["filename"],
            "page_number": page["page_number"],
            "chunk_index": chunk.chunk_index,
            "text": page["text"],
            "similarity_score": 0.0,
            "context_only": True,
        },
        source_id,
    )


def load_cached_financial_facts(
    db: Session,
    *,
    document_ids: list[int] | None = None,
    company_names: list[str] | None = None,
    limit: int = 2000,
) -> tuple[list[FinancialRecord], list[dict]]:
    """Return current-version cached facts with request-local citation IDs."""
    statement = (
        select(FinancialFact, Document)
        .join(Document, Document.id == FinancialFact.document_id)
        .where(FinancialFact.extraction_version == EXTRACTION_VERSION)
        .order_by(FinancialFact.document_id, FinancialFact.id)
        .limit(limit)
    )
    if document_ids is not None:
        if not document_ids:
            return [], []
        statement = statement.where(FinancialFact.document_id.in_(document_ids))
    if company_names:
        company_terms = [
            FinancialFact.company_name.ilike(f"%{name.strip()}%")
            for name in company_names
            if name.strip()
        ]
        if company_terms:
            statement = statement.where(or_(*company_terms))

    rows = db.execute(statement).all()
    records = []
    sources: list[dict] = []
    source_ids: dict[tuple[int, int, int], str] = {}
    source_by_key: dict[tuple[int, int, int], dict] = {}
    for fact, document in rows:
        if fact.document_version != _document_version(document):
            continue
        references = fact.evidence_references or [
            {
                "document_id": fact.document_id,
                "page_number": 1,
                "row_excerpt": fact.supporting_evidence,
            }
        ]
        primary_reference = None
        record_evidence_references = []
        for reference in references:
            page_number = reference.get("page_number")
            chunk_id = reference.get("chunk_id")
            if page_number is None or chunk_id is None:
                continue
            key = (fact.document_id, page_number, chunk_id)
            source = source_by_key.get(key)
            if source is None:
                chunk = db.get(DocumentChunk, chunk_id)
                if chunk is None:
                    continue
                source_id = source_ids.setdefault(key, f"S{len(source_ids) + 1}")
                text = "\n".join(
                    part
                    for part in (
                        reference.get("period_header"),
                        reference.get("row_excerpt"),
                        reference.get("supporting_evidence"),
                    )
                    if part
                )
                source = {
                    "source_id": source_id,
                    "chunk_id": chunk.id,
                    "document_id": fact.document_id,
                    "filename": reference.get("filename") or document.filename,
                    "page_number": page_number,
                    "chunk_index": chunk.chunk_index,
                    "text": text or fact.supporting_evidence,
                    "similarity_score": 0.0,
                    "context_only": True,
                }
                source_by_key[key] = source
                sources.append(source)
            record_evidence_references.append(
                {**reference, "source_id": source["source_id"]}
            )
            if primary_reference is None:
                primary_reference = (reference, source)
        if primary_reference is None:
            continue
        reference, source = primary_reference
        currency_evidence = []
        for item in fact.currency_evidence or []:
            context_reference = dict(item)
            context_document_id = context_reference.get("document_id", fact.document_id)
            context_page_number = context_reference.get("page_number")
            if context_page_number is not None:
                context_page = db.scalar(
                    select(DocumentPage).where(
                        DocumentPage.document_id == context_document_id,
                        DocumentPage.page_number == context_page_number,
                    )
                )
                context_chunk = db.scalar(
                    select(DocumentChunk)
                    .where(
                        DocumentChunk.document_id == context_document_id,
                        DocumentChunk.page_number == context_page_number,
                    )
                    .order_by(DocumentChunk.chunk_index)
                    .limit(1)
                )
                if context_page is not None and context_chunk is not None:
                    context_key = (
                        context_document_id,
                        context_page_number,
                        context_chunk.id,
                    )
                    context_source = source_by_key.get(context_key)
                    if context_source is None:
                        source_id = source_ids.setdefault(
                            context_key,
                            f"S{len(source_ids) + 1}",
                        )
                        context_source = {
                            "source_id": source_id,
                            "chunk_id": context_chunk.id,
                            "document_id": context_document_id,
                            "filename": document.filename,
                            "page_number": context_page_number,
                            "chunk_index": context_chunk.chunk_index,
                            "text": context_reference.get("text") or context_page.text,
                            "similarity_score": 0.0,
                            "context_only": True,
                        }
                        source_by_key[context_key] = context_source
                        sources.append(context_source)
                    context_reference["source_id"] = context_source["source_id"]
            currency_evidence.append(context_reference)
        records.append(
            FinancialRecord(
                company_name=fact.company_name,
                ticker=fact.ticker,
                metric_name=fact.metric_name,
                original_metric_label=fact.original_metric_label,
                reporting_period=fact.reporting_period,
                fiscal_year=fact.fiscal_year,
                fiscal_quarter=fact.fiscal_quarter,
                period_type=fact.period_type,
                period_start=fact.period_start,
                period_end=fact.period_end,
                period_duration_months=fact.period_duration_months,
                reported_value=fact.reported_value,
                normalized_value=Decimal(str(fact.normalized_value)),
                currency=fact.currency,
                currency_resolution_method=fact.currency_resolution_method,
                currency_evidence=currency_evidence,
                original_unit=fact.original_unit,
                scale=Decimal(str(fact.scale)),
                segment=fact.segment,
                geographic_scope=fact.geographic_scope,
                statement_type=fact.statement_type,
                record_role=fact.record_role,
                document_id=fact.document_id,
                chunk_id=source["chunk_id"],
                page_number=source["page_number"],
                source_id=source["source_id"],
                supporting_evidence=(
                    reference.get("row_excerpt")
                    or reference.get("supporting_evidence")
                    or fact.supporting_evidence
                ),
                evidence_references=record_evidence_references,
            )
        )
    return records, sources


def cached_facts_match_question(
    question: str,
    records: list[FinancialRecord],
    *,
    requested_metrics: list[str],
    requested_periods: list[str],
    document_ids: list[int] | None,
) -> bool:
    if not records:
        return False
    if document_ids is not None and not any(
        record.document_id in document_ids for record in records
    ):
        return False
    query = question.casefold()
    normalize_company = lambda value: re.sub(
        r"\b(?:incorporated|corporation|company|limited|inc|corp|co|ltd)\b",
        "",
        value.casefold(),
    ).replace(",", "").strip()
    matching_company = any(
        normalize_company(record.company_name) in normalize_company(query)
        for record in records
    )
    unique_companies = {
        normalize_company(record.company_name)
        for record in records
    }
    if not matching_company and not (document_ids and len(unique_companies) == 1):
        return False
    if requested_metrics:
        available_metrics = {record.metric_name for record in records}
        if not available_metrics.intersection(requested_metrics):
            return False
    if requested_periods:
        periods = " ".join(
            [
                *(record.reporting_period for record in records),
                *(str(record.fiscal_year) for record in records if record.fiscal_year),
            ]
        ).casefold()
        for requested_period in requested_periods:
            year_match = re.search(r"\b(?:fy\s*)?(20\d{2})\b", requested_period, re.I)
            if year_match and year_match.group(1) not in periods:
                return False
            quarter_match = re.search(r"\bQ([1-4])\s*(20\d{2})\b", requested_period, re.I)
            if quarter_match and not any(
                record.fiscal_quarter == int(quarter_match.group(1))
                and record.fiscal_year == int(quarter_match.group(2))
                for record in records
            ):
                return False
    return True
