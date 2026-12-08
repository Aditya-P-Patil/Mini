from types import SimpleNamespace

from google.genai.errors import ClientError, ServerError
from httpx2 import ReadTimeout

from app.financial_intelligence.schemas import FinancialExtraction
from app.services import gemini_generation


def test_generation_retries_two_transient_errors(monkeypatch):
    delays = []
    monkeypatch.setattr(gemini_generation.time, "sleep", delays.append)
    attempts = 0

    class Models:
        def generate_content(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts <= 2:
                raise ServerError(503, {"error": {"message": "Unavailable"}})
            return SimpleNamespace(text="ok")

    result = gemini_generation.generate_content_with_retry(
        SimpleNamespace(models=Models()),
        model="gemini-test",
        contents="hello",
        config=None,
    )

    assert result.text == "ok"
    assert attempts == 3
    assert delays == [1, 2]


def test_generation_honors_provider_retry_delay(monkeypatch):
    delay_error = ClientError(
        429,
        {
            "error": {
                "message": "Rate limited",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "8s",
                    }
                ],
            }
        },
    )
    delays = []
    monkeypatch.setattr(gemini_generation.time, "sleep", delays.append)
    attempts = 0

    class Models:
        def generate_content(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise delay_error
            return SimpleNamespace(text="ok")

    result = gemini_generation.generate_content_with_retry(
        SimpleNamespace(models=Models()),
        model="gemini-test",
        contents="hello",
        config=None,
    )

    assert result.text == "ok"
    assert attempts == 2
    assert delays == [8]


def test_generation_retries_transport_timeout(monkeypatch):
    delays = []
    monkeypatch.setattr(gemini_generation.time, "sleep", delays.append)
    attempts = 0

    class Models:
        def generate_content(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ReadTimeout("provider response timed out")
            return SimpleNamespace(text="ok")

    result = gemini_generation.generate_content_with_retry(
        SimpleNamespace(models=Models()),
        model="gemini-test",
        contents="hello",
        config=None,
    )

    assert result.text == "ok"
    assert attempts == 2
    assert delays == [1]


def test_generation_respects_long_cooldown_without_early_retry():
    delay_error = ClientError(
        429,
        {
            "error": {
                "message": "Rate limited",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "90s",
                    }
                ],
            }
        },
    )
    attempts = 0

    class Models:
        def generate_content(self, **kwargs):
            nonlocal attempts
            attempts += 1
            raise delay_error

    try:
        gemini_generation.generate_content_with_retry(
            SimpleNamespace(models=Models()),
            model="gemini-test",
            contents="hello",
            config=None,
        )
    except ClientError as error:
        assert error is delay_error
    else:
        raise AssertionError("Long provider cooldown must not be retried early.")

    assert attempts == 1


def test_response_json_schema_omits_unsupported_validation_keywords():
    schema = gemini_generation.build_response_json_schema(FinancialExtraction)

    def keys(node):
        if isinstance(node, dict):
            return set(node) | set().union(*(keys(value) for value in node.values()))
        if isinstance(node, list):
            return set().union(*(keys(value) for value in node))
        return set()

    schema_keys = keys(schema)
    assert "additionalProperties" in schema_keys
    assert "minLength" not in schema_keys
    assert "maxLength" not in schema_keys
    assert "maxItems" not in schema_keys
    assert "minimum" not in schema_keys
    assert "maximum" not in schema_keys
    assert {"facts"} <= set(schema["properties"])
    fact_schema = schema["$defs"]["ExtractedFinancialFact"]
    assert "company_name" in fact_schema["properties"]
