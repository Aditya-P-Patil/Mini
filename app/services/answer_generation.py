import logging
import os
import re
import time

from dotenv import load_dotenv
from google.genai import errors
from httpx2 import TransportError
from sqlalchemy.orm import Session

from app.services.financial_pipeline import (
    answer_from_cached_records,
    classify_and_answer,
    process_financial_question,
)
from app.services.financial_fact_cache import (
    cached_facts_match_question,
    load_cached_financial_facts,
)
from app.services.financial_intent import detect_simple_financial_intent
from app.services.retrieval import search_similar_chunks


load_dotenv()

logger = logging.getLogger(__name__)

ANSWER_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def _citation_sources(sources: list[dict]) -> list[dict]:
    return [
        {
            "source_id": source.get("source_id", f"S{index}"),
            "chunk_id": source["chunk_id"],
            "document_id": source["document_id"],
            "filename": source["filename"],
            "page_number": source["page_number"],
            "chunk_index": source["chunk_index"],
            "similarity_score": source["similarity_score"],
            "text": source["text"],
            **({"context_only": True} if source.get("context_only") else {}),
        }
        for index, source in enumerate(sources, start=1)
    ]


def _valid_citations(answer: str, sources: list[dict]) -> str:
    allowed = {
        source.get("source_id", f"S{index}")
        for index, source in enumerate(sources, start=1)
    }
    answer = re.sub(r"\[Warnings\]", "", answer, flags=re.I)
    answer = re.sub(
        r"\[S\d+\]",
        lambda match: match.group(0) if match.group(0)[1:-1] in allowed else "",
        answer,
    )
    return re.sub(r"\s+([,.;:])", r"\1", answer).strip()


def _result(
    question: str,
    answer: str,
    sources: list[dict],
    *,
    generation_status: str,
    financial_analysis: dict | None = None,
) -> dict:
    return {
        "question": question,
        "answer": answer,
        "sources": _citation_sources(sources),
        "generation_status": generation_status,
        "financial_analysis": financial_analysis,
    }


def answer_question(
    db: Session,
    question: str,
    top_k: int = 5,
    document_ids: list[int] | None = None,
) -> dict:
    total_started = time.perf_counter()
    if not question or not question.strip():
        raise ValueError("Question must not be empty.")
    question = question.strip()

    simple_intent = detect_simple_financial_intent(question)
    if simple_intent is not None:
        cached_records, cached_sources = load_cached_financial_facts(
            db,
            document_ids=document_ids,
        )
        if cached_facts_match_question(
            question,
            cached_records,
            requested_metrics=simple_intent.requested_metrics,
            requested_periods=simple_intent.requested_periods,
            document_ids=document_ids,
        ):
            answer, financial_analysis = answer_from_cached_records(
                question,
                simple_intent,
                cached_records,
                cached_sources,
            )
            final_sources = financial_analysis.get("source_references") or cached_sources
            answer = _valid_citations(answer, final_sources)
            result = _result(
                question,
                answer,
                final_sources,
                generation_status="cached",
                financial_analysis=financial_analysis,
            )
            logger.info(
                "RAG timing | strategy=financial_fact_cache | "
                "records=%d | embedding_calls=0 | generation_calls=0",
                len(cached_records),
            )
            return result

    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError("GEMINI_API_KEY is missing from the environment.")

    retrieval_started = time.perf_counter()
    try:
        sources = search_similar_chunks(
            db=db,
            query=question,
            top_k=top_k,
            document_ids=document_ids,
        )
    except (errors.APIError, TransportError) as exc:
        logger.warning(
            "RAG query embedding failed | status_code=%s | error_type=%s",
            getattr(exc, "code", None),
            type(exc).__name__,
        )
        return _result(
            question,
            "I couldn't search the indexed documents because the embedding "
            "service is temporarily unavailable. Please try again.",
            [],
            generation_status="unavailable",
        )

    logger.info(
        "RAG timing | retrieval=%.2fs | sources=%d",
        time.perf_counter() - retrieval_started,
        len(sources),
    )
    if not sources:
        return _result(
            question,
            "I couldn't find sufficiently relevant passages in the selected "
            "uploaded reports to answer this. No financial values were inferred.",
            [],
            generation_status="no_sources",
        )

    generation_started = time.perf_counter()
    try:
        intent = simple_intent or classify_and_answer(
            question,
            sources,
            model=ANSWER_MODEL,
        )
        if intent.intent == "general_research":
            answer = _valid_citations(intent.general_answer or "", _citation_sources(sources))
            if not answer:
                answer = (
                    "I couldn't prepare a grounded answer from the retrieved "
                    "passages. Please try a more specific question."
                )
                status = "degraded"
            else:
                status = "generated"
            result = _result(
                question,
                answer,
                sources,
                generation_status=status,
            )
        elif intent.clarification_needed:
            answer = intent.clarification or (
                "Please specify the company, financial metric, and reporting "
                "period you want analyzed."
            )
            result = _result(
                question,
                answer,
                sources,
                generation_status="clarification_needed",
                financial_analysis={
                    "available": False,
                    "status": "clarification_needed",
                    "analysis_type": intent.analysis_type or "metric_lookup",
                    "title": "More detail needed",
                    "record_count": 0,
                    "metrics": [],
                    "records": [],
                    "calculated_results": [],
                    "source_references": [],
                    "warnings": [answer],
                },
            )
        else:
            answer, financial_analysis = process_financial_question(
                db,
                question=question,
                intent=intent,
                initial_sources=sources,
                document_ids=document_ids,
                model=ANSWER_MODEL,
            )
            final_sources = (
                financial_analysis.get("source_references") or sources
            )
            answer = _valid_citations(answer, final_sources)
            result = _result(
                question,
                answer,
                final_sources,
                generation_status=(
                    "deterministic"
                    if financial_analysis.get("generation_mode")
                    == "stored_statement_table"
                    else "generated"
                ),
                financial_analysis=financial_analysis,
            )
    except (errors.APIError, TransportError, ValueError) as exc:
        logger.warning(
            "RAG intent or generation failed | model=%s | status_code=%s "
            "| error_type=%s",
            ANSWER_MODEL,
            getattr(exc, "code", None),
            type(exc).__name__,
        )
        result = _result(
            question,
            f"Gemini {ANSWER_MODEL} could not safely analyze this question "
            "right now. I retrieved the cited passages below; no unsupported "
            "financial calculations were performed.",
            sources,
            generation_status="degraded",
        )

    logger.info(
        "RAG timing | generation=%.2fs | total=%.2fs | status=%s",
        time.perf_counter() - generation_started,
        time.perf_counter() - total_started,
        result["generation_status"],
    )
    return result
