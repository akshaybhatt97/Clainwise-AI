from __future__ import annotations

try:
    from langgraph.types import interrupt
except Exception:  # pragma: no cover - LangGraph may be unavailable in fallback runtime
    interrupt = None

from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace


def human_review_interrupt_node(state: ClaimAdjudicationGraphState) -> dict:
    claim_id = state["claim_id"]
    if not state.get("requires_human_review", False):
        summary = "Human review interrupt was skipped because human review is not required."
        trace_item = make_node_trace(
            node_name="Human Review Interrupt",
            node_type=NodeType.HUMAN_REVIEW_INTERRUPT.value,
            status=NodeStatus.SKIPPED.value,
            summary=summary,
            input_snapshot={"claim_id": claim_id, "requires_human_review": False},
            output_snapshot={"skipped": True},
        )
        trace_state = append_trace(
            {"workflow_trace": [], "current_node": None},
            node_name="Human Review Interrupt",
            status=trace_item["status"],
            summary=summary,
            details=trace_item,
        )
        audit_state = append_audit_event(
            {"audit_events": []},
            event_type="HUMAN_REVIEW_INTERRUPT_SKIPPED",
            payload={"claim_id": claim_id},
        )
        return {
            "current_node": "Human Review Interrupt",
            "workflow_trace": trace_state["workflow_trace"],
            "audit_events": audit_state["audit_events"],
        }

    if state.get("resumed_from_human_review", False) and state.get("human_review") is not None:
        human_review = state["human_review"]
        summary = "Graph resumed after human review submission."
        trace_item = make_node_trace(
            node_name="Human Review Interrupt",
            node_type=NodeType.HUMAN_REVIEW_INTERRUPT.value,
            status=NodeStatus.COMPLETED.value,
            summary=summary,
            input_snapshot={"claim_id": claim_id, "resumed_from_human_review": True},
            output_snapshot={"human_review": human_review},
        )
        trace_state = append_trace(
            {"workflow_trace": [], "current_node": None},
            node_name="Human Review Interrupt",
            status=trace_item["status"],
            summary=summary,
            details=trace_item,
        )
        audit_state = append_audit_event(
            {"audit_events": []},
            event_type="HUMAN_REVIEW_RESUMED",
            payload={"claim_id": claim_id, "human_review": human_review},
        )
        return {
            "current_node": "Human Review Interrupt",
            "workflow_trace": trace_state["workflow_trace"],
            "audit_events": audit_state["audit_events"],
        }

    routing_decision = state.get("routing_decision") or {}
    routing_reasons = routing_decision.get("routing_reasons") or routing_decision.get("reasons") or []
    interrupt_payload = {
        "type": "HUMAN_REVIEW_REQUIRED",
        "claim_id": claim_id,
        "run_id": state["run_id"],
        "recommendation": state.get("adjudication_decision"),
        "readiness_score": state.get("readiness_score"),
        "judge_evaluation": state.get("judge_evaluation"),
        "routing_reasons": routing_reasons,
        "required_action": "Submit final human decision to resume graph",
    }

    if interrupt is None:
        summary = "LangGraph interrupt is unavailable in the current runtime; interrupt payload was staged."
        trace_item = make_node_trace(
            node_name="Human Review Interrupt",
            node_type=NodeType.HUMAN_REVIEW_INTERRUPT.value,
            status=NodeStatus.COMPLETED.value,
            summary=summary,
            input_snapshot={"claim_id": claim_id, "routing_decision": routing_decision},
            output_snapshot={"interrupt_payload": interrupt_payload, "fallback_mode": True},
        )
        trace_state = append_trace(
            {"workflow_trace": [], "current_node": None},
            node_name="Human Review Interrupt",
            status=trace_item["status"],
            summary=summary,
            details=trace_item,
        )
        audit_state = append_audit_event(
            {"audit_events": []},
            event_type="HUMAN_REVIEW_INTERRUPT_STAGED",
            payload={"claim_id": claim_id, "route": interrupt_payload["type"]},
        )
        return {
            "interrupt_payload": interrupt_payload,
            "current_node": "Human Review Interrupt",
            "workflow_trace": trace_state["workflow_trace"],
            "audit_events": audit_state["audit_events"],
        }

    human_review_payload = interrupt(interrupt_payload)
    human_review = _normalize_human_review_payload(human_review_payload)
    summary = "Human review payload received and graph resumed."
    trace_item = make_node_trace(
        node_name="Human Review Interrupt",
        node_type=NodeType.HUMAN_REVIEW_INTERRUPT.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={"claim_id": claim_id, "routing_decision": routing_decision},
        output_snapshot={"human_review": human_review},
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Human Review Interrupt",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="HUMAN_REVIEW_SUBMITTED",
        payload={"claim_id": claim_id, "human_review": human_review},
    )
    return {
        "human_review": human_review,
        "interrupt_payload": interrupt_payload,
        "resumed_from_human_review": True,
        "current_node": "Human Review Interrupt",
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }


def _normalize_human_review_payload(payload: object) -> dict:
    normalized = payload if isinstance(payload, dict) else {}
    return {
        "final_decision": normalized.get("final_decision"),
        "final_approved_amount": normalized.get("final_approved_amount"),
        "reviewer_comment": normalized.get("reviewer_comment", ""),
        "reviewer_name": normalized.get("reviewer_name", ""),
        "override_reason_category": normalized.get("override_reason_category"),
    }
