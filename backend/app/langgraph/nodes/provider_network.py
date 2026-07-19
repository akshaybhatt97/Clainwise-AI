from __future__ import annotations

from app.db import SessionLocal
from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.models.provider import Provider
from app.schemas.provider import ProviderResponse


def provider_network_node(state: ClaimAdjudicationGraphState) -> dict:
    claim = state.get("claim") or {}
    claim_id = state["claim_id"]
    provider_id = claim.get("provider_id")

    if not provider_id:
        provider_result = {
            "provider_exists": False,
            "network_status": "UNKNOWN",
            "is_in_network": False,
            "failed_reasons": ["provider_id_missing"],
            "risk_flag": "UNKNOWN_PROVIDER",
        }
        summary = "Provider identifier is missing from the claim context."
        trace_item = make_node_trace(
            node_name="Provider Network Agent",
            node_type=NodeType.PROVIDER_NETWORK.value,
            status=NodeStatus.FAILED.value,
            summary=summary,
            input_snapshot={"claim_id": claim_id, "provider_id": provider_id},
            output_snapshot=provider_result,
            error_message="PROVIDER_ID_MISSING",
        )
        trace_state = append_trace(
            {"workflow_trace": [], "current_node": None},
            node_name="Provider Network Agent",
            status=trace_item["status"],
            summary=summary,
            details=trace_item,
        )
        audit_state = append_audit_event(
            {"audit_events": []},
            event_type="PROVIDER_NETWORK_FAILED",
            payload={
                "claim_id": claim_id,
                "provider_result": provider_result,
            },
        )
        return {
            "provider_result": provider_result,
            "current_node": "Provider Network Agent",
            "next_action": "HUMAN_REVIEW_REQUIRED",
            "requires_human_review": True,
            "workflow_trace": trace_state["workflow_trace"],
            "audit_events": audit_state["audit_events"],
        }

    with SessionLocal() as db:
        provider = db.query(Provider).filter(Provider.provider_id == provider_id).first()

    if provider is None:
        provider_result = {
            "provider_exists": False,
            "network_status": "UNKNOWN",
            "is_in_network": False,
            "failed_reasons": ["provider_not_found"],
            "risk_flag": "UNKNOWN_PROVIDER",
        }
        summary = "Provider record was not found for the submitted claim."
        trace_item = make_node_trace(
            node_name="Provider Network Agent",
            node_type=NodeType.PROVIDER_NETWORK.value,
            status=NodeStatus.FAILED.value,
            summary=summary,
            input_snapshot={"claim_id": claim_id, "provider_id": provider_id},
            output_snapshot=provider_result,
            error_message="PROVIDER_NOT_FOUND",
        )
        trace_state = append_trace(
            {"workflow_trace": [], "current_node": None},
            node_name="Provider Network Agent",
            status=trace_item["status"],
            summary=summary,
            details=trace_item,
        )
        audit_state = append_audit_event(
            {"audit_events": []},
            event_type="PROVIDER_NETWORK_FAILED",
            payload={
                "claim_id": claim_id,
                "provider_result": provider_result,
            },
        )
        return {
            "provider_result": provider_result,
            "current_node": "Provider Network Agent",
            "next_action": "HUMAN_REVIEW_REQUIRED",
            "requires_human_review": True,
            "workflow_trace": trace_state["workflow_trace"],
            "audit_events": audit_state["audit_events"],
        }

    provider_payload = ProviderResponse.model_validate(provider).model_dump(mode="json")
    network_status = provider_payload["network_status"]
    is_in_network = network_status == "IN_NETWORK"
    failed_reasons = []
    risk_flag = "NONE"
    next_action = state.get("next_action")
    requires_human_review = state.get("requires_human_review", False)

    if not is_in_network:
        failed_reasons.append("provider_out_of_network")
        risk_flag = "OUT_OF_NETWORK"
        next_action = "HUMAN_REVIEW_REQUIRED"
        requires_human_review = True

    provider_result = {
        "provider_exists": True,
        "network_status": network_status,
        "is_in_network": is_in_network,
        "failed_reasons": failed_reasons,
        "risk_flag": risk_flag,
    }
    summary = (
        "Provider network check passed with an in-network provider."
        if is_in_network
        else "Provider is out of network and the claim was flagged for human review."
    )
    trace_item = make_node_trace(
        node_name="Provider Network Agent",
        node_type=NodeType.PROVIDER_NETWORK.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={"claim_id": claim_id, "provider_id": provider_id},
        output_snapshot=provider_result,
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Provider Network Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="PROVIDER_NETWORK_COMPLETED",
        payload={
            "claim_id": claim_id,
            "provider_result": provider_result,
        },
    )

    return {
        "provider": provider_payload,
        "provider_result": provider_result,
        "current_node": "Provider Network Agent",
        "next_action": next_action,
        "requires_human_review": requires_human_review,
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }
