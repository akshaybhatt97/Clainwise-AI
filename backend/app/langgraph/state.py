from __future__ import annotations

import operator
from datetime import datetime, timezone
from typing import Any, Optional

from typing_extensions import Annotated, TypedDict

from app.agents.state import ClaimAdjudicationState
from app.schemas.claim import ClaimResponse
from app.schemas.member import MemberResponse
from app.schemas.provider import ProviderResponse
from app.schemas.workflow import (
    AdjudicationDecisionPayload,
    AuditEvent,
    JudgeEvaluationPayload,
    PolicyEvidenceSnippet,
    RuleResult,
    WorkflowNodeResult,
    WorkflowTraceEntry,
)


AppendOnlyDictList = Annotated[list[dict[str, Any]], operator.add]
AppendOnlyStringList = Annotated[list[str], operator.add]


class ClaimAdjudicationGraphState(TypedDict, total=False):
    claim_id: str
    run_id: str
    thread_id: str
    invocation_id: Optional[str]
    runtime_environment: Optional[str]

    claim: Optional[dict[str, Any]]
    member: Optional[dict[str, Any]]
    provider: Optional[dict[str, Any]]

    intake_result: Optional[dict[str, Any]]
    eligibility_result: Optional[dict[str, Any]]
    provider_result: Optional[dict[str, Any]]
    policy_evidence: AppendOnlyDictList
    evidence_candidates: AppendOnlyDictList
    selected_evidence_candidate_ids: AppendOnlyStringList
    evidence_reference_ids: AppendOnlyStringList
    retrieval_trace: AppendOnlyDictList
    evidence_scoring_result: Optional[dict[str, Any]]
    rule_results: Optional[dict[str, Any]]
    adjudication_decision: Optional[dict[str, Any]]
    readiness_score: Optional[dict[str, Any]]
    judge_evaluation: Optional[dict[str, Any]]
    policy_guardrail_result: Optional[dict[str, Any]]
    routing_decision: Optional[dict[str, Any]]
    human_review: Optional[dict[str, Any]]

    workflow_trace: AppendOnlyDictList
    audit_events: AppendOnlyDictList
    errors: AppendOnlyDictList
    current_node: Optional[str]
    next_action: Optional[str]

    requires_human_review: bool
    interrupt_payload: Optional[dict[str, Any]]
    resumed_from_human_review: bool

    # Compatibility field used by the current workflow response assembly.
    node_results: AppendOnlyDictList


ClaimWorkflowState = ClaimAdjudicationGraphState


def create_initial_state(
    claim_id: str,
    run_id: str,
    thread_id: str,
    invocation_id: Optional[str] = None,
    runtime_environment: Optional[str] = None,
) -> ClaimAdjudicationGraphState:
    return ClaimAdjudicationGraphState(
        claim_id=claim_id,
        run_id=run_id,
        thread_id=thread_id,
        invocation_id=invocation_id,
        runtime_environment=runtime_environment,
        claim=None,
        member=None,
        provider=None,
        intake_result=None,
        eligibility_result=None,
        provider_result=None,
        policy_evidence=[],
        evidence_candidates=[],
        selected_evidence_candidate_ids=[],
        evidence_reference_ids=[],
        retrieval_trace=[],
        evidence_scoring_result=None,
        rule_results=None,
        adjudication_decision=None,
        readiness_score=None,
        judge_evaluation=None,
        policy_guardrail_result=None,
        routing_decision=None,
        human_review=None,
        workflow_trace=[],
        audit_events=[],
        errors=[],
        current_node=None,
        next_action=None,
        requires_human_review=False,
        interrupt_payload=None,
        resumed_from_human_review=False,
        node_results=[],
    )


def append_trace(
    state: ClaimAdjudicationGraphState,
    node_name: str,
    status: str,
    summary: str,
    details: Optional[dict[str, Any]] = None,
    score: Optional[dict[str, Any]] = None,
) -> ClaimAdjudicationGraphState:
    trace_entry = {
        "node": node_name,
        "status": status,
        "summary": summary,
        "details": details or {},
        "score": score,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    state.setdefault("workflow_trace", []).append(trace_entry)
    state["current_node"] = node_name
    return state


def append_audit_event(
    state: ClaimAdjudicationGraphState,
    event_type: str,
    payload: dict[str, Any],
) -> ClaimAdjudicationGraphState:
    event = {
        "event_type": event_type,
        "payload": payload,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    state.setdefault("audit_events", []).append(event)
    return state


def serialize_runtime_state(runtime_state: ClaimAdjudicationState) -> ClaimAdjudicationGraphState:
    routing_decision = None
    if runtime_state.next_action is not None:
        routing_decision = {
            "route": runtime_state.next_action,
            "claim_status": runtime_state.claim.status.value,
        }

    requires_human_review = runtime_state.next_action == "HUMAN_REVIEW_REQUIRED"
    if runtime_state.judge_evaluation is not None:
        requires_human_review = (
            requires_human_review or runtime_state.judge_evaluation.requires_human_review
        )

    evidence_reference_ids = [
        str(item.source_file)
        for item in runtime_state.retrieved_policy_evidence
        if getattr(item, "source_file", None)
    ]

    return ClaimAdjudicationGraphState(
        claim_id=runtime_state.claim.claim_id,
        run_id=runtime_state.claim.claim_id,
        thread_id=f"claim-{runtime_state.claim.claim_id}",
        claim=runtime_state.claim.model_dump(mode="json"),
        member=(
            runtime_state.member.model_dump(mode="json")
            if runtime_state.member is not None
            else None
        ),
        provider=(
            runtime_state.provider.model_dump(mode="json")
            if runtime_state.provider is not None
            else None
        ),
        intake_result=_extract_node_result(runtime_state, "Claim Intake Agent"),
        eligibility_result=_extract_node_result(runtime_state, "Eligibility Agent"),
        provider_result=_extract_node_result(runtime_state, "Provider Network Agent"),
        policy_evidence=[
            item.model_dump(mode="json") for item in runtime_state.retrieved_policy_evidence
        ],
        evidence_reference_ids=evidence_reference_ids,
        rule_results={
            "items": [item.model_dump(mode="json") for item in runtime_state.rule_results]
        },
        adjudication_decision=(
            runtime_state.adjudication_decision.model_dump(mode="json")
            if runtime_state.adjudication_decision is not None
            else None
        ),
        readiness_score=None,
        judge_evaluation=(
            runtime_state.judge_evaluation.model_dump(mode="json")
            if runtime_state.judge_evaluation is not None
            else None
        ),
        routing_decision=routing_decision,
        human_review=None,
        workflow_trace=[item.model_dump(mode="json") for item in runtime_state.workflow_trace],
        audit_events=[item.model_dump(mode="json") for item in runtime_state.audit_events],
        errors=[],
        current_node=(
            runtime_state.workflow_trace[-1].node if runtime_state.workflow_trace else None
        ),
        next_action=runtime_state.next_action,
        requires_human_review=requires_human_review,
        interrupt_payload=(
            routing_decision if requires_human_review and routing_decision is not None else None
        ),
        resumed_from_human_review=False,
        node_results=[item.model_dump(mode="json") for item in runtime_state.node_results],
    )


def deserialize_graph_state(graph_state: ClaimAdjudicationGraphState) -> ClaimAdjudicationState:
    claim_payload = graph_state.get("claim")
    if claim_payload is None:
        raise ValueError("Graph state is missing claim data.")

    rule_items = []
    if graph_state.get("rule_results") is not None:
        rule_items = graph_state.get("rule_results", {}).get("items", [])

    node_result_items = graph_state.get("node_results", [])

    return ClaimAdjudicationState(
        claim=ClaimResponse.model_validate(claim_payload),
        member=(
            MemberResponse.model_validate(graph_state["member"])
            if graph_state.get("member") is not None
            else None
        ),
        provider=(
            ProviderResponse.model_validate(graph_state["provider"])
            if graph_state.get("provider") is not None
            else None
        ),
        retrieved_policy_evidence=[
            PolicyEvidenceSnippet.model_validate(item)
            for item in graph_state.get("policy_evidence", [])
        ],
        rule_results=[RuleResult.model_validate(item) for item in rule_items],
        adjudication_decision=(
            AdjudicationDecisionPayload.model_validate(graph_state["adjudication_decision"])
            if graph_state.get("adjudication_decision") is not None
            else None
        ),
        judge_evaluation=(
            JudgeEvaluationPayload.model_validate(graph_state["judge_evaluation"])
            if graph_state.get("judge_evaluation") is not None
            else None
        ),
        next_action=graph_state.get("next_action"),
        audit_events=[
            _coerce_audit_event(item, claim_payload["claim_id"])
            for item in graph_state.get("audit_events", [])
        ],
        node_results=[
            WorkflowNodeResult.model_validate(item) for item in node_result_items
        ],
        workflow_trace=[
            _coerce_trace_entry(item) for item in graph_state.get("workflow_trace", [])
        ],
    )


def _extract_node_result(
    runtime_state: ClaimAdjudicationState,
    node_name: str,
) -> Optional[dict[str, Any]]:
    for item in runtime_state.node_results:
        if item.name == node_name:
            return item.model_dump(mode="json")
    return None


def _coerce_audit_event(item: dict[str, Any], claim_id: str) -> AuditEvent:
    if {"node_name", "status", "message", "payload", "created_at"} <= set(item.keys()):
        return AuditEvent.model_validate(item)

    return AuditEvent.model_validate(
        {
            "node_name": item.get("event_type", "UNKNOWN"),
            "status": item.get("status", "completed"),
            "message": item.get("summary", item.get("event_type", "Audit event recorded")),
            "payload": item.get("payload", {}),
            "created_at": item.get("created_at", datetime.now(timezone.utc).isoformat()),
            "claim_id": claim_id,
        }
    )


def _coerce_trace_entry(item: dict[str, Any]) -> WorkflowTraceEntry:
    timestamp = item.get("timestamp")
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()

    return WorkflowTraceEntry.model_validate(
        {
            "node": item.get("node", item.get("node_name", "Unknown Node")),
            "status": item.get("status", "completed"),
            "summary": item.get("summary", item.get("message", "")),
            "details": item.get("details", {}),
            "timestamp": timestamp,
        }
    )
