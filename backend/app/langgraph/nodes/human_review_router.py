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


def human_review_router_node(state: ClaimAdjudicationGraphState) -> dict:
    node_started_at = start_timer()
    adjudication_decision = state.get("adjudication_decision") or {}
    readiness_score = state.get("readiness_score") or {}
    judge_evaluation = state.get("judge_evaluation") or {}
    claim_id = state["claim_id"]

    routing_decision = dict(state.get("routing_decision") or {})
    reasons = list(
        routing_decision.get("routing_reasons")
        or routing_decision.get("reasons")
        or []
    )
    requires_human_review = bool(state.get("requires_human_review", False))

    emit_observability_event(
        "NODE_STARTED",
        metadata_from_state(
            state,
            extra={
                "node": "Human Review Router",
                "recommendation": adjudication_decision.get("recommendation"),
            },
        ),
    )

    if adjudication_decision.get("human_review_recommended", False):
        requires_human_review = True
        reasons.append("adjudication_recommended_human_review")
    if readiness_score.get("requires_human_review", False):
        requires_human_review = True
        reasons.extend(readiness_score.get("routing_reasons", []))
    if judge_evaluation.get("requires_human_review", False):
        requires_human_review = True
        reasons.append(f"judge_verdict:{judge_evaluation.get('verdict')}")

    route = "HUMAN_REVIEW_REQUIRED" if requires_human_review else "AUTO_READY"
    routing_decision = {
        "route": route,
        "requires_human_review": requires_human_review,
        "reasons": list(dict.fromkeys(reasons)),
        "routing_reasons": list(dict.fromkeys(reasons)),
    }

    summary = (
        "Claim was routed to human review."
        if requires_human_review
        else "Claim is ready to proceed without human review."
    )
    trace_item = make_node_trace(
        node_name="Human Review Router",
        node_type=NodeType.HUMAN_REVIEW_ROUTER.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "recommendation": adjudication_decision.get("recommendation"),
            "readiness_requires_human_review": readiness_score.get("requires_human_review"),
            "judge_requires_human_review": judge_evaluation.get("requires_human_review"),
        },
        output_snapshot=routing_decision,
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Human Review Router",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="HUMAN_REVIEW_ROUTER_COMPLETED",
        payload={"claim_id": claim_id, "routing_decision": routing_decision},
    )

    if requires_human_review:
        emit_observability_event(
            "HUMAN_REVIEW_REQUIRED",
            metadata_from_state(
                state,
                total_latency_ms=elapsed_ms(node_started_at),
                human_review_required=True,
                extra={
                    "node": "Human Review Router",
                    "routing_reasons": routing_decision.get("routing_reasons"),
                },
            ),
        )

    emit_observability_event(
        "NODE_COMPLETED",
        metadata_from_state(
            state,
            total_latency_ms=elapsed_ms(node_started_at),
            human_review_required=requires_human_review,
            extra={
                "node": "Human Review Router",
                "route": route,
            },
        ),
    )

    return {
        "routing_decision": routing_decision,
        "current_node": "Human Review Router",
        "requires_human_review": requires_human_review,
        "next_action": route,
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }
