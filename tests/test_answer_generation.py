from google.genai.errors import ServerError

from app.financial_intelligence.schemas import FinancialRecord, QuestionIntent
from app.services import answer_generation


SOURCE = {
    "chunk_id": 12,
    "document_id": 3,
    "filename": "annual-report.pdf",
    "page_number": 8,
    "chunk_index": 2,
    "text": "Revenue increased by 12% during the reported year.",
    "similarity_score": 0.82,
}


def _normal_intent(answer="Revenue increased 12% [S1]."):
    return QuestionIntent(
        intent="general_research",
        general_answer=answer,
    )


def test_normal_research_keeps_existing_sources_and_citations(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )
    monkeypatch.setattr(
        answer_generation,
        "classify_and_answer",
        lambda *args, **kwargs: _normal_intent(),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["generation_status"] == "generated"
    assert result["answer"] == "Revenue increased 12% [S1]."
    assert result["sources"][0]["chunk_id"] == SOURCE["chunk_id"]
    assert result["financial_analysis"] is None


def test_unsupported_citations_are_removed(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )
    monkeypatch.setattr(
        answer_generation,
        "classify_and_answer",
        lambda *args, **kwargs: _normal_intent(
            "Revenue increased 12% [S1]. Profit rose 20% [S9]."
        ),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["answer"] == "Revenue increased 12% [S1]. Profit rose 20%."


def test_generated_warning_labels_are_not_kept_as_citations():
    cleaned = answer_generation._valid_citations(
        "Revenue is reported [S1]. Currency is not stated [Warnings].",
        [{**SOURCE, "source_id": "S1"}],
    )

    assert cleaned == "Revenue is reported [S1]. Currency is not stated."


def test_financial_fallback_accepts_retrieval_sources_without_ids(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )
    monkeypatch.setattr(
        answer_generation,
        "classify_and_answer",
        lambda *args, **kwargs: QuestionIntent(
            intent="financial_analysis",
            analysis_type="metric_lookup",
        ),
    )
    monkeypatch.setattr(
        answer_generation,
        "process_financial_question",
        lambda *args, **kwargs: (
            "The figure is supported by this passage [S1].",
            {"available": False, "source_references": []},
        ),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["answer"] == "The figure is supported by this passage [S1]."
    assert result["sources"][0]["source_id"] == "S1"


def test_generation_outage_returns_real_retrieved_citations(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )

    def fail_intent(*args, **kwargs):
        raise ServerError(503, {"error": {"message": "Unavailable"}})

    monkeypatch.setattr(answer_generation, "classify_and_answer", fail_intent)

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["generation_status"] == "degraded"
    assert "could not safely analyze" in result["answer"]
    assert result["sources"][0]["chunk_id"] == SOURCE["chunk_id"]


def test_no_retrieved_sources_skips_generation(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [],
    )
    monkeypatch.setattr(
        answer_generation,
        "classify_and_answer",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("Should not call Gemini without retrieved evidence.")
        ),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["generation_status"] == "no_sources"
    assert result["sources"] == []
    assert result["financial_analysis"] is None


def test_financial_fact_cache_answers_without_embedding_or_generation(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    record = FinancialRecord(
        company_name="Tesla, Inc.",
        metric_name="total_revenue",
        original_metric_label="Total revenues",
        reporting_period="FY2025",
        fiscal_year=2025,
        period_type="annual",
        period_end="2025-12-31",
        reported_value="94,827",
        normalized_value="94827000000",
        currency="USD",
        original_unit="USD millions",
        document_id=1,
        chunk_id=12,
        page_number=148,
        source_id="S1",
        supporting_evidence="Total revenues 94,827 97,690 96,773",
    )
    monkeypatch.setattr(
        answer_generation,
        "load_cached_financial_facts",
        lambda db, **kwargs: (
            [record],
            [
                {
                    **SOURCE,
                    "source_id": "S1",
                    "document_id": 1,
                    "chunk_id": 12,
                    "page_number": 148,
                    "filename": "report.pdf",
                    "text": record.supporting_evidence,
                }
            ],
        ),
    )
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: (_ for _ in ()).throw(
            AssertionError("Cache hits must not call the embedding service.")
        ),
    )
    monkeypatch.setattr(
        answer_generation,
        "classify_and_answer",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("Cache hits must not call Gemini generation.")
        ),
    )

    result = answer_generation.answer_question(
        object(),
        "What was Tesla total revenue in FY2025?",
        document_ids=[1],
    )

    assert result["generation_status"] == "cached"
    assert "94,827 USD millions" in result["answer"]
    assert "[S1]" in result["answer"]
