from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class EvidenceCandidate(Base):
    __tablename__ = "evidence_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), index=True)
    run_id: Mapped[str] = mapped_column(String(128), index=True)
    retrieval_trace_id: Mapped[int] = mapped_column(
        ForeignKey("evidence_retrieval_traces.id"),
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(64), default="POLICY_DOCUMENT")
    source_title: Mapped[str] = mapped_column(String, default="")
    source_section: Mapped[str] = mapped_column(String, default="General")
    excerpt: Mapped[str] = mapped_column(String, default="")
    bedrock_score: Mapped[Optional[float]] = mapped_column(nullable=True)
    bedrock_vector_score: Mapped[int] = mapped_column(Integer, default=0)
    code_match_score: Mapped[int] = mapped_column(Integer, default=0)
    metadata_match_score: Mapped[int] = mapped_column(Integer, default=0)
    policy_version_score: Mapped[int] = mapped_column(Integer, default=0)
    source_authority_score: Mapped[int] = mapped_column(Integer, default=0)
    final_relevance_score: Mapped[int] = mapped_column(Integer, default=0)
    evidence_strength: Mapped[str] = mapped_column(String(32), default="REJECTED")
    selected_for_decision: Mapped[bool] = mapped_column(Boolean, default=False)
    rejection_reason: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    location_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    claim: Mapped["Claim"] = relationship(back_populates="evidence_candidates")
    retrieval_trace: Mapped["EvidenceRetrievalTrace"] = relationship(back_populates="candidates")
