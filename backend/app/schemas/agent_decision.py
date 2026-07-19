from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.models.enums import RecommendationType
from app.schemas.common import AmountType, DateTimeType, JSONValue, ORMBaseModel


class AgentDecisionBase(ORMBaseModel):
    claim_id: str
    recommendation: RecommendationType
    approved_amount: Optional[AmountType] = None
    denied_amount: Optional[AmountType] = None
    confidence: float = Field(..., ge=0, le=1)
    reason_code: str = Field(..., examples=["POLICY_MATCH"])
    explanation: str
    evidence: JSONValue = Field(default_factory=list)


class AgentDecisionCreate(AgentDecisionBase):
    pass


class AgentDecisionResponse(AgentDecisionBase):
    id: int
    created_at: DateTimeType
