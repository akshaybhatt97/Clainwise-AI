from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


class NodeStatus(str, Enum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class NodeType(str, Enum):
    CLAIM_INTAKE = "CLAIM_INTAKE"
    ELIGIBILITY = "ELIGIBILITY"
    PROVIDER_NETWORK = "PROVIDER_NETWORK"
    POLICY_RETRIEVAL = "POLICY_RETRIEVAL"
    RULE_CHECK = "RULE_CHECK"
    ADJUDICATION = "ADJUDICATION"
    SCORING = "SCORING"
    JUDGE = "JUDGE"
    POLICY_GUARDRAIL = "POLICY_GUARDRAIL"
    HUMAN_REVIEW_ROUTER = "HUMAN_REVIEW_ROUTER"
    HUMAN_REVIEW_INTERRUPT = "HUMAN_REVIEW_INTERRUPT"
    AUDIT_LOGGER = "AUDIT_LOGGER"


CLAIM_INTAKE_NODE = "claim_intake"
ELIGIBILITY_NODE = "eligibility"
PROVIDER_NETWORK_NODE = "provider_network"
POLICY_RETRIEVAL_NODE = "policy_retrieval"
RULE_CHECK_NODE = "rule_check"
ADJUDICATION_NODE = "adjudication"
SCORING_NODE = "scoring"
JUDGE_NODE = "judge"
POLICY_GUARDRAIL_NODE = "policy_guardrail"
HUMAN_ROUTER_NODE = "human_router"
HUMAN_REVIEW_INTERRUPT_NODE = "human_review_interrupt"
AUDIT_LOGGER_NODE = "audit_logger"

WORKFLOW_NODE_SEQUENCE = [
    CLAIM_INTAKE_NODE,
    ELIGIBILITY_NODE,
    PROVIDER_NETWORK_NODE,
    POLICY_RETRIEVAL_NODE,
    RULE_CHECK_NODE,
    ADJUDICATION_NODE,
    SCORING_NODE,
    JUDGE_NODE,
    POLICY_GUARDRAIL_NODE,
    HUMAN_ROUTER_NODE,
    HUMAN_REVIEW_INTERRUPT_NODE,
    AUDIT_LOGGER_NODE,
]

GraphConfig = dict[str, Any]


def make_node_trace(
    node_name: str,
    node_type: str,
    status: str,
    summary: str,
    input_snapshot: Optional[dict[str, Any]] = None,
    output_snapshot: Optional[dict[str, Any]] = None,
    evidence_used: Optional[list[Any]] = None,
    rule_results: Optional[dict[str, Any]] = None,
    score: Optional[float] = None,
    score_breakdown: Optional[dict[str, Any]] = None,
    scoring_method: str = "NONE",
    error_message: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "node": node_name,
        "node_type": node_type,
        "status": status,
        "summary": summary,
        "input_snapshot": input_snapshot or {},
        "output_snapshot": output_snapshot or {},
        "evidence_used": evidence_used or [],
        "rule_results": rule_results or {},
        "score": score,
        "score_breakdown": score_breakdown or {},
        "scoring_method": scoring_method,
        "error_message": error_message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
