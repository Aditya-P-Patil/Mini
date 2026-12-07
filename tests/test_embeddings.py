from types import SimpleNamespace

from google.genai.errors import ClientError
from httpx2 import ReadTimeout

from app.services import embeddings


def test_embedding_retry_honors_provider_quota_delay(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    retry_error = ClientError(
        429,
        {
            "error": {
                "message": "Quota exceeded",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "38s",
                    }
                ],
            }
        },
    )
    delays = []

    class Models:
        attempts = 0

        def embed_content(self, **kwargs):
            self.attempts += 1
            if self.attempts == 1:
                raise retry_error
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1] * embeddings.EMBEDDING_DIMENSIONS)]
            )

    models = Models()
    monkeypatch.setattr(
        embeddings.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=models),
    )
    monkeypatch.setattr(embeddings.time, "sleep", delays.append)

    result = embeddings.embed_texts(["A financial report passage"])

    assert models.attempts == 2
    assert delays == [38.0]
    assert len(result) == 1
    assert len(result[0]) == embeddings.EMBEDDING_DIMENSIONS


def test_embedding_retry_recovers_from_transport_timeout(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    delays = []
    monkeypatch.setattr(embeddings.time, "sleep", delays.append)

    class Models:
        attempts = 0

        def embed_content(self, **kwargs):
            self.attempts += 1
            if self.attempts == 1:
                raise ReadTimeout("embedding response timed out")
            return SimpleNamespace(
                embeddings=[
                    SimpleNamespace(
                        values=[0.1] * embeddings.EMBEDDING_DIMENSIONS
                    )
                ]
            )

    models = Models()
    monkeypatch.setattr(
        embeddings.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=models),
    )

    result = embeddings.embed_texts(
        ["A financial report question"],
        task_type="RETRIEVAL_QUERY",
    )

    assert models.attempts == 2
    assert delays == [1]
    assert len(result[0]) == embeddings.EMBEDDING_DIMENSIONS
