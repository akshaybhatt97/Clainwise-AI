from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import ClaimStatus


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("members.member_id"), index=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.provider_id"), index=True)
    procedure_code: Mapped[str] = mapped_column(String(32), index=True)
    diagnosis_code: Mapped[str] = mapped_column(String(32), index=True)
    billed_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    date_of_service: Mapped[date] = mapped_column(Date)
    place_of_service: Mapped[str] = mapped_column(String(128))
    prior_auth_required: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[ClaimStatus] = mapped_column(Enum(ClaimStatus), default=ClaimStatus.PENDING, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    member: Mapped["Member"] = relationship(back_populates="claims")
    provider: Mapped["Provider"] = relationship(back_populates="claims")
    agent_decisions: Mapped[list["AgentDecision"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    judge_evaluations: Mapped[list["JudgeEvaluation"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    human_reviews: Mapped[list["HumanReview"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    retrieval_traces: Mapped[list["EvidenceRetrievalTrace"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    evidence_candidates: Mapped[list["EvidenceCandidate"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
