import asyncio
import csv
import io

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import main
from app.financial_intelligence import routes
from app.models import Conversation, DocumentChunk, FinancialAnalysisDataset


def _session():
    engine = create_engine("sqlite://")
    Conversation.__table__.create(engine)
    FinancialAnalysisDataset.__table__.create(engine)
    return engine, Session(engine)


def _financial_result():
    record = {
        "company_name": "Example Corp",
        "ticker": None,
        "metric_name": "total_revenue",
        "original_metric_label": "Total revenue",
        "reporting_period": "FY2024",
        "fiscal_year": 2024,
        "period_type": "annual",
        "period_start": None,
        "period_end": None,
        "reported_value": "(1,000)",
        "normalized_value": "-1000",
        "currency": "USD",
        "original_unit": "USD thousands",
        "scale": "1000",
        "segment": None,
        "geographic_scope": None,
        "document_id": 9,
        "chunk_id": 19,
        "page_number": 6,
        "source_id": "S1",
        "supporting_evidence": "Example Corp reported total revenue of (1,000) USD thousands for 2024.",
    }
    return {
        "question": "Compare Example Corp revenue.",
        "answer": "The requested revenue comparison is available [S1].",
        "sources": [
            {
                "source_id": "S1",
                "chunk_id": 19,
                "document_id": 9,
                "filename": "report.pdf",
                "page_number": 6,
                "chunk_index": 1,
                "similarity_score": 0.9,
                "text": "source passage",
            }
        ],
        "generation_status": "generated",
        "financial_analysis": {
            "available": True,
            "status": "available",
            "analysis_type": "financial_comparison",
            "title": "Example Corp revenue comparison",
            "record_count": 1,
            "metrics": ["total_revenue"],
            "records": [record],
            "calculated_results": [],
            "source_references": [
                {
                    "source_id": "S1",
                    "chunk_id": 19,
                    "document_id": 9,
                    "filename": "report.pdf",
                    "page_number": 6,
                    "chunk_index": 1,
                    "similarity_score": 0.9,
                    "text": "source passage",
                }
            ],
            "warnings": [],
            "document_ids": [9],
        },
    }


def test_rag_persists_dataset_and_history_restores_it(monkeypatch):
    engine, db = _session()
    DocumentChunk.__table__.create(engine)
    db.add(
        DocumentChunk(
            id=19,
            document_id=9,
            page_number=6,
            chunk_index=1,
            text="The cited supporting financial passage.",
            embedding=None,
        )
    )
    db.commit()
    monkeypatch.setattr(
        main,
        "answer_question",
        lambda **kwargs: _financial_result(),
    )

    response = main.ask_rag(
        main.RAGQuestionRequest(question="Compare Example Corp revenue."),
        db,
    )
    saved = main.get_conversation(response["conversation_id"], db)

    assert response["financial_analysis"]["dataset_id"]
    assert saved["financial_analysis"]["dataset_id"] == response["financial_analysis"]["dataset_id"]
    assert saved["financial_analysis"]["records"][0]["normalized_value"] == "-1000"
    assert saved["sources"][0]["source_id"] == "S1"
    assert saved["sources"][0]["text"] == "The cited supporting financial passage."

    db.close()
    engine.dispose()


def test_dataset_endpoints_export_provenance_and_run_calculations():
    engine, db = _session()
    result = _financial_result()
    conversation = Conversation(
        title=result["question"],
        question=result["question"],
        answer=result["answer"],
        sources=[],
        generation_status="generated",
    )
    db.add(conversation)
    db.flush()
    records = result["financial_analysis"]["records"]
    records[0]["company_name"] = "=2+2"
    records.extend(
        [
            {
                **records[0],
                "reported_value": "1,200",
                "normalized_value": "1200",
                "reporting_period": "FY2025",
                "fiscal_year": 2025,
                "supporting_evidence": "=2+2 reported total revenue of 1,200 USD thousands for 2025.",
            }
        ]
    )
    dataset = FinancialAnalysisDataset(
        conversation_id=conversation.id,
        title="Example Corp revenue",
        original_question=conversation.question,
        analysis_type="revenue_growth",
        document_ids=[9],
        extracted_records=records,
        calculated_results=[],
        source_references=result["financial_analysis"]["source_references"],
        warnings=[],
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)

    listing = routes.list_financial_datasets(db)
    detail = routes.get_financial_dataset(dataset.id, db)
    csv_response = routes.download_financial_dataset_csv(dataset.id, db)
    async def read_stream():
        return "".join(
            [chunk async for chunk in csv_response.body_iterator]
        )

    csv_text = asyncio.run(read_stream())
    exported = list(csv.DictReader(io.StringIO(csv_text)))
    availability = routes.get_dataset_calculation_availability(dataset.id, db)
    calculated = routes.analyze_financial_dataset(
        dataset.id,
        routes.AdditionalAnalysisRequest(
            calculation="percentage_change",
            metric_name="total_revenue",
        ),
        db,
    )
    growth_preset = routes.analyze_financial_dataset_preset(
        dataset.id,
        routes.PresetAnalysisRequest(preset="revenue_growth"),
        db,
    )
    unavailable_preset = routes.analyze_financial_dataset_preset(
        dataset.id,
        routes.PresetAnalysisRequest(preset="profitability"),
        db,
    )

    assert listing[0]["id"] == dataset.id
    assert detail["extracted_records"][0]["source_id"] == "S1"
    assert exported[0]["page_number"] == "6"
    assert exported[0]["reported_value"] == "(1,000)"
    assert exported[0]["normalized_value"] == "-1000"
    assert exported[0]["company_name"] == "'=2+2"
    assert "currency_evidence" in exported[0]
    assert "evidence_references" in exported[0]
    assert next(
        item for item in availability["calculations"]
        if item["calculation"] == "year_over_year_growth"
    )["available"]
    assert calculated["result"][0]["value"] == "220.00"
    assert growth_preset["status"] == "available"
    assert any(result["status"] == "available" for result in growth_preset["results"])
    assert unavailable_preset["status"] == "insufficient_data"

    db.close()
    engine.dispose()


def test_expansion_endpoint_returns_status_and_calculation_availability(monkeypatch):
    engine, db = _session()
    conversation = Conversation(
        title="Example Corp revenue",
        question="Compare Example Corp revenue.",
        answer="",
        sources=[],
        generation_status="generated",
    )
    db.add(conversation)
    db.flush()
    dataset = FinancialAnalysisDataset(
        conversation_id=conversation.id,
        title="Example Corp revenue",
        original_question=conversation.question,
        analysis_type="revenue_growth",
        document_ids=[9],
        extracted_records=_financial_result()["financial_analysis"]["records"],
        calculated_results=[],
        source_references=[],
        warnings=[],
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    monkeypatch.setattr(
        routes,
        "expand_dataset_from_documents",
        lambda db, dataset, calculation: {
            "status": "already_complete",
            "records_added": 0,
            "records_enriched": 0,
            "record_count": len(dataset.extracted_records),
            "source_count": len(dataset.source_references),
            "calculation": None,
            "warnings": [],
        },
    )

    response = routes.expand_financial_dataset(
        dataset.id,
        routes.DatasetExpansionRequest(calculation="year_over_year_growth"),
        db,
    )

    assert response["status"] == "already_complete"
    assert response["dataset_id"] == dataset.id
    assert response["availability"]
    db.close()
    engine.dispose()
