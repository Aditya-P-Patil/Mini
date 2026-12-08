from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk, DocumentPage, FinancialFact
from app.financial_intelligence.schemas import FinancialRecord
from app.services.financial_fact_cache import (
    cached_facts_match_question,
    load_cached_financial_facts,
    save_financial_facts,
)


def _session():
    engine = create_engine("sqlite://")
    for model in (Document, DocumentPage, DocumentChunk, FinancialFact):
        model.__table__.create(engine)
    return engine, Session(engine)


def _record():
    return FinancialRecord(
        company_name="Tesla, Inc.",
        metric_name="total_revenue",
        original_metric_label="Total revenues",
        reporting_period="FY2025",
        fiscal_year=2025,
        period_type="annual",
        period_start="2025-01-01",
        period_end="2025-12-31",
        period_duration_months=12,
        reported_value="94,827",
        normalized_value=Decimal("94827000000"),
        currency="USD",
        currency_resolution_method="document_reporting_context",
        original_unit="USD millions",
        scale=Decimal("1000000"),
        statement_type="income_statement",
        record_role="primary",
        document_id=1,
        chunk_id=1,
        page_number=148,
        source_id="S1",
        supporting_evidence="Total revenues 94,827 97,690 96,773",
        evidence_references=[
            {
                "source_id": "S1",
                "document_id": 1,
                "chunk_id": 1,
                "filename": "report.pdf",
                "page_number": 148,
                "row_excerpt": "Total revenues 94,827 97,690 96,773",
                "period_header": "Year Ended December 31, 2025 2024 2023",
            }
        ],
    )


def test_fact_cache_is_idempotent_and_restores_citation_provenance():
    engine, db = _session()
    db.add(
        Document(
            id=1,
            filename="report.pdf",
            page_count=204,
            uploaded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    db.flush()
    db.add(
        DocumentPage(
            document_id=1,
            page_number=148,
            text="Consolidated Statements of Operations",
        )
    )
    db.add(
        DocumentChunk(
            id=1,
            document_id=1,
            page_number=148,
            chunk_index=0,
            text="Total revenues 94,827",
            embedding=None,
        )
    )
    db.commit()
    sources = [
        {
            "source_id": "S1",
            "document_id": 1,
            "filename": "report.pdf",
            "page_number": 148,
            "chunk_id": 1,
            "chunk_index": 0,
            "text": "Total revenues 94,827",
        }
    ]

    assert save_financial_facts(db, [_record()], sources) == 1
    assert save_financial_facts(db, [_record()], sources) == 0
    db.commit()

    records, cached_sources = load_cached_financial_facts(
        db,
        document_ids=[1],
    )
    assert db.scalar(select(func.count()).select_from(FinancialFact)) == 1
    assert len(records) == 1
    assert records[0].normalized_value == Decimal("94827000000")
    assert records[0].period_end == "2025-12-31"
    assert cached_sources[0]["page_number"] == 148
    assert cached_facts_match_question(
        "What was Tesla total revenue in FY2025?",
        records,
        requested_metrics=["total_revenue"],
        requested_periods=["FY2025"],
        document_ids=[1],
    )
    db.close()
    engine.dispose()
