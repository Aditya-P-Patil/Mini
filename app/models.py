from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector
from app.database import Base


class Document(Base):
    __tablename__="documents"

    id: Mapped[int]=mapped_column(primary_key=True, index=True)
    filename: Mapped[str]=mapped_column(String(255), nullable=False)
    content_type: Mapped[str]=mapped_column(String(100), default="application/pdf")
    page_count: Mapped[int]=mapped_column(Integer, default=0)
    uploaded_at: Mapped[datetime]=mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    pages: Mapped[list["DocumentPage"]]=relationship(
        back_populates="document",
        cascade="all, delete-orphan"
    )


class DocumentPage(Base):
    __tablename__="document_pages"

    id: Mapped[int]=mapped_column(primary_key=True, index=True)
    document_id: Mapped[int]=mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    page_number: Mapped[int]=mapped_column(Integer, nullable=False)
    text: Mapped[str]=mapped_column(Text, nullable=False)


    document: Mapped["Document"]=relationship(back_populates="pages")



class DocumentChunk(Base):
    __tablename__="document_chunks"

    __table_args__=(
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_document_chunk_index"
        ),
    )

    id: Mapped[int]=mapped_column(primary_key=True, index=True)
    document_id: Mapped[int]=mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    page_number: Mapped[int]=mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int]=mapped_column(Integer, nullable=False)
    text: Mapped[str]=mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(768),
        nullable=True
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    generation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="generated",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    financial_dataset: Mapped["FinancialAnalysisDataset | None"] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        uselist=False,
    )


class FinancialAnalysisDataset(Base):
    __tablename__ = "financial_analysis_datasets"

    __table_args__ = (
        UniqueConstraint("conversation_id", name="uq_financial_dataset_conversation"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_question: Mapped[str] = mapped_column(Text, nullable=False)
    analysis_type: Mapped[str] = mapped_column(String(64), nullable=False)
    document_ids: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    extracted_records: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    calculated_results: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    source_references: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    conversation: Mapped["Conversation"] = relationship(
        back_populates="financial_dataset",
    )


class FinancialFact(Base):
    __tablename__ = "financial_facts"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "fact_fingerprint",
            name="uq_financial_fact_document_fingerprint",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fact_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    document_version: Mapped[str] = mapped_column(String(64), nullable=False)
    extraction_version: Mapped[str] = mapped_column(String(32), nullable=False)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    ticker: Mapped[str | None] = mapped_column(String(16), nullable=True)
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    original_metric_label: Mapped[str] = mapped_column(String(200), nullable=False)
    reporting_period: Mapped[str] = mapped_column(String(100), nullable=False)
    fiscal_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fiscal_quarter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_type: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[str | None] = mapped_column(String(16), nullable=True)
    period_end: Mapped[str | None] = mapped_column(String(16), nullable=True)
    period_duration_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reported_value: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_value: Mapped[Decimal] = mapped_column(Numeric(38, 10), nullable=False)
    currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    currency_resolution_method: Mapped[str | None] = mapped_column(String(48), nullable=True)
    currency_evidence: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    original_unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scale: Mapped[Decimal] = mapped_column(Numeric(38, 10), nullable=False, default=1)
    segment: Mapped[str | None] = mapped_column(String(120), nullable=True)
    geographic_scope: Mapped[str | None] = mapped_column(String(120), nullable=True)
    statement_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    record_role: Mapped[str] = mapped_column(String(32), nullable=False, default="primary")
    supporting_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_references: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
