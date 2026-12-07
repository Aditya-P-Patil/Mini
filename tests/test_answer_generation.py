from types import SimpleNamespace

from google.genai.errors import ServerError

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


def test_answer_uses_gemini_35_flash_and_cites_retrieved_sources(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )
    captured = {}

    class Models:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                text="Revenue increased 12% [S1].",
                candidates=[SimpleNamespace(finish_reason=None)],
            )

    monkeypatch.setattr(
        answer_generation.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=Models()),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert captured["model"] == "gemini-3.5-flash"
    assert captured["config"].thinking_config.thinking_budget == 0
    assert captured["config"].max_output_tokens == 800
    assert result["generation_status"] == "generated"
    assert result["sources"][0]["chunk_id"] == SOURCE["chunk_id"]
    assert result["sources"][0]["text"] == SOURCE["text"]
    assert "[S1]" in result["answer"]


def test_answer_returns_real_citations_when_gemini_is_unavailable(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )

    class Models:
        def generate_content(self, **kwargs):
            raise ServerError(503, {"error": {"message": "Unavailable"}})

    monkeypatch.setattr(
        answer_generation.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=Models()),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["generation_status"] == "degraded"
    assert "could not generate an answer" in result["answer"]
    assert result["sources"][0]["chunk_id"] == SOURCE["chunk_id"]


def test_answer_discards_incomplete_max_token_response(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )

    class Models:
        def generate_content(self, **kwargs):
            return SimpleNamespace(
                text="Partial answer that stops",
                candidates=[
                    SimpleNamespace(
                        finish_reason=answer_generation.types.FinishReason.MAX_TOKENS
                    )
                ],
            )

    monkeypatch.setattr(
        answer_generation.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=Models()),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert result["generation_status"] == "degraded"
    assert "Partial answer that stops" not in result["answer"]
    assert "did not return a complete answer" in result["answer"]
    assert result["sources"][0]["chunk_id"] == SOURCE["chunk_id"]


def test_answer_retries_transient_gateway_timeout(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        answer_generation,
        "search_similar_chunks",
        lambda **kwargs: [SOURCE],
    )
    monkeypatch.setattr(answer_generation.time, "sleep", lambda _: None)
    attempts = 0

    class Models:
        def generate_content(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ServerError(504, {"error": {"message": "Gateway timeout"}})
            return SimpleNamespace(
                text="Revenue increased 12% [S1].",
                candidates=[SimpleNamespace(finish_reason=None)],
            )

    monkeypatch.setattr(
        answer_generation.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=Models()),
    )

    result = answer_generation.answer_question(object(), "Revenue?")

    assert attempts == 2
    assert result["generation_status"] == "generated"
    assert "Revenue increased 12%" in result["answer"]
