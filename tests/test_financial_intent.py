from types import SimpleNamespace

from app.financial_intelligence.schemas import QuestionIntent
from app.services import financial_intent


def test_intent_detection_uses_structured_model_response(monkeypatch):
    captured = {}
    payload = QuestionIntent(
        intent="financial_analysis",
        analysis_type="revenue_growth",
        requested_metrics=["total revenue"],
        requested_periods=["2023", "2025"],
        companies=["Tesla"],
        calculation_tools=["year_over_year_growth"],
    ).model_dump_json()

    class Models:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(text=payload)

    monkeypatch.setattr(
        financial_intent,
        "create_gemini_client",
        lambda: SimpleNamespace(models=Models()),
    )
    monkeypatch.setattr(
        financial_intent,
        "generate_content_with_retry",
        lambda client, **kwargs: client.models.generate_content(**kwargs),
    )
    source = {
        "source_id": "S1",
        "filename": "report.pdf",
        "page_number": 12,
        "text": "Revenue by year is listed in this passage.",
    }

    result = financial_intent.detect_question_intent(
        "Compare Tesla revenue from 2023 to 2025",
        [source],
        model="gemini-3.5-flash-lite",
    )

    assert result.intent == "financial_analysis"
    assert result.calculation_tools == ["year_over_year_growth"]
    assert captured["config"].response_schema is None
    assert captured["config"].response_json_schema["type"] == "object"
    assert "intent" in captured["config"].response_json_schema["properties"]
    assert "additionalProperties" in captured["config"].response_json_schema
