from __future__ import annotations

from sqlalchemy.orm import joinedload

from app.db import SessionLocal
from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.models.claim import Claim
from app.schemas.claim import ClaimResponse

REQUIRED_FIELDS = (
    "member_id",
    "provider_id",
    "procedure_code",
    "diagnosis_code",
    "billed_amount",
    "date_of_service",
    "place_of_service",
)


def claim_intake_node(state: ClaimAdjudicationGraphState) -> dict:
    claim_id = state["claim_id"]

    with SessionLocal() as db:
        claim = (
            db.query(Claim)
            .options(joinedload(Claim.member), joinedload(Claim.provider))
            .filter(Claim.claim_id == claim_id)
            .first()
        )

    if claim is None:
        summary = f"Claim {claim_id} was not found during intake."
        trace_item = make_node_trace(
            node_name="Claim Intake Agent",
            node_type=NodeType.CLAIM_INTAKE.value,
            status=NodeStatus.FAILED.value,
            summary=summary,
            input_snapshot={"claim_id": claim_id},
            output_snapshot={"claim_found": False},
            error_message="CLAIM_NOT_FOUND",
        )
        return {
            "current_node": "Claim Intake Agent",
            "next_action": "REQUEST_INFO",
            "requires_human_review": True,
            "errors": [
                {
                    "node": "Claim Intake Agent",
                    "message": "Claim could not be loaded from the database.",
                    "error_code": "CLAIM_NOT_FOUND",
                }
            ],
            "workflow_trace": [trace_item],
            "audit_events": [
                {
                    "event_type": "CLAIM_INTAKE_FAILED",
                    "payload": {
                        "claim_id": claim_id,
                        "reason": "CLAIM_NOT_FOUND",
                    },
                }
            ],
        }

    claim_payload = ClaimResponse.model_validate(claim).model_dump(mode="json")
    missing_fields = [
        field_name for field_name in REQUIRED_FIELDS if not claim_payload.get(field_name)
    ]
    is_valid = len(missing_fields) == 0
    can_continue = is_valid
    recommended_action = "CONTINUE" if is_valid else "REQUEST_INFO"
    summary = (
        "Claim contains the required intake fields and can continue to adjudication."
        if is_valid
        else f"Claim is missing required fields: {', '.join(missing_fields)}."
    )

    intake_result = {
        "is_valid": is_valid,
        "missing_fields": missing_fields,
        "can_continue": can_continue,
        "recommended_action": recommended_action,
    }

    partial_state = {
        "claim": claim_payload,
        "intake_result": intake_result,
        "current_node": "Claim Intake Agent",
        "next_action": recommended_action if not is_valid else state.get("next_action"),
        "requires_human_review": (not is_valid) or state.get("requires_human_review", False),
    }

    trace_item = make_node_trace(
        node_name="Claim Intake Agent",
        node_type=NodeType.CLAIM_INTAKE.value,
        status=NodeStatus.COMPLETED.value if is_valid else NodeStatus.FAILED.value,
        summary=summary,
        input_snapshot={"claim_id": claim_id},
        output_snapshot=intake_result,
        error_message=None if is_valid else "MISSING_REQUIRED_FIELDS",
    )

    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Claim Intake Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="CLAIM_INTAKE_COMPLETED" if is_valid else "CLAIM_INTAKE_FAILED",
        payload={
            "claim_id": claim_id,
            "intake_result": intake_result,
        },
    )

    partial_state["workflow_trace"] = trace_state["workflow_trace"]
    partial_state["audit_events"] = audit_state["audit_events"]
    return partial_state
