from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class EvidenceRetrievalTrace(Base):
    __tablename__ = "evidence_retrieval_traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), index=True)
    run_id: Mapped[str] = mapped_column(String(128), index=True)
    query_text: Mapped[str] = mapped_column(String, default="")
    structured_query_json: Mapped[dict] = mapped_column(JSON, default=dict)
    retrieval_method: Mapped[str] = mapped_column(String(64), index=True)
    knowledge_base_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    top_k: Mapped[int] = mapped_column(Integer, default=0)
    retrieved_count: Mapped[int] = mapped_column(Integer, default=0)
    selected_count: Mapped[int] = mapped_column(Integer, default=0)
    strong_count: Mapped[int] = mapped_column(Integer, default=0)
    moderate_count: Mapped[int] = mapped_column(Integer, default=0)
    weak_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    error_message: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    claim: Mapped["Claim"] = relationship(back_populates="retrieval_traces")
    candidates: Mapped[list["EvidenceCandidate"]] = relationship(
        back_populates="retrieval_trace",
        cascade="all, delete-orphan",
    )
