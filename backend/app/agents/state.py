from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.claim import ClaimResponse
from app.schemas.member import MemberResponse
from app.schemas.provider import ProviderResponse
from app.schemas.workflow import (
    AdjudicationDecisionPayload,
    AuditEvent,
    JudgeEvaluationPayload,
    PolicyEvidenceSnippet,
    RuleResult,
    WorkflowTraceEntry,
    WorkflowNodeResult,
)


class ClaimAdjudicationState(BaseModel):
    claim: ClaimResponse
    member: Optional[MemberResponse] = None
    provider: Optional[ProviderResponse] = None
    retrieved_policy_evidence: list[PolicyEvidenceSnippet] = Field(default_factory=list)
    rule_results: list[RuleResult] = Field(default_factory=list)
    adjudication_decision: Optional[AdjudicationDecisionPayload] = None
    judge_evaluation: Optional[JudgeEvaluationPayload] = None
    next_action: Optional[str] = None
    audit_events: list[AuditEvent] = Field(default_factory=list)
    node_results: list[WorkflowNodeResult] = Field(default_factory=list)
    workflow_trace: list[WorkflowTraceEntry] = Field(default_factory=list)
