from __future__ import annotations

from time import perf_counter

from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.services.observability_service import (
    elapsed_ms,
    emit_observability_event,
    metadata_from_state,
    start_timer,
)
from app.services.policy_guardrail_service import validate_agent_output_policy


def policy_guardrail_node(state: ClaimAdjudicationGraphState) -> dict:
    node_started_at = start_timer()
    claim_id = state["claim_id"]
    adjudication_decision = state.get("adjudication_decision") or {}
    readiness_score = state.get("readiness_score") or {}
    judge_evaluation = state.get("judge_evaluation") or {}
    rule_results = state.get("rule_results") or {}
    evidence_scoring_result = state.get("evidence_scoring_result")

    emit_observability_event(
        "NODE_STARTED",
        metadata_from_state(
            state,
            extra={
                "node": "Policy Guardrail",
                "recommendation": adjudication_decision.get("recommendation"),
            },
        ),
    )

    guardrail_result = validate_agent_output_policy(
        adjudication_decision=adjudication_decision,
        readiness_score=readiness_score,
        judge_evaluation=judge_evaluation,
        rule_results=rule_results,
        evidence_scoring_result=evidence_scoring_result,
    )

    routing_decision = dict(state.get("routing_decision") or {})
    reasons = list(routing_decision.get("reasons", []))

    if guardrail_result["forced_human_review"]:
        reasons.append("policy_guardrail_requires_human_review")
        reasons.extend(
            violation["code"].lower()
            for violation in guardrail_result["violations"]
        )

    routing_decision.update(
        {
            "reasons": list(dict.fromkeys(reasons)),
            "routing_reasons": list(dict.fromkeys(reasons)),
            "policy_guardrail_result": guardrail_result,
        }
    )

    summary = (
        "Policy guardrail checks passed."
        if guardrail_result["policy_passed"]
        else "Policy guardrail checks detected violations and forced human review."
    )
    trace_item = make_node_trace(
        node_name="Policy Guardrail",
        node_type=NodeType.POLICY_GUARDRAIL.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "recommendation": adjudication_decision.get("recommendation"),
            "readiness_score": readiness_score.get("total_score"),
            "judge_verdict": judge_evaluation.get("verdict"),
        },
        output_snapshot=guardrail_result,
        evidence_used=list((evidence_scoring_result or {}).get("selected_evidence", [])),
        rule_results=rule_results,
        scoring_method="DETERMINISTIC_POLICY_GUARDRAIL",
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Policy Guardrail",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )

    audit_events: list[dict] = []
    if not guardrail_result["policy_passed"]:
        emit_observability_event(
            "POLICY_VIOLATION_DETECTED",
            metadata_from_state(
                state,
                total_latency_ms=elapsed_ms(node_started_at),
                error_count=len(guardrail_result["violations"]),
                fallback_used=False,
                human_review_required=True,
                extra={
                    "node": "Policy Guardrail",
                    "violations": guardrail_result["violations"],
                },
            ),
        )
        audit_events = append_audit_event(
            {"audit_events": audit_events},
            event_type="POLICY_VIOLATION_DETECTED",
            payload={
                "claim_id": claim_id,
                "violations": guardrail_result["violations"],
                "forced_human_review": guardrail_result["forced_human_review"],
            },
        )["audit_events"]

    audit_state = append_audit_event(
        {"audit_events": audit_events},
        event_type="POLICY_GUARDRAIL_COMPLETED",
        payload={
            "claim_id": claim_id,
            "policy_passed": guardrail_result["policy_passed"],
            "violation_count": len(guardrail_result["violations"]),
            "forced_human_review": guardrail_result["forced_human_review"],
        },
    )

    emit_observability_event(
        "NODE_COMPLETED",
        metadata_from_state(
            state,
            total_latency_ms=elapsed_ms(node_started_at),
            error_count=len(guardrail_result["violations"]),
            human_review_required=(
                state.get("requires_human_review", False)
                or guardrail_result["forced_human_review"]
            ),
            extra={
                "node": "Policy Guardrail",
                "policy_passed": guardrail_result["policy_passed"],
            },
        ),
    )

    return {
        "current_node": "Policy Guardrail",
        "routing_decision": routing_decision,
        "requires_human_review": (
            state.get("requires_human_review", False)
            or guardrail_result["forced_human_review"]
        ),
        "next_action": (
            "HUMAN_REVIEW_REQUIRED"
            if state.get("requires_human_review", False)
            or guardrail_result["forced_human_review"]
            else state.get("next_action")
        ),
        "policy_guardrail_result": guardrail_result,
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }
