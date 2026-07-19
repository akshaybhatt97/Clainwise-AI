from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import Field

from app.schemas.common import ORMBaseModel


class HumanReviewResumePayload(ORMBaseModel):
    final_decision: Literal["APPROVED", "DENIED", "ADJUSTED", "REQUEST_INFO"]
    final_approved_amount: Optional[float] = None
    reviewer_comment: str
    reviewer_name: str
    override_reason_category: Optional[str] = None


class LangGraphRunStartResponse(ORMBaseModel):
    claim_id: str
    run_id: str
    thread_id: str
    status: Literal["COMPLETED", "WAITING_FOR_HUMAN_REVIEW"]
    recommendation: Optional[dict[str, Any]] = None
    readiness_score: Optional[dict[str, Any]] = None
    judge_evaluation: Optional[dict[str, Any]] = None
    routing_decision: Optional[dict[str, Any]] = None
    interrupt: Optional[dict[str, Any]] = None


class LangGraphRunSummary(ORMBaseModel):
    run_id: str
    thread_id: Optional[str] = None
    status: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    recommendation: Optional[str] = None
    readiness_score: Optional[float] = None
    judge_score: Optional[float] = None
    requires_human_review: Optional[bool] = None


class LangGraphRunDetailResponse(ORMBaseModel):
    claim_id: str
    run_id: str
    thread_id: Optional[str] = None
    status: str
    state_summary: Optional[dict[str, Any]] = None
    workflow_trace: list[dict[str, Any]] = Field(default_factory=list)
    evidence_lineage: list[Any] = Field(default_factory=list)
    readiness_score: Optional[dict[str, Any]] = None
    judge_evaluation: Optional[dict[str, Any]] = None
    audit_logs: list[dict[str, Any]] = Field(default_factory=list)
    human_review: Optional[dict[str, Any]] = None
    responsibility_boundary: Optional[dict[str, Any]] = None


class LangGraphRunStateResponse(ORMBaseModel):
    claim_id: str
    run_id: str
    thread_id: Optional[str] = None
    status: str
    state: Optional[dict[str, Any]] = None
