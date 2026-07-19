from __future__ import annotations

from pydantic import Field

from app.models.enums import JudgeVerdict
from app.schemas.common import DateTimeType, JSONValue, ORMBaseModel


class JudgeEvaluationBase(ORMBaseModel):
    claim_id: str
    verdict: JudgeVerdict
    score: float = Field(..., ge=0, le=100)
    hallucination_detected: bool = False
    policy_evidence_used_correctly: bool = True
    issues: JSONValue = Field(default_factory=list)
    requires_human_review: bool = True
    judge_summary: str = ""
    summary_source: str = "DETERMINISTIC_TEMPLATE"
    llm_used: bool = False
    fallback_used: bool = True


class JudgeEvaluationCreate(JudgeEvaluationBase):
    pass


class JudgeEvaluationResponse(JudgeEvaluationBase):
    id: int
    created_at: DateTimeType
