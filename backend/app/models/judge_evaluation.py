from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, JSON, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import JudgeVerdict


class JudgeEvaluation(Base):
    __tablename__ = "judge_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), index=True)
    verdict: Mapped[JudgeVerdict] = mapped_column(Enum(JudgeVerdict), index=True)
    score: Mapped[float] = mapped_column()
    hallucination_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    policy_evidence_used_correctly: Mapped[bool] = mapped_column(Boolean, default=True)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    claim: Mapped["Claim"] = relationship(back_populates="judge_evaluations")
