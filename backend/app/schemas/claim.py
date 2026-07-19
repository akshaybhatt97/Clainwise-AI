from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.models.enums import ClaimStatus
from app.models.enums import RecommendationType
from app.schemas.agent_decision import AgentDecisionResponse
from app.schemas.audit_log import AuditLogResponse
from app.schemas.common import AmountType, DateTimeType, DateType, ORMBaseModel
from app.schemas.human_review import HumanReviewResponse
from app.schemas.judge_evaluation import JudgeEvaluationResponse
from app.schemas.member import MemberResponse
from app.schemas.provider import ProviderResponse


class ClaimBase(ORMBaseModel):
    claim_id: str = Field(..., examples=["CLM-1001"])
    member_id: str = Field(..., examples=["MBR-1001"])
    provider_id: str = Field(..., examples=["PRV-4455"])
    procedure_code: str = Field(..., examples=["99213"])
    diagnosis_code: str = Field(..., examples=["J20.9"])
    billed_amount: AmountType = Field(..., ge=0)
    date_of_service: DateType
    place_of_service: str = Field(..., examples=["Outpatient Clinic"])
    prior_auth_required: bool = False
    status: ClaimStatus = ClaimStatus.PENDING


class ClaimCreate(ClaimBase):
    pass


class ClaimUpdate(ORMBaseModel):
    procedure_code: Optional[str] = None
    diagnosis_code: Optional[str] = None
    billed_amount: Optional[AmountType] = Field(default=None, ge=0)
    date_of_service: Optional[DateType] = None
    place_of_service: Optional[str] = None
    prior_auth_required: Optional[bool] = None
    status: Optional[ClaimStatus] = None


class ClaimResponse(ClaimBase):
    id: int
    created_at: DateTimeType
    updated_at: DateTimeType
    member: Optional[MemberResponse] = None
    provider: Optional[ProviderResponse] = None


class ClaimSummary(ORMBaseModel):
    id: int
    claim_id: str
    member_id: str
    provider_id: str
    billed_amount: AmountType
    date_of_service: DateType
    status: ClaimStatus
    created_at: DateTimeType
    updated_at: DateTimeType


class ClaimListItem(ORMBaseModel):
    claim_id: str
    member_id: str
    provider_id: str
    billed_amount: AmountType
    status: ClaimStatus
    date_of_service: DateType
    latest_ai_recommendation: Optional[RecommendationType] = None
    latest_judge_score: Optional[float] = None
    requires_human_review: Optional[bool] = None


class ClaimDetailResponse(ORMBaseModel):
    claim: ClaimResponse
    member: Optional[MemberResponse] = None
    provider: Optional[ProviderResponse] = None
    latest_agent_decision: Optional[AgentDecisionResponse] = None
    latest_judge_evaluation: Optional[JudgeEvaluationResponse] = None
    human_review: Optional[HumanReviewResponse] = None
    audit_logs: list[AuditLogResponse] = Field(default_factory=list)
