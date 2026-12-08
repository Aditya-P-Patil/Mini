
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.services.embeddings import embed_text, embed_texts


# Retrieve extra candidates so duplicate passages can be skipped.
CANDIDATE_MULTIPLIER = 4
MAX_CANDIDATES = 40
MIN_SIMILARITY_SCORE = 0.15


def _normalize_text(text: str) -> str:
    """Normalize whitespace and casing for duplicate detection."""
    return " ".join(text.lower().split())


def _is_duplicate(candidate: str, selected: list[str]) -> bool:
    """
    Detect exact and near-exact duplicate passages.

    This deliberately uses conservative text matching rather than
    treating semantically related passages as duplicates.
    """
    candidate_normalized = _normalize_text(candidate)

    if not candidate_normalized:
        return True

    for existing in selected:
        existing_normalized = _normalize_text(existing)

        if candidate_normalized == existing_normalized:
            return True

        # Avoid returning a short passage already contained in a
        # longer passage, or vice versa.
        shorter, longer = sorted(
            (candidate_normalized, existing_normalized),
            key=len,
        )

        if len(shorter) >= 80 and shorter in longer:
            return True

    return False


def search_similar_chunks(
    db: Session,
    query: str,
    top_k: int = 5,
    document_ids: list[int] | None = None,
) -> list[dict]:
    """Retrieve relevant embedded chunks while reducing duplicate text."""

    if not query or not query.strip():
        raise ValueError("Query must not be empty.")

    query_embedding = embed_text(query.strip(), task_type="RETRIEVAL_QUERY")
    return _search_for_embedding(
        db,
        query_embedding,
        top_k=top_k,
        document_ids=document_ids,
    )


def _search_for_embedding(
    db: Session,
    query_embedding: list[float],
    *,
    top_k: int,
    document_ids: list[int] | None = None,
) -> list[dict]:
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")
    if document_ids is not None and not document_ids:
        return []

    distance = DocumentChunk.embedding.cosine_distance(
        query_embedding
    )

    candidate_limit = min(
        top_k * CANDIDATE_MULTIPLIER,
        MAX_CANDIDATES,
    )

    statement = (
        select(
            DocumentChunk,
            Document.filename,
            distance.label("distance"),
        )
        .join(
            Document,
            Document.id == DocumentChunk.document_id,
        )
        .where(DocumentChunk.embedding.is_not(None))
        .order_by(distance)
        .limit(candidate_limit)
    )
    if document_ids is not None:
        statement = statement.where(DocumentChunk.document_id.in_(document_ids))

    rows = db.execute(statement).all()

    results = []
    selected_texts = []

    for chunk, filename, cosine_distance in rows:
        if _is_duplicate(chunk.text, selected_texts):
            continue

        similarity_score = 1.0 - float(cosine_distance)

        if similarity_score < MIN_SIMILARITY_SCORE:
            continue

        results.append(
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "filename": filename,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "similarity_score": round(similarity_score, 4),
            }
        )

        selected_texts.append(chunk.text)

        if len(results) >= top_k:
            break

    return results


def search_similar_chunks_many(
    db: Session,
    queries: list[str],
    *,
    top_k: int = 5,
    document_ids: list[int] | None = None,
) -> list[dict]:
    """Batch-embed targeted financial queries and merge their best evidence."""
    normalized_queries = [query.strip() for query in queries if query.strip()]
    if not normalized_queries:
        return []
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")
    embeddings = embed_texts(
        normalized_queries,
        task_type="RETRIEVAL_QUERY",
    )
    candidates = []
    for query_embedding in embeddings:
        candidates.extend(
            _search_for_embedding(
                db,
                query_embedding,
                top_k=top_k,
                document_ids=document_ids,
            )
        )
    candidates.sort(key=lambda source: source["similarity_score"], reverse=True)
    selected = []
    selected_texts = []
    for source in candidates:
        if source["chunk_id"] in {item["chunk_id"] for item in selected}:
            continue
        if _is_duplicate(source["text"], selected_texts):
            continue
        selected.append(source)
        selected_texts.append(source["text"])
        if len(selected) >= min(MAX_CANDIDATES, top_k * max(1, len(normalized_queries))):
            break
    return selected


def expand_adjacent_chunks(
    db: Session,
    sources: list[dict],
    *,
    document_ids: list[int] | None = None,
    window: int = 1,
) -> list[dict]:
    """Include neighboring chunks to restore table headers and split rows."""
    if not sources or window < 1:
        return sources
    selected = {source["chunk_id"]: dict(source) for source in sources}
    adjacent_conditions = []
    score_by_neighbor = {}
    for source in sources:
        chunk_indices = [
            index
            for index in range(
                max(0, source["chunk_index"] - window),
                source["chunk_index"] + window + 1,
            )
            if index != source["chunk_index"]
        ]
        if chunk_indices:
            for index in chunk_indices:
                key = (source["document_id"], index)
                score_by_neighbor[key] = max(
                    score_by_neighbor.get(key, 0),
                    source["similarity_score"],
                )
            adjacent_conditions.append(
                and_(
                    DocumentChunk.document_id == source["document_id"],
                    DocumentChunk.chunk_index.in_(chunk_indices),
                )
            )
    if adjacent_conditions:
        statement = (
            select(DocumentChunk, Document.filename)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(or_(*adjacent_conditions))
        )
        if document_ids is not None:
            statement = statement.where(DocumentChunk.document_id.in_(document_ids))
        for chunk, filename in db.execute(statement).all():
            if chunk.id in selected:
                continue
            selected[chunk.id] = {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "filename": filename,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "similarity_score": score_by_neighbor.get(
                    (chunk.document_id, chunk.chunk_index),
                    0,
                ),
                "context_only": True,
            }
    return sorted(
        selected.values(),
        key=lambda source: (
            -source.get("similarity_score", 0),
            source.get("document_id", 0),
            source.get("chunk_index", 0),
        ),
    )[:MAX_CANDIDATES]
