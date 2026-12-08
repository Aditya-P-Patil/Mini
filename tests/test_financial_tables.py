from app.services.financial_context import resolve_currency
from app.services.financial_tables import extract_statement_records


STATEMENT = """Example Corp
Consolidated Statements of Operations
(in millions)
Year Ended December 31,
2025
2024
2023
Revenues
Total revenues
94,827
97,690
96,773
Gross profit
17,094
17,450
17,660
"""


def test_statement_rows_keep_period_columns_scale_and_currency_evidence():
    sources = [
        {
            "source_id": "S1",
            "document_id": 7,
            "filename": "example.pdf",
            "page_number": 12,
            "chunk_id": 99,
            "chunk_index": 11,
            "text": STATEMENT,
        }
    ]
    currency_pages = [
        {
            "document_id": 7,
            "page_number": 40,
            "text": "Operating results are expressed in U.S. dollars.",
        }
    ]

    records, warnings = extract_statement_records(
        sources,
        context_pages=currency_pages,
    )

    revenue = [record for record in records if record.metric_name == "total_revenue"]
    assert [record.reporting_period for record in revenue] == [
        "FY2025",
        "FY2024",
        "FY2023",
    ]
    assert [str(record.normalized_value) for record in revenue] == [
        "94827000000",
        "97690000000",
        "96773000000",
    ]
    assert all(record.currency == "USD" for record in revenue)
    assert all(
        record.currency_evidence[0]["page_number"] == 40
        for record in revenue
    )
    assert warnings == []


def test_dollar_symbol_without_currency_context_stays_unresolved():
    currency, method, evidence = resolve_currency("$94,827", [])

    assert currency is None
    assert method is None
    assert evidence == []


def test_conflicting_duplicate_table_facts_are_excluded():
    sources = [
        {
            "source_id": "S1",
            "document_id": 7,
            "filename": "example.pdf",
            "page_number": 12,
            "chunk_id": 99,
            "chunk_index": 11,
            "text": STATEMENT,
        },
        {
            "source_id": "S2",
            "document_id": 7,
            "filename": "example.pdf",
            "page_number": 13,
            "chunk_id": 100,
            "chunk_index": 12,
            "text": STATEMENT.replace("94,827", "94,000"),
        },
    ]

    records, warnings = extract_statement_records(sources)

    assert not any(
        record.metric_name == "total_revenue"
        and record.reporting_period == "FY2025"
        for record in records
    )
    assert any("conflicting table fact" in warning for warning in warnings)
