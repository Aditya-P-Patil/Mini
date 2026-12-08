import logging
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from httpx2 import TransportError
from pydantic import BaseModel

from app.services.google_retry import retry_delay_seconds


load_dotenv()

logger = logging.getLogger(__name__)

GENERATION_TIMEOUT_MS = 25_000
MAX_GENERATION_ATTEMPTS = 3
MAX_RETRY_DELAY_SECONDS = 60
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_RESPONSE_SCHEMA_KEYS = {
    "$defs",
    "$ref",
    "additionalProperties",
    "anyOf",
    "description",
    "enum",
    "format",
    "items",
    "oneOf",
    "prefixItems",
    "properties",
    "required",
    "title",
    "type",
}


def build_response_json_schema(model_type: type[BaseModel]) -> dict:
    """Keep Pydantic schemas within Gemini's supported JSON Schema subset."""
    def filter_schema(value):
        if isinstance(value, dict):
            schema = {}
            for key, item in value.items():
                if key not in _RESPONSE_SCHEMA_KEYS:
                    continue
                if key in {"$defs", "properties"} and isinstance(item, dict):
                    schema[key] = {
                        name: filter_schema(definition)
                        for name, definition in item.items()
                    }
                else:
                    schema[key] = filter_schema(item)
            return schema
        if isinstance(value, list):
            return [filter_schema(item) for item in value]
        return value

    return filter_schema(model_type.model_json_schema())


def create_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from the environment.")
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=GENERATION_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def generate_content_with_retry(client, *, model: str, contents, config):
    for attempt in range(MAX_GENERATION_ATTEMPTS):
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except (errors.APIError, TransportError) as exc:
            status_code = getattr(exc, "code", None)
            retryable = isinstance(exc, TransportError) or (
                status_code in RETRYABLE_STATUS_CODES
            )
            if not retryable or attempt == MAX_GENERATION_ATTEMPTS - 1:
                raise
            delay = retry_delay_seconds(
                exc,
                fallback_seconds=2**attempt,
                max_delay_seconds=MAX_RETRY_DELAY_SECONDS,
            )
            if delay is None:
                raise
            logger.warning(
                "Transient Gemini generation failure | attempt=%d/%d "
                "| status_code=%s | error_type=%s | retry_in=%.1fs",
                attempt + 1,
                MAX_GENERATION_ATTEMPTS,
                status_code,
                type(exc).__name__,
                delay,
            )
            time.sleep(delay)
    raise RuntimeError("Gemini generation stopped without a response.")
