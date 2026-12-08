
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, inspect, select, text, delete
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.models import (
    Conversation,
    Document,
    DocumentPage,
    DocumentChunk,
    FinancialAnalysisDataset,
)
from app.services.pdf_processor import extract_pdf_pages
from app.services.chunking import chunk_text
from app.services.answer_generation import answer_question
from app.services.vector_store import embed_pending_chunks
from app.financial_intelligence.routes import router as financial_router


logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 25 * 1024 * 1024


# -------------------------
# RAG request model
# -------------------------

class RAGQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=10)
    document_ids: list[int] | None = Field(default=None, max_length=50)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Question must not be empty.")

        return value

    @field_validator("document_ids")
    @classmethod
    def document_ids_must_be_positive_and_unique(
        cls,
        value: list[int] | None,
    ) -> list[int] | None:
        if value is not None and (
            any(document_id <= 0 for document_id in value)
            or len(value) != len(set(value))
        ):
            raise ValueError("document_ids must contain unique positive IDs.")
        return value



# -------------------------
# Application lifespan
# -------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    conversation_columns = {
        column["name"] for column in inspect(engine).get_columns("conversations")
    }
    with engine.begin() as connection:
        if "sources" not in conversation_columns:
            connection.execute(
                text("ALTER TABLE conversations ADD COLUMN sources JSON")
            )
        if "generation_status" not in conversation_columns:
            connection.execute(
                text(
                    "ALTER TABLE conversations ADD COLUMN "
                    "generation_status VARCHAR(32) NOT NULL DEFAULT 'generated'"
                )
            )
    yield


# -------------------------
# FastAPI application
# -------------------------
app = FastAPI(
    title="AI Financial Research Assistant",
    description="Evidence-backed financial research API",
    version="0.1.0",
    lifespan=lifespan,
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(financial_router)


# -------------------------
# Home
# -------------------------
@app.get("/")
def home():
    return {
        "message": "Financial Research Assistant API is running!",
        "status": "success",
    }


# -------------------------
# Health check
# -------------------------
@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected"}
    except Exception as exc:
        logger.exception("Database health check failed")
        raise HTTPException(
            status_code=503,
            detail="Database connection failed.",
        ) from exc


# -------------------------
# Upload PDF
# -------------------------
@app.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = Path(file.filename or "").name

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported.",
        )

    pdf_bytes = await file.read(MAX_FILE_SIZE + 1)
    await file.close()

    if len(pdf_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="PDF must be 25 MB or smaller.",
        )

    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid PDF.",
        )

    try:
        pages = extract_pdf_pages(pdf_bytes)
    except Exception as exc:
        logger.exception("PDF extraction failed")
        raise HTTPException(
            status_code=400,
            detail="Could not read this PDF. It may be damaged or encrypted.",
        ) from exc

    if not any(page["text"] for page in pages):
        raise HTTPException(
            status_code=422,
            detail="No embedded text found. This PDF may require OCR.",
        )

    document = Document(
        filename=filename,
        page_count=len(pages),
    )

    try:
        db.add(document)
        db.flush()

        for page in pages:
            db.add(
                DocumentPage(
                    document_id=document.id,
                    page_number=page["page_number"],
                    text=page["text"],
                )
            )

        db.commit()
        db.refresh(document)

        return {
            "message": "PDF processed and saved successfully.",
            "document_id": document.id,
            "filename": document.filename,
            "page_count": document.page_count,
            "pages_with_text": sum(bool(p["text"]) for p in pages),
        }

    except Exception as exc:
        db.rollback()
        logger.exception("Failed to save uploaded document")
        raise HTTPException(
            status_code=500,
            detail="Failed to save the document.",
        ) from exc


# -------------------------
# List documents
# -------------------------
@app.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    documents = db.scalars(
        select(Document).order_by(Document.id.desc())
    ).all()

    chunk_counts = {}
    document_ids = [doc.id for doc in documents]
    if document_ids:
        counts = db.execute(
            select(
                DocumentChunk.document_id,
                func.count(DocumentChunk.id),
                func.count(DocumentChunk.embedding),
            )
            .where(DocumentChunk.document_id.in_(document_ids))
            .group_by(DocumentChunk.document_id)
        ).all()
        chunk_counts = {
            document_id: (chunk_count, embedded_chunk_count)
            for document_id, chunk_count, embedded_chunk_count in counts
        }

    response = []
    for doc in documents:
        chunk_count, embedded_chunk_count = chunk_counts.get(doc.id, (0, 0))
        response.append(
            {
                "id": doc.id,
                "filename": doc.filename,
                "page_count": doc.page_count,
                "chunk_count": chunk_count,
                "embedded_chunk_count": embedded_chunk_count,
                "ready": chunk_count > 0 and embedded_chunk_count == chunk_count,
                "uploaded_at": (
                    doc.uploaded_at.isoformat()
                    if doc.uploaded_at
                    else None
                ),
            }
        )

    return response


# -------------------------
# Retrieve a document page
# -------------------------
@app.get("/documents/{document_id}/pages/{page_number}")
def get_document_page(
    document_id: int,
    page_number: int,
    db: Session = Depends(get_db),
):
    page = db.scalar(
        select(DocumentPage).where(
            DocumentPage.document_id == document_id,
            DocumentPage.page_number == page_number,
        )
    )

    if page is None:
        raise HTTPException(
            status_code=404,
            detail="Document page not found.",
        )

    document = db.get(Document, document_id)

    return {
        "document_id": page.document_id,
        "filename": document.filename if document else None,
        "page_number": page.page_number,
        "page_count": document.page_count if document else None,
        "text": page.text,
    }


# -------------------------
# Create document chunks
# -------------------------
@app.post("/documents/{document_id}/chunk")
def create_document_chunks(
    document_id: int,
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    pages = db.scalars(
        select(DocumentPage)
        .where(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.page_number)
    ).all()

    if not pages:
        raise HTTPException(
            status_code=422,
            detail="Document has no stored pages.",
        )

    new_chunks = []
    next_index = 0

    for page in pages:
        page_chunks = chunk_text(page.text)

        for chunk in page_chunks:
            new_chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    page_number=page.page_number,
                    chunk_index=next_index,
                    text=chunk,
                )
            )
            next_index += 1

    if not new_chunks:
        raise HTTPException(
            status_code=422,
            detail="No text available to chunk.",
        )

    try:
        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_id == document_id
            )
        )

        db.add_all(new_chunks)
        db.commit()

    except Exception as exc:
        db.rollback()
        logger.exception("Failed to save document chunks")
        raise HTTPException(
            status_code=500,
            detail="Failed to save document chunks.",
        ) from exc

    return {
        "message": "Document chunked successfully.",
        "document_id": document_id,
        "total_chunks": len(new_chunks),
        "chunk_size": 1200,
        "overlap": 200,
    }


# -------------------------
# List document chunks
# -------------------------
@app.get("/documents/{document_id}/chunks")
def list_document_chunks(
    document_id: int,
    page_number: int | None = Query(default=None, ge=1),
    limit: int | None = Query(default=None, ge=1, le=500),
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    statement = select(DocumentChunk).where(
        DocumentChunk.document_id == document_id
    )
    if page_number is not None:
        statement = statement.where(DocumentChunk.page_number == page_number)
    statement = statement.order_by(DocumentChunk.chunk_index)
    if limit is not None:
        statement = statement.limit(limit)
    chunks = db.scalars(statement).all()

    return [
        {
            "chunk_id": chunk.id,
            "document_id": chunk.document_id,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "embedded": chunk.embedding is not None,
        }
        for chunk in chunks
    ]


@app.post("/documents/{document_id}/embed")
def embed_document_chunks(
    document_id: int,
    db: Session = Depends(get_db),
):
    if db.get(Document, document_id) is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        return {
            "document_id": document_id,
            **embed_pending_chunks(
                db=db,
                document_id=document_id,
                batch_size=20,
            ),
        }
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to embed document chunks")
        raise HTTPException(
            status_code=502,
            detail="Failed to generate document embeddings. Check server logs.",
        ) from exc


@app.get("/conversations")
def list_conversations(db: Session = Depends(get_db)):
    conversations = db.execute(
        select(
            Conversation.id,
            Conversation.title,
            Conversation.question,
            Conversation.generation_status,
            Conversation.created_at,
            FinancialAnalysisDataset.id,
        ).order_by(Conversation.created_at.desc())
        .outerjoin(
            FinancialAnalysisDataset,
            FinancialAnalysisDataset.conversation_id == Conversation.id,
        )
    ).all()
    return [
        {
            "id": id_,
            "title": title,
            "question": question,
            "generation_status": generation_status,
            "created_at": (
                created_at.isoformat()
                if created_at
                else None
            ),
            "financial_dataset_id": dataset_id,
        }
        for id_, title, question, generation_status, created_at, dataset_id in conversations
    ]


def _financial_dataset_payload(dataset: FinancialAnalysisDataset) -> dict:
    return {
        "available": True,
        "status": "available",
        "dataset_id": dataset.id,
        "analysis_type": dataset.analysis_type,
        "title": dataset.title,
        "record_count": len(dataset.extracted_records),
        "metrics": sorted(
            {
                record.get("metric_name")
                for record in dataset.extracted_records
                if record.get("metric_name")
            }
        ),
        "records": dataset.extracted_records,
        "calculated_results": dataset.calculated_results,
        "source_references": dataset.source_references,
        "warnings": dataset.warnings,
        "document_ids": dataset.document_ids,
    }


@app.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    result = {
        "id": conversation.id,
        "title": conversation.title,
        "question": conversation.question,
        "answer": conversation.answer,
        "sources": _load_conversation_sources(db, conversation.sources or []),
        "generation_status": conversation.generation_status,
        "created_at": (
            conversation.created_at.isoformat()
            if conversation.created_at
            else None
        ),
    }
    if conversation.financial_dataset:
        result["financial_analysis"] = _financial_dataset_payload(
            conversation.financial_dataset
        )
    else:
        result["financial_analysis"] = None
    return result


def _load_conversation_sources(db: Session, source_refs: list[dict]) -> list[dict]:
    chunk_ids = [source["chunk_id"] for source in source_refs if "chunk_id" in source]
    if not chunk_ids:
        return []

    rows = db.execute(
        select(
            DocumentChunk.id,
            DocumentChunk.text,
        ).where(DocumentChunk.id.in_(chunk_ids))
    ).all()
    text_by_chunk_id = {chunk_id: chunk_text for chunk_id, chunk_text in rows}

    return [
        {**source, "text": text_by_chunk_id[source["chunk_id"]]}
        for source in source_refs
        if source.get("chunk_id") in text_by_chunk_id
    ]


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    try:
        db.delete(conversation)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to delete conversation")
        raise HTTPException(
            status_code=500,
            detail="Failed to delete conversation.",
        ) from exc

    return {"message": "Conversation deleted.", "conversation_id": conversation_id}


# -------------------------
# RAG question-answering endpoint
# -------------------------
@app.post("/rag/ask")
def ask_rag(
    request: RAGQuestionRequest,
    db: Session = Depends(get_db),
):
    try:
        result = answer_question(
            db=db,
            question=request.question,
            top_k=request.top_k,
            document_ids=request.document_ids,
        )
        conversation = Conversation(
            title=request.question.strip()[:80],
            question=result["question"],
            answer=result["answer"],
            sources=[
                {key: value for key, value in source.items() if key != "text"}
                for source in result["sources"]
            ],
            generation_status=result.get("generation_status", "generated"),
        )
        db.add(conversation)
        db.flush()
        financial_analysis = result.get("financial_analysis")
        if (
            financial_analysis
            and financial_analysis.get("available")
            and financial_analysis.get("records")
        ):
            source_references = [
                {
                    key: source[key]
                    for key in (
                        "source_id",
                        "chunk_id",
                        "document_id",
                        "filename",
                        "page_number",
                        "chunk_index",
                        "similarity_score",
                        "context_only",
                    )
                    if key in source
                }
                for source in financial_analysis.get("source_references", [])
            ]
            dataset = FinancialAnalysisDataset(
                conversation_id=conversation.id,
                title=financial_analysis["title"],
                original_question=result["question"],
                analysis_type=financial_analysis["analysis_type"],
                document_ids=financial_analysis.get("document_ids", []),
                extracted_records=financial_analysis["records"],
                calculated_results=financial_analysis.get("calculated_results", []),
                source_references=source_references,
                warnings=financial_analysis.get("warnings", []),
            )
            db.add(dataset)
            db.flush()
            financial_analysis["dataset_id"] = dataset.id
        db.commit()
        db.refresh(conversation)
        result["conversation_id"] = conversation.id
        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        db.rollback()
        # Keep detailed errors in server logs, not in API responses.
        logger.exception("RAG answer generation failed")

        raise HTTPException(
            status_code=502,
            detail="RAG answer generation failed. Check server logs.",
        ) from exc
