from app.financial_intelligence.schemas import (
    ExtractedFinancialFact,
    FinancialExtraction,
)
from app.services.financial_validation import validate_extraction


SOURCE = {
    "source_id": "S1",
    "chunk_id": 41,
    "document_id": 7,
    "filename": "annual-report.pdf",
    "page_number": 18,
    "chunk_index": 20,
    "similarity_score": 0.9,
    "text": "Tesla total revenue in USD was $94,827 million for fiscal year 2025.",
}
EVIDENCE = "Tesla total revenue in USD was $94,827 million for fiscal year 2025."


def _fact(**overrides):
    values = {
        "company_name": "Tesla",
        "metric_name": "total_revenue",
        "original_metric_label": "total revenue",
        "reporting_period": "FY2025",
        "fiscal_year": 2025,
        "period_type": "annual",
        "reported_value": "$94,827",
        "currency": "USD",
        "original_unit": "USD millions",
        "source_id": "S1",
        "supporting_evidence": EVIDENCE,
    }
    return ExtractedFinancialFact(**(values | overrides))


def test_validation_normalizes_millions_and_preserves_provenance():
    records, warnings = validate_extraction(
        FinancialExtraction(facts=[_fact()]),
        [SOURCE],
        "What was Tesla total revenue in 2025?",
    )

    assert warnings == []
    assert len(records) == 1
    assert str(records[0].normalized_value) == "94827000000"
    assert records[0].reported_value == "$94,827"
    assert records[0].currency == "USD"
    assert records[0].document_id == SOURCE["document_id"]
    assert records[0].page_number == SOURCE["page_number"]


def test_validation_deduplicates_repeated_facts():
    records, warnings = validate_extraction(
        FinancialExtraction(facts=[_fact(), _fact()]),
        [SOURCE],
        "What was Tesla total revenue in 2025?",
    )

    assert len(records) == 1
    assert warnings == []


def test_validation_accepts_ordered_verbatim_segments_around_ellipsis():
    fact = _fact(
        supporting_evidence=(
            "Tesla total revenue in USD was ... "
            "$94,827 million for fiscal year 2025."
        )
    )
    source = {
        **SOURCE,
        "text": (
            "Tesla total revenue in USD was $94,827 million "
            "for fiscal year 2025. Supporting notes follow."
        ),
    }

    records, warnings = validate_extraction(
        FinancialExtraction(facts=[fact]),
        [source],
        "What was Tesla total revenue in 2025?",
    )

    assert len(records) == 1
    assert str(records[0].normalized_value) == "94827000000"
    assert warnings == []


def test_fiscal_year_can_be_verified_in_the_cited_passage():
    source = {
        **SOURCE,
        "text": (
            "Tesla total revenue in USD was $94,827 million "
            "for fiscal year 2025."
        ),
    }
    fact = _fact(
        supporting_evidence="Tesla total revenue in USD was $94,827 million"
    )

    records, warnings = validate_extraction(
        FinancialExtraction(facts=[fact]),
        [source],
        "What was Tesla total revenue in 2025?",
    )

    assert len(records) == 1
    assert warnings == []


def test_unverified_currency_is_omitted_without_discarding_the_value():
    source = {
        **SOURCE,
        "text": "Tesla total revenue was $94,827 million for fiscal year 2025.",
    }
    fact = _fact(
        currency="USD",
        supporting_evidence=source["text"],
    )

    records, warnings = validate_extraction(
        FinancialExtraction(facts=[fact]),
        [source],
        "What was Tesla total revenue in 2025?",
    )

    assert len(records) == 1
    assert records[0].currency is None
    assert any("currency was omitted" in warning for warning in warnings)


def test_validation_excludes_unverifiable_source_or_value():
    fake_source = _fact(source_id="S8")
    fake_value = _fact(reported_value="105,000")

    records, warnings = validate_extraction(
        FinancialExtraction(facts=[fake_source, fake_value]),
        [SOURCE],
        "What was Tesla total revenue in 2025?",
    )

    assert records == []
    assert len(warnings) == 2
    assert any("source ID" in warning for warning in warnings)
    assert any("reported value" in warning for warning in warnings)


def test_conflicting_values_for_same_metric_period_are_excluded():
    second_source = {
        **SOURCE,
        "source_id": "S2",
        "chunk_id": 42,
        "text": "Tesla total revenue in USD was $95,000 million for fiscal year 2025.",
    }
    second_fact = _fact(
        source_id="S2",
        reported_value="$95,000",
        supporting_evidence=second_source["text"],
    )

    records, warnings = validate_extraction(
        FinancialExtraction(facts=[_fact(), second_fact]),
        [SOURCE, second_source],
        "What was Tesla total revenue in 2025?",
    )

    assert records == []
    assert any("conflicting" in warning for warning in warnings)
