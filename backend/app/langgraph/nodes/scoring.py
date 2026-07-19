from __future__ import annotations

from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.services.scoring_service import ReadinessScoringService


def readiness_scoring_node(state: ClaimAdjudicationGraphState) -> dict:
    claim = state.get("claim")
    member = state.get("member")
    provider = state.get("provider")
    policy_evidence = list(state.get("policy_evidence", []))
    rule_results = state.get("rule_results") or {}
    adjudication_decision = state.get("adjudication_decision")
    claim_id = state["claim_id"]

    scoring_service = ReadinessScoringService()
    readiness_score = scoring_service.score(
        claim=claim or {},
        member=member,
        provider=provider,
        policy_evidence=policy_evidence,
        evidence_scoring_result=state.get("evidence_scoring_result"),
        rule_results=rule_results,
        adjudication_decision=adjudication_decision,
    )

    summary = (
        f"Readiness score computed at {readiness_score['total_score']} with "
        f"{readiness_score['risk_level']} risk."
    )
    trace_item = make_node_trace(
        node_name="Readiness Scoring Agent",
        node_type=NodeType.SCORING.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "policy_evidence_count": len(policy_evidence),
            "failed_rules": rule_results.get("failed_rules", []),
            "recommendation": (
                adjudication_decision.get("recommendation")
                if adjudication_decision is not None
                else None
            ),
        },
        output_snapshot=readiness_score,
        evidence_used=state.get("evidence_reference_ids", []),
        rule_results=rule_results,
        score=float(readiness_score["total_score"]),
        score_breakdown={"breakdown": readiness_score["breakdown"]},
        scoring_method="DETERMINISTIC_WEIGHTED_CHECKS",
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Readiness Scoring Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
        score={
            "total_score": readiness_score["total_score"],
            "risk_level": readiness_score["risk_level"],
        },
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="READINESS_SCORING_COMPLETED",
        payload={
            "claim_id": claim_id,
            "total_score": readiness_score["total_score"],
            "risk_level": readiness_score["risk_level"],
            "requires_human_review": readiness_score["requires_human_review"],
            "routing_reasons": readiness_score["routing_reasons"],
        },
    )

    requires_human_review = (
        state.get("requires_human_review", False)
        or readiness_score["requires_human_review"]
    )

    return {
        "readiness_score": readiness_score,
        "requires_human_review": requires_human_review,
        "current_node": "Readiness Scoring Agent",
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }
