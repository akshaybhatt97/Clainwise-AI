from __future__ import annotations

from app.models.audit_log import AuditLog
from app.services.langgraph_adjudication_service import (
    RUN_EVIDENCE_EVENT,
    RUN_TRACE_EVENT,
    get_langgraph_run_state,
    start_langgraph_adjudication,
)


def test_clean_claim_completes_without_human_interrupt(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-APPROVE-1001")

    assert result["status"] == "COMPLETED"
    assert result["interrupt"] is None
    assert result["state"]["adjudication_decision"]["recommendation"] == "APPROVE"
    assert result["state"]["readiness_score"]["total_score"] >= 85
    trace_nodes = [item["node"] for item in result["state"]["workflow_trace"]]
    assert "Audit Logger" in trace_nodes


def test_missing_diagnosis_claim_routes_to_request_info_and_review(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-MISSINGDX-1007")

    assert result["state"]["intake_result"]["can_continue"] is False
    assert result["state"]["adjudication_decision"]["recommendation"] == "REQUEST_INFO"
    assert result["status"] in {"WAITING_FOR_HUMAN_REVIEW", "HUMAN_REVIEW_REQUIRED"}
    assert result["interrupt"] is not None


def test_traceability_persists_run_trace_and_evidence_lineage(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-ADJUST-1003")
    run_id = result["run_id"]
    state = result["state"]

    assert len(state["workflow_trace"]) >= 8
    assert state["readiness_score"]["breakdown"]
    assert state["evidence_reference_ids"]

    trace_logs = (
        test_db.query(AuditLog)
        .filter(AuditLog.claim_id == "CLM-ADJUST-1003", AuditLog.event_type == RUN_TRACE_EVENT)
        .all()
    )
    assert trace_logs
    for log in trace_logs:
        assert log.event_payload["run_id"] == run_id

    evidence_logs = (
        test_db.query(AuditLog)
        .filter(AuditLog.claim_id == "CLM-ADJUST-1003", AuditLog.event_type == RUN_EVIDENCE_EVENT)
        .all()
    )
    assert evidence_logs

    persisted_run = get_langgraph_run_state(test_db, "CLM-ADJUST-1003", run_id)
    assert persisted_run["trace"]
    assert persisted_run["evidence_references"]


def test_policy_guardrail_step_is_recorded_and_forces_review_on_partial_approval(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-ADJUST-1003")
    state = result["state"]

    guardrail_result = state["policy_guardrail_result"]
    assert guardrail_result["forced_human_review"] is True
    assert any(
        item["code"] == "RECOMMENDATION_APPROVE_PARTIAL_REQUIRES_HUMAN_REVIEW"
        for item in guardrail_result["violations"]
    )
    trace_nodes = [item["node"] for item in state["workflow_trace"]]
    assert "Policy Guardrail" in trace_nodes
    assert any(
        item["event_type"] == "POLICY_VIOLATION_DETECTED"
        for item in state["audit_events"]
    )
