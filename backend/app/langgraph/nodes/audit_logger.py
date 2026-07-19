from __future__ import annotations

from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace


def audit_logger_node(state: ClaimAdjudicationGraphState) -> dict:
    claim_id = state["claim_id"]
    summary = "Finalized workflow trace and audit event aggregation for this run."
    trace_item = make_node_trace(
        node_name="Audit Logger",
        node_type=NodeType.AUDIT_LOGGER.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "existing_trace_count": len(state.get("workflow_trace", [])),
            "existing_audit_count": len(state.get("audit_events", [])),
        },
        output_snapshot={
            "trace_count": len(state.get("workflow_trace", [])) + 1,
            "audit_count": len(state.get("audit_events", [])) + 1,
        },
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Audit Logger",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="AUDIT_LOGGER_COMPLETED",
        payload={"claim_id": claim_id},
    )
    return {
        "current_node": "Audit Logger",
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }
