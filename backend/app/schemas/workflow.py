from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ClaimStatus, JudgeVerdict, RecommendationType
from app.schemas.claim import ClaimResponse
from app.schemas.member import MemberResponse
from app.schemas.provider import ProviderResponse


class WorkflowBaseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WorkflowRequest(BaseModel):
    claim_id: str = Field(..., examples=["CLM-1001"])
    include_documents: bool = True


class PolicyEvidenceSnippet(WorkflowBaseModel):
    document_title: str
    document_type: str
    version: str
    section: str
    source_file: str
    matched_on: list[str]
    snippet: str
    relevance_score: float


class RuleResult(WorkflowBaseModel):
    rule_name: str
    passed: bool
    severity: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class AdjudicationDecisionPayload(WorkflowBaseModel):
    claim_id: str
    recommendation: RecommendationType
    approved_amount: Decimal
    denied_amount: Decimal
    confidence: float
    reason_code: str
    explanation: str
    evidence: list[dict[str, Any]] = Field(default_factory=list)


class JudgeEvaluationPayload(WorkflowBaseModel):
    claim_id: str
    verdict: JudgeVerdict
    score: float
    hallucination_detected: bool
    policy_evidence_used_correctly: bool
    issues: list[str] = Field(default_factory=list)
    requires_human_review: bool


class AuditEvent(WorkflowBaseModel):
    node_name: str
    status: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class WorkflowNodeResult(WorkflowBaseModel):
    name: str
    status: str
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class WorkflowTraceEntry(WorkflowBaseModel):
    node: str
    status: str
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: Optional[datetime] = None


class WorkflowResponse(WorkflowBaseModel):
    claim: ClaimResponse
    member: Optional[MemberResponse] = None
    provider: Optional[ProviderResponse] = None
    retrieved_policy_evidence: list[PolicyEvidenceSnippet] = Field(default_factory=list)
    rule_results: list[RuleResult] = Field(default_factory=list)
    adjudication_decision: AdjudicationDecisionPayload
    judge_evaluation: JudgeEvaluationPayload
    next_action: str
    route: str
    audit_events: list[AuditEvent] = Field(default_factory=list)
    node_results: list[WorkflowNodeResult] = Field(default_factory=list)
    workflow_trace: list[WorkflowTraceEntry] = Field(default_factory=list)
    overall_status: ClaimStatus
