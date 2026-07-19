from __future__ import annotations

from typing import Optional
from typing import Literal

from pydantic import Field

from app.schemas.common import AmountType, DateTimeType, ORMBaseModel


class HumanReviewBase(ORMBaseModel):
    claim_id: str
    final_decision: str = Field(..., examples=["APPROVED"])
    final_approved_amount: Optional[AmountType] = None
    reviewer_comment: str
    reviewer_name: str = Field(..., examples=["Avery Johnson"])


class HumanReviewCreate(HumanReviewBase):
    pass


class HumanReviewSubmit(ORMBaseModel):
    final_decision: Literal["APPROVED", "DENIED", "ADJUSTED"]
    final_approved_amount: Optional[AmountType] = None
    reviewer_comment: str
    reviewer_name: str = Field(..., examples=["Avery Johnson"])


class HumanReviewResponse(HumanReviewBase):
    id: int
    human_overrode_ai: bool
    approved_amount_delta: Optional[AmountType] = None
    created_at: DateTimeType
