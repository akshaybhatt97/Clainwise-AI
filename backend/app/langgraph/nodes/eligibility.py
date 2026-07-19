from __future__ import annotations

from app.db import SessionLocal
from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.models.member import Member
from app.schemas.member import MemberResponse


def eligibility_node(state: ClaimAdjudicationGraphState) -> dict:
    claim = state.get("claim") or {}
    claim_id = state["claim_id"]
    member_id = claim.get("member_id")
    date_of_service = claim.get("date_of_service")

    with SessionLocal() as db:
        member = db.query(Member).filter(Member.member_id == member_id).first() if member_id else None

    failed_reasons: list[str] = []
    member_exists = member is not None
    member_active = bool(member.is_active) if member is not None else False
    coverage_valid = False

    member_payload = None
    if member is not None:
        member_payload = MemberResponse.model_validate(member).model_dump(mode="json")
        coverage_valid = (
            str(member.coverage_start) <= str(date_of_service) <= str(member.coverage_end)
            if date_of_service is not None
            else False
        )

    if not member_exists:
        failed_reasons.append("member_not_found")
    if member_exists and not member_active:
        failed_reasons.append("member_inactive")
    if member_exists and not coverage_valid:
        failed_reasons.append("coverage_invalid_on_service_date")

    risk_flag = "NONE" if not failed_reasons else "ELIGIBILITY_FAILURE"
    eligibility_result = {
        "member_exists": member_exists,
        "member_active": member_active,
        "coverage_valid_on_service_date": coverage_valid,
        "failed_reasons": failed_reasons,
        "risk_flag": risk_flag,
    }

    summary = (
        "Member eligibility checks passed."
        if not failed_reasons
        else "Member eligibility checks found coverage or eligibility issues."
    )
    trace_item = make_node_trace(
        node_name="Eligibility Agent",
        node_type=NodeType.ELIGIBILITY.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "member_id": member_id,
            "date_of_service": date_of_service,
        },
        output_snapshot=eligibility_result,
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Eligibility Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="ELIGIBILITY_COMPLETED",
        payload={
            "claim_id": claim_id,
            "eligibility_result": eligibility_result,
        },
    )

    requires_human_review = state.get("requires_human_review", False) or bool(failed_reasons)
    next_action = state.get("next_action")
    if failed_reasons:
        next_action = "HUMAN_REVIEW_REQUIRED"

    return {
        "member": member_payload,
        "eligibility_result": eligibility_result,
        "current_node": "Eligibility Agent",
        "requires_human_review": requires_human_review,
        "next_action": next_action,
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }
