from decimal import Decimal
from types import SimpleNamespace

from app.financial_intelligence.schemas import (
    ExtractedFinancialFact,
    FinancialRecord,
    FinancialExtraction,
    QuestionIntent,
)
from app.services import financial_pipeline


SOURCE_2024 = {
    "chunk_id": 101,
    "document_id": 7,
    "filename": "annual-report.pdf",
    "page_number": 12,
    "chunk_index": 1,
    "text": "Tesla total revenue in USD was $100 million for fiscal year 2024.",
    "similarity_score": 0.9,
}
SOURCE_2025 = {
    "chunk_id": 102,
    "document_id": 7,
    "filename": "annual-report.pdf",
    "page_number": 14,
    "chunk_index": 2,
    "text": "Tesla total revenue in USD was $125 million for fiscal year 2025.",
    "similarity_score": 0.9,
}


def test_financial_pipeline_retrieves_extracts_calculates_and_explains(monkeypatch):
    targeted_queries = {}
    monkeypatch.setattr(
        financial_pipeline,
        "search_similar_chunks_many",
        lambda db, queries, **kwargs: (
            targeted_queries.update({"queries": queries}) or [SOURCE_2025]
        ),
    )
    monkeypatch.setattr(
        financial_pipeline,
        "expand_adjacent_chunks",
        lambda db, sources, **kwargs: sources,
    )
    monkeypatch.setattr(
        financial_pipeline,
        "load_financial_context_pages",
        lambda db, document_ids: ([], []),
    )
    monkeypatch.setattr(
        financial_pipeline,
        "save_financial_facts",
        lambda db, records, sources: len(records),
    )
    extracted = FinancialExtraction(
        facts=[
            ExtractedFinancialFact(
                company_name="Tesla",
                metric_name="total_revenue",
                original_metric_label="total revenue",
                reporting_period="FY2024",
                fiscal_year=2024,
                period_type="annual",
                reported_value="$100",
                currency="USD",
                original_unit="USD millions",
                source_id="S1",
                supporting_evidence=SOURCE_2024["text"],
            ),
            ExtractedFinancialFact(
                company_name="Tesla",
                metric_name="total_revenue",
                original_metric_label="total revenue",
                reporting_period="FY2025",
                fiscal_year=2025,
                period_type="annual",
                reported_value="$125",
                currency="USD",
                original_unit="USD millions",
                source_id="S2",
                supporting_evidence=SOURCE_2025["text"],
            ),
        ]
    )
    monkeypatch.setattr(
        financial_pipeline,
        "extract_financial_facts",
        lambda *args, **kwargs: extracted,
    )
    monkeypatch.setattr(
        financial_pipeline,
        "create_gemini_client",
        lambda: object(),
    )
    monkeypatch.setattr(
        financial_pipeline,
        "generate_content_with_retry",
        lambda *args, **kwargs: SimpleNamespace(
            text="Tesla revenue grew 25% from FY2024 to FY2025 [S1, S2]."
        ),
    )
    intent = QuestionIntent(
        intent="financial_analysis",
        analysis_type="revenue_growth",
        requested_metrics=["total revenue"],
        requested_periods=["2024", "2025"],
        companies=["Tesla"],
        calculation_tools=["year_over_year_growth"],
    )

    answer, analysis = financial_pipeline.process_financial_question(
        object(),
        question="Compare Tesla total revenue in FY2024 and FY2025",
        intent=intent,
        initial_sources=[SOURCE_2024],
        document_ids=[7],
        model="gemini-test",
    )

    assert targeted_queries["queries"]
    assert analysis["available"] is True
    assert analysis["record_count"] == 2
    assert analysis["calculated_results"][0]["result"][0]["value"] == "25.00"
    assert "[S1, S2]" in answer


def test_dataset_expansion_is_idempotent_and_preserves_source_ids(monkeypatch):
    existing_source = {
        "source_id": "S1",
        "document_id": 7,
        "chunk_id": 101,
        "page_number": 12,
        "filename": "annual-report.pdf",
    }
    new_source = {
        "source_id": "S1",
        "document_id": 7,
        "chunk_id": 102,
        "page_number": 14,
        "filename": "annual-report.pdf",
    }
    existing_record = FinancialRecord(
        company_name="Tesla",
        metric_name="total_revenue",
        original_metric_label="Total revenue",
        reporting_period="FY2024",
        fiscal_year=2024,
        period_type="annual",
        reported_value="100",
        normalized_value=Decimal("100"),
        currency="USD",
        original_unit="USD millions",
        scale=Decimal("1000000"),
        document_id=7,
        chunk_id=101,
        page_number=12,
        source_id="S1",
        supporting_evidence=SOURCE_2024["text"],
        evidence_references=[{**existing_source, "row_excerpt": SOURCE_2024["text"]}],
    ).model_dump(mode="json")
    discovered_record = FinancialRecord(
        company_name="Tesla",
        metric_name="total_revenue",
        original_metric_label="Total revenue",
        reporting_period="FY2025",
        fiscal_year=2025,
        period_type="annual",
        reported_value="125",
        normalized_value=Decimal("125"),
        currency="USD",
        original_unit="USD millions",
        scale=Decimal("1000000"),
        document_id=7,
        chunk_id=102,
        page_number=14,
        source_id="S1",
        supporting_evidence=SOURCE_2025["text"],
        evidence_references=[{**new_source, "row_excerpt": SOURCE_2025["text"]}],
    )
    dataset = SimpleNamespace(
        document_ids=[7],
        extracted_records=[existing_record],
        source_references=[existing_source],
        warnings=[],
    )
    monkeypatch.setattr(
        financial_pipeline,
        "load_financial_context_pages",
        lambda db, document_ids: ([{"document_id": 7, "page_number": 14}], []),
    )
    monkeypatch.setattr(
        financial_pipeline,
        "_sources_for_financial_pages",
        lambda *args: [new_source],
    )
    monkeypatch.setattr(
        financial_pipeline,
        "extract_statement_records",
        lambda *args, **kwargs: ([discovered_record], []),
    )
    monkeypatch.setattr(financial_pipeline, "save_financial_facts", lambda *args: 0)
    db = SimpleNamespace(flush=lambda: None)

    first = financial_pipeline.expand_dataset_from_documents(db, dataset)
    second = financial_pipeline.expand_dataset_from_documents(db, dataset)

    assert first["records_added"] == 1
    assert dataset.extracted_records[1]["source_id"] == "S2"
    assert second["status"] == "already_complete"
    assert second["records_added"] == 0
    assert second["records_enriched"] == 0
    assert len(dataset.source_references) == 2
