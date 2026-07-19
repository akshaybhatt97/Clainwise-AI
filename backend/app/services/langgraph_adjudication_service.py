from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload, selectinload

from app.langgraph.checkpointer import build_thread_id
from app.langgraph.graph import run_claim_adjudication_graph
from app.models.agent_decision import AgentDecision
from app.models.audit_log import AuditLog
from app.models.claim import Claim
from app.models.evidence_retrieval_trace import EvidenceRetrievalTrace
from app.models.enums import ClaimStatus, JudgeVerdict, RecommendationType
from app.models.human_review import HumanReview
from app.models.judge_evaluation import JudgeEvaluation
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
    WorkflowResponse,
    WorkflowTraceEntry,
)
from app.services.responsibility_boundary_service import build_responsibility_boundary

RUN_STATE_EVENT = "LANGGRAPH_RUN_STATE"
RUN_TRACE_EVENT = "LANGGRAPH_WORKFLOW_TRACE"
RUN_EVIDENCE_EVENT = "LANGGRAPH_EVIDENCE_REFERENCE"


def start_langgraph_adjudication(db: Session, claim_id: str) -> dict[str, Any]:
    claim = _get_claim_or_404(db, claim_id)
    run_id = str(uuid4())
    thread_id = build_thread_id(claim_id, run_id)
    graph_state = run_claim_adjudication_graph(claim_id, run_id=run_id, thread_id=thread_id)
    graph_state = _normalize_support_packet_state(graph_state)
    status = _derive_run_status(graph_state)

    _persist_graph_outputs(
        db=db,
        claim=claim,
        run_id=run_id,
        thread_id=thread_id,
        graph_state=graph_state,
        status=status,
    )

    return {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "status": status,
        "state": graph_state,
        "recommendation": graph_state.get("adjudication_decision"),
        "readiness_score": graph_state.get("readiness_score"),
        "judge_evaluation": graph_state.get("judge_evaluation"),
        "routing_decision": graph_state.get("routing_decision"),
        "interrupt": graph_state.get("interrupt_payload"),
    }


def resume_langgraph_adjudication(
    db: Session,
    claim_id: str,
    run_id: str,
    human_review_payload: dict[str, Any],
) -> dict[str, Any]:
    claim = _get_claim_or_404(db, claim_id)
    thread_id = build_thread_id(claim_id, run_id)
    graph_state = _load_latest_run_state(db, claim_id, run_id) or {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": thread_id,
    }
    graph_state["human_review"] = human_review_payload
    graph_state["resumed_from_human_review"] = True
    graph_state["requires_human_review"] = False
    graph_state["interrupt_payload"] = None
    graph_state["next_action"] = "HUMAN_REVIEW_COMPLETED"
    graph_state["routing_decision"] = {
        "route": "FINAL_HUMAN_DECISION_RECORDED",
        "requires_human_review": False,
        "reasons": ["human_final_decision_recorded"],
    }

    status = "COMPLETED"
    _persist_graph_outputs(
        db=db,
        claim=claim,
        run_id=run_id,
        thread_id=thread_id,
        graph_state=graph_state,
        status=status,
    )
    _persist_human_review(db, claim, graph_state)
    _update_claim_final_status_from_human_review(db, claim, graph_state)
    db.commit()
    db.refresh(claim)

    return {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "status": status,
        "state": graph_state,
        "recommendation": graph_state.get("adjudication_decision"),
        "readiness_score": graph_state.get("readiness_score"),
        "judge_evaluation": graph_state.get("judge_evaluation"),
        "routing_decision": graph_state.get("routing_decision"),
        "interrupt": None,
    }


def get_langgraph_run_state(db: Session, claim_id: str, run_id: str) -> dict[str, Any]:
    claim = _get_claim_or_404(db, claim_id)
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.claim_id == claim_id)
        .order_by(AuditLog.created_at.asc())
        .all()
    )
    run_logs = [log for log in logs if _payload_run_id(log.event_payload) == run_id]

    latest_state_payload = None
    trace = []
    evidence_references = []
    audit = []
    status = "UNKNOWN"

    for log in run_logs:
        if log.event_type == RUN_STATE_EVENT:
            latest_state_payload = log.event_payload
            status = log.event_payload.get("status", status)
        elif log.event_type == RUN_TRACE_EVENT:
            trace.append(log.event_payload.get("trace"))
        elif log.event_type == RUN_EVIDENCE_EVENT:
            evidence_references.append(log.event_payload.get("reference"))
        else:
            audit.append(log.event_payload)

    latest_decision = _latest_by_created_at(claim.agent_decisions)
    latest_judge = _latest_by_created_at(claim.judge_evaluations)
    latest_human_review = _latest_by_created_at(claim.human_reviews)

    raw_state = latest_state_payload.get("state") if latest_state_payload else None
    return {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": latest_state_payload.get("thread_id") if latest_state_payload else None,
        "status": status,
        "state": raw_state,
        "trace": [item for item in trace if item is not None],
        "audit": audit,
        "evidence_references": [item for item in evidence_references if item is not None],
        "recommendation": latest_decision.recommendation.value if latest_decision else None,
        "score": latest_judge.score if latest_judge else None,
        "judge": latest_judge.verdict.value if latest_judge else None,
        "evidence": latest_decision.evidence if latest_decision else [],
        "human_review": (
            {
                "final_decision": latest_human_review.final_decision,
                "final_approved_amount": str(latest_human_review.final_approved_amount)
                if latest_human_review.final_approved_amount is not None
                else None,
                "reviewer_comment": latest_human_review.reviewer_comment,
                "reviewer_name": latest_human_review.reviewer_name,
            }
            if latest_human_review
            else None
        ),
    }


def list_langgraph_runs(db: Session, claim_id: str) -> list[dict[str, Any]]:
    _get_claim_or_404(db, claim_id)
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.claim_id == claim_id, AuditLog.event_type == RUN_STATE_EVENT)
        .order_by(AuditLog.created_at.asc())
        .all()
    )

    runs: dict[str, dict[str, Any]] = {}
    for log in logs:
        payload = log.event_payload if isinstance(log.event_payload, dict) else {}
        run_id = payload.get("run_id")
        if not run_id:
            continue
        state = payload.get("state") or {}
        summary = runs.setdefault(
            run_id,
            {
                "run_id": run_id,
                "thread_id": payload.get("thread_id"),
                "status": payload.get("status", "UNKNOWN"),
                "started_at": log.created_at,
                "completed_at": None,
                "recommendation": None,
                "readiness_score": None,
                "judge_score": None,
                "requires_human_review": None,
            },
        )
        summary["status"] = payload.get("status", summary["status"])
        summary["thread_id"] = payload.get("thread_id", summary["thread_id"])
        if payload.get("status") == "COMPLETED":
            summary["completed_at"] = log.created_at
        if state.get("adjudication_decision"):
            summary["recommendation"] = state["adjudication_decision"].get("recommendation")
        if state.get("readiness_score"):
            summary["readiness_score"] = state["readiness_score"].get("total_score")
            summary["requires_human_review"] = state["readiness_score"].get("requires_human_review")
        if state.get("judge_evaluation"):
            summary["judge_score"] = state["judge_evaluation"].get("judge_score")
            if summary["requires_human_review"] is None:
                summary["requires_human_review"] = state["judge_evaluation"].get("requires_human_review")

    return list(reversed(list(runs.values())))


def get_langgraph_run_detail(db: Session, claim_id: str, run_id: str) -> dict[str, Any]:
    run = get_langgraph_run_state(db, claim_id, run_id)
    state = run.get("state") or {}
    detail = {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": run.get("thread_id"),
        "status": run.get("status", "UNKNOWN"),
        "state_summary": _summarize_state(state),
        "workflow_trace": run.get("trace", []),
        "evidence_lineage": run.get("evidence_references", []),
        "readiness_score": state.get("readiness_score"),
        "judge_evaluation": state.get("judge_evaluation"),
        "audit_logs": run.get("audit", []),
        "human_review": run.get("human_review"),
    }
    detail["responsibility_boundary"] = build_responsibility_boundary(detail)
    return detail


def get_langgraph_run_debug_state(db: Session, claim_id: str, run_id: str) -> dict[str, Any]:
    run = get_langgraph_run_state(db, claim_id, run_id)
    return {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": run.get("thread_id"),
        "status": run.get("status", "UNKNOWN"),
        "state": _sanitize_state(run.get("state")),
    }


def get_langgraph_run_retrieval_trace(db: Session, claim_id: str, run_id: str) -> dict[str, Any]:
    _get_claim_or_404(db, claim_id)
    trace = (
        db.query(EvidenceRetrievalTrace)
        .options(selectinload(EvidenceRetrievalTrace.candidates))
        .filter(
            EvidenceRetrievalTrace.claim_id == claim_id,
            EvidenceRetrievalTrace.run_id == run_id,
        )
        .order_by(EvidenceRetrievalTrace.created_at.desc())
        .first()
    )
    if trace is None:
        raise HTTPException(status_code=404, detail="No retrieval trace was found for this run.")

    return {
        "claim_id": trace.claim_id,
        "run_id": trace.run_id,
        "query_text": trace.query_text,
        "structured_query_json": trace.structured_query_json or {},
        "retrieval_method": trace.retrieval_method,
        "knowledge_base_id": trace.knowledge_base_id,
        "embedding_model": trace.embedding_model,
        "top_k": trace.top_k,
        "retrieved_count": trace.retrieved_count,
        "selected_count": trace.selected_count,
        "strong_count": trace.strong_count,
        "moderate_count": trace.moderate_count,
        "weak_count": trace.weak_count,
        "rejected_count": trace.rejected_count,
        "fallback_used": trace.fallback_used,
        "error_message": trace.error_message,
        "created_at": trace.created_at,
        "candidates": [
            {
                "id": candidate.id,
                "source_type": candidate.source_type,
                "source_title": candidate.source_title,
                "source_section": candidate.source_section,
                "excerpt": candidate.excerpt,
                "bedrock_score": candidate.bedrock_score,
                "bedrock_vector_score": candidate.bedrock_vector_score,
                "code_match_score": candidate.code_match_score,
                "metadata_match_score": candidate.metadata_match_score,
                "policy_version_score": candidate.policy_version_score,
                "source_authority_score": candidate.source_authority_score,
                "final_relevance_score": candidate.final_relevance_score,
                "evidence_strength": candidate.evidence_strength,
                "selected_for_decision": candidate.selected_for_decision,
                "rejection_reason": candidate.rejection_reason,
                "metadata_json": candidate.metadata_json or {},
                "location_json": candidate.location_json or {},
                "created_at": candidate.created_at,
            }
            for candidate in sorted(trace.candidates, key=lambda item: item.id)
        ],
    }


def get_langgraph_run_responsibility_boundary(
    db: Session,
    claim_id: str,
    run_id: str,
) -> dict[str, Any]:
    run_detail = get_langgraph_run_detail(db, claim_id, run_id)
    return run_detail["responsibility_boundary"]


def run_claim_adjudication_workflow(db: Session, claim_id: str) -> WorkflowResponse:
    result = start_langgraph_adjudication(db, claim_id)
    return _workflow_response_from_state(db, result["state"])


def resume_claim_adjudication_workflow(
    db: Session,
    claim_id: str,
    human_review_payload: dict[str, Any],
) -> HumanReview:
    run_id = _find_latest_waiting_run_id(db, claim_id)
    if run_id is None:
        raise HTTPException(status_code=404, detail="No waiting LangGraph human review run was found.")

    resume_langgraph_adjudication(db, claim_id, run_id, human_review_payload)
    review = (
        db.query(HumanReview)
        .filter(HumanReview.claim_id == claim_id)
        .order_by(HumanReview.created_at.desc())
        .first()
    )
    if review is None:
        raise HTTPException(status_code=500, detail="Human review was not persisted.")
    return review


def start_claim_adjudication_run(db: Session, claim_id: str) -> dict[str, Any]:
    result = start_langgraph_adjudication(db, claim_id)
    return {
        "claim_id": result["claim_id"],
        "run_id": result["run_id"],
        "thread_id": result["thread_id"],
        "status": result["status"],
        "recommendation": result.get("recommendation"),
        "readiness_score": result.get("readiness_score"),
        "judge_evaluation": result.get("judge_evaluation"),
        "routing_decision": result.get("routing_decision"),
        "interrupt": result.get("interrupt"),
    }


def resume_claim_adjudication_run(
    db: Session,
    claim_id: str,
    run_id: str,
    human_review_payload: dict[str, Any],
) -> dict[str, Any]:
    result = resume_langgraph_adjudication(db, claim_id, run_id, human_review_payload)
    return {
        "claim_id": result["claim_id"],
        "run_id": result["run_id"],
        "thread_id": result["thread_id"],
        "status": result["status"],
        "recommendation": result.get("recommendation"),
        "readiness_score": result.get("readiness_score"),
        "judge_evaluation": result.get("judge_evaluation"),
        "routing_decision": result.get("routing_decision"),
        "interrupt": result.get("interrupt"),
    }


def _persist_graph_outputs(
    *,
    db: Session,
    claim: Claim,
    run_id: str,
    thread_id: str,
    graph_state: dict[str, Any],
    status: str,
) -> None:
    _persist_run_snapshot(db, claim.claim_id, run_id, thread_id, status, graph_state)
    _persist_workflow_trace(db, claim.claim_id, run_id, thread_id, graph_state)
    _persist_evidence_references(db, claim.claim_id, run_id, thread_id, graph_state)
    _persist_graph_audit_events(db, claim.claim_id, run_id, thread_id, graph_state)
    _persist_agent_decision(db, claim.claim_id, run_id, thread_id, graph_state)
    _persist_judge_evaluation(db, claim.claim_id, run_id, thread_id, graph_state)
    _update_claim_review_status(claim, graph_state, status)
    db.commit()


def _persist_run_snapshot(
    db: Session,
    claim_id: str,
    run_id: str,
    thread_id: str,
    status: str,
    graph_state: dict[str, Any],
) -> None:
    db.add(
        AuditLog(
            claim_id=claim_id,
            event_type=RUN_STATE_EVENT,
            event_payload={
                "run_id": run_id,
                "thread_id": thread_id,
                "status": status,
                "state": graph_state,
            },
        )
    )


def _persist_workflow_trace(
    db: Session,
    claim_id: str,
    run_id: str,
    thread_id: str,
    graph_state: dict[str, Any],
) -> None:
    for item in graph_state.get("workflow_trace", []):
        db.add(
            AuditLog(
                claim_id=claim_id,
                event_type=RUN_TRACE_EVENT,
                event_payload={
                    "run_id": run_id,
                    "thread_id": thread_id,
                    "trace": item,
                },
            )
        )


def _persist_evidence_references(
    db: Session,
    claim_id: str,
    run_id: str,
    thread_id: str,
    graph_state: dict[str, Any],
) -> None:
    for reference_id in graph_state.get("evidence_reference_ids", []):
        db.add(
            AuditLog(
                claim_id=claim_id,
                event_type=RUN_EVIDENCE_EVENT,
                event_payload={
                    "run_id": run_id,
                    "thread_id": thread_id,
                    "reference": reference_id,
                },
            )
        )


def _persist_graph_audit_events(
    db: Session,
    claim_id: str,
    run_id: str,
    thread_id: str,
    graph_state: dict[str, Any],
) -> None:
    for event in graph_state.get("audit_events", []):
        payload = dict(event)
        payload["run_id"] = run_id
        payload["thread_id"] = thread_id
        db.add(
            AuditLog(
                claim_id=claim_id,
                event_type=str(event.get("event_type", "LANGGRAPH_AUDIT_EVENT")),
                event_payload=payload,
            )
        )


def _persist_agent_decision(
    db: Session,
    claim_id: str,
    run_id: str,
    thread_id: str,
    graph_state: dict[str, Any],
) -> None:
    decision = graph_state.get("adjudication_decision")
    if not decision:
        return
    db.add(
        AgentDecision(
            claim_id=claim_id,
            recommendation=RecommendationType(decision["recommendation"]),
            approved_amount=_decimal_or_none(decision.get("approved_amount")),
            denied_amount=_decimal_or_none(decision.get("denied_amount")),
            confidence=float(
                (graph_state.get("readiness_score") or {}).get("decision_confidence", 0.84)
            ),
            reason_code=str(decision.get("reason_code", "UNKNOWN")),
            explanation=str(decision.get("explanation", "")),
            evidence={
                "run_id": run_id,
                "thread_id": thread_id,
                "evidence_used": decision.get("evidence_used", []),
                "evidence_reference_ids": decision.get("evidence_reference_ids", []),
            },
        )
    )


def _persist_judge_evaluation(
    db: Session,
    claim_id: str,
    run_id: str,
    thread_id: str,
    graph_state: dict[str, Any],
) -> None:
    judge = graph_state.get("judge_evaluation")
    if not judge:
        return
    db.add(
        JudgeEvaluation(
            claim_id=claim_id,
            verdict=JudgeVerdict(judge["verdict"]),
            score=float(judge.get("judge_score", 0)),
            hallucination_detected=bool(judge.get("hallucination_detected", False)),
            policy_evidence_used_correctly=bool(
                judge.get("policy_evidence_used_correctly", True)
            ),
            issues=list(judge.get("issues", []))
            + [f"run_id={run_id}", f"thread_id={thread_id}"],
            requires_human_review=bool(judge.get("requires_human_review", False)),
        )
    )


def _persist_human_review(db: Session, claim: Claim, graph_state: dict[str, Any]) -> None:
    review_payload = graph_state.get("human_review")
    if not review_payload:
        return

    latest_decision = (
        db.query(AgentDecision)
        .filter(AgentDecision.claim_id == claim.claim_id)
        .order_by(AgentDecision.created_at.desc())
        .first()
    )
    ai_approved_amount = latest_decision.approved_amount if latest_decision else None
    final_approved_amount = _decimal_or_none(review_payload.get("final_approved_amount"))
    human_overrode_ai = latest_decision is not None and (
        latest_decision.recommendation.value != review_payload.get("final_decision")
        or latest_decision.approved_amount != final_approved_amount
    )
    approved_amount_delta = None
    if ai_approved_amount is not None and final_approved_amount is not None:
        approved_amount_delta = final_approved_amount - ai_approved_amount

    db.add(
        HumanReview(
            claim_id=claim.claim_id,
            final_decision=str(review_payload.get("final_decision")),
            final_approved_amount=final_approved_amount,
            reviewer_comment=str(review_payload.get("reviewer_comment", "")),
            reviewer_name=str(review_payload.get("reviewer_name", "")),
            human_overrode_ai=human_overrode_ai,
            approved_amount_delta=approved_amount_delta,
        )
    )


def _update_claim_review_status(claim: Claim, graph_state: dict[str, Any], status: str) -> None:
    claim.status = ClaimStatus.HUMAN_REVIEW_REQUIRED


def _update_claim_final_status_from_human_review(
    db: Session,
    claim: Claim,
    graph_state: dict[str, Any],
) -> None:
    review_payload = graph_state.get("human_review")
    if not review_payload:
        return
    final_decision = str(review_payload.get("final_decision", "REQUEST_INFO"))
    if final_decision in {"APPROVED", "DENIED", "ADJUSTED"}:
        claim.status = ClaimStatus[final_decision]
    else:
        claim.status = ClaimStatus.HUMAN_REVIEW_REQUIRED
    db.add(claim)


def _workflow_response_from_state(db: Session, graph_state: dict[str, Any]) -> WorkflowResponse:
    claim_payload = graph_state.get("claim")
    if claim_payload is None:
        raise HTTPException(status_code=500, detail="Workflow graph state did not contain claim data.")

    claim = _get_claim_or_404(db, claim_payload["claim_id"])
    db.refresh(claim)

    evidence = [
        PolicyEvidenceSnippet(
            document_title=str(item.get("source_title", "Policy Document")),
            document_type=str(item.get("document_type", "policy")),
            version=str(item.get("version", "unknown")),
            section=str(item.get("source_section", "General")),
            source_file=str(item.get("source_file", "unknown")),
            matched_on=list(item.get("matched_on", [])),
            snippet=str(item.get("excerpt", "")),
            relevance_score=float(item.get("relevance_score", 0)),
        )
        for item in graph_state.get("policy_evidence", [])
    ]

    rule_results = _rule_result_models_from_graph(graph_state.get("rule_results") or {})
    decision_payload = graph_state.get("adjudication_decision") or {}
    readiness_score = graph_state.get("readiness_score") or {}
    judge_payload = graph_state.get("judge_evaluation") or {}

    adjudication_decision = AdjudicationDecisionPayload(
        claim_id=claim.claim_id,
        recommendation=RecommendationType(decision_payload.get("recommendation", "MANUAL_REVIEW")),
        approved_amount=_decimal_or_zero(decision_payload.get("approved_amount")),
        denied_amount=_decimal_or_zero(decision_payload.get("denied_amount")),
        confidence=float(readiness_score.get("decision_confidence", 0.84)),
        reason_code=str(decision_payload.get("reason_code", "UNKNOWN")),
        explanation=str(decision_payload.get("explanation", "")),
        evidence=list(decision_payload.get("evidence_used", [])),
    )
    judge_evaluation = JudgeEvaluationPayload(
        claim_id=claim.claim_id,
        verdict=JudgeVerdict(judge_payload.get("verdict", "NEEDS_HUMAN_REVIEW")),
        score=float(judge_payload.get("judge_score", 0)),
        hallucination_detected=bool(judge_payload.get("hallucination_detected", False)),
        policy_evidence_used_correctly=bool(
            judge_payload.get("policy_evidence_used_correctly", True)
        ),
        issues=list(judge_payload.get("issues", [])),
        requires_human_review=bool(judge_payload.get("requires_human_review", False)),
    )

    audit_events = [
        AuditEvent(
            node_name=str(item.get("event_type", "LANGGRAPH_EVENT")),
            status="completed",
            message=str(item.get("event_type", "LangGraph audit event recorded.")),
            payload=dict(item.get("payload", {})),
            created_at=item.get("created_at"),
        )
        for item in graph_state.get("audit_events", [])
    ]
    workflow_trace = [
        WorkflowTraceEntry(
            node=str(item.get("node", "Unknown Node")),
            status=str(item.get("status", "completed")).lower(),
            summary=str(item.get("summary", "")),
            details=dict(item.get("details", {})),
            timestamp=item.get("timestamp"),
        )
        for item in graph_state.get("workflow_trace", [])
    ]

    return WorkflowResponse(
        claim=ClaimResponse.model_validate(claim),
        member=MemberResponse.model_validate(claim.member) if claim.member else None,
        provider=ProviderResponse.model_validate(claim.provider) if claim.provider else None,
        retrieved_policy_evidence=evidence,
        rule_results=rule_results,
        adjudication_decision=adjudication_decision,
        judge_evaluation=judge_evaluation,
        next_action=str(graph_state.get("next_action", "HUMAN_REVIEW_REQUIRED")),
        route=str(graph_state.get("next_action", "HUMAN_REVIEW_REQUIRED")),
        audit_events=audit_events,
        node_results=_node_results_from_trace(graph_state.get("workflow_trace", [])),
        workflow_trace=workflow_trace,
        overall_status=claim.status,
    )


def _rule_result_models_from_graph(rule_results: dict[str, Any]) -> list[RuleResult]:
    items: list[RuleResult] = []
    for key, value in rule_results.items():
        if key in {"failed_rules", "risk_flags"}:
            continue
        passed = True
        if isinstance(value, dict):
            if "passed" in value:
                passed = bool(value.get("passed"))
            elif "within_allowed_amount" in value:
                passed = bool(value.get("within_allowed_amount"))
            elif "is_duplicate" in value:
                passed = not bool(value.get("is_duplicate"))
        items.append(
            RuleResult(
                rule_name=str(key),
                passed=passed,
                severity="info" if passed else "warning",
                message=f"{key} evaluated in LangGraph workflow.",
                details=value if isinstance(value, dict) else {"value": value},
            )
        )
    return items


def _node_results_from_trace(trace: list[dict[str, Any]]) -> list[WorkflowNodeResult]:
    return [
        WorkflowNodeResult(
            name=str(item.get("node", "Unknown Node")),
            status=str(item.get("status", "completed")).lower(),
            summary=str(item.get("summary", "")),
            details=dict(item.get("details", {})),
        )
        for item in trace
    ]


def _get_claim_or_404(db: Session, claim_id: str) -> Claim:
    claim = (
        db.query(Claim)
        .options(
            joinedload(Claim.member),
            joinedload(Claim.provider),
            selectinload(Claim.agent_decisions),
            selectinload(Claim.judge_evaluations),
            selectinload(Claim.human_reviews),
            selectinload(Claim.audit_logs),
        )
        .filter(Claim.claim_id == claim_id)
        .first()
    )
    if claim is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} was not found.")
    return claim


def _derive_run_status(graph_state: dict[str, Any]) -> str:
    if graph_state.get("requires_human_review") and not graph_state.get("human_review"):
        return "WAITING_FOR_HUMAN_REVIEW"
    return "COMPLETED"


def _payload_run_id(payload: Any) -> Optional[str]:
    if isinstance(payload, dict):
        return payload.get("run_id")
    return None


def _latest_by_created_at(items: list[Any]) -> Any:
    if not items:
        return None
    return max(items, key=lambda item: item.created_at)


def _find_latest_waiting_run_id(db: Session, claim_id: str) -> Optional[str]:
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.claim_id == claim_id, AuditLog.event_type == RUN_STATE_EVENT)
        .order_by(AuditLog.created_at.desc())
        .all()
    )
    for log in logs:
        payload = log.event_payload if isinstance(log.event_payload, dict) else {}
        state = payload.get("state") or {}
        if payload.get("status") in {"COMPLETED", "WAITING_FOR_HUMAN_REVIEW"} and not state.get("human_review"):
            return payload.get("run_id")
    return None


def _load_latest_run_state(db: Session, claim_id: str, run_id: str) -> Optional[dict[str, Any]]:
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.claim_id == claim_id, AuditLog.event_type == RUN_STATE_EVENT)
        .order_by(AuditLog.created_at.desc())
        .all()
    )
    for log in logs:
        payload = log.event_payload if isinstance(log.event_payload, dict) else {}
        if payload.get("run_id") == run_id:
            return payload.get("state")
    return None


def _decimal_or_none(value: Any) -> Optional[Decimal]:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _decimal_or_zero(value: Any) -> Decimal:
    return _decimal_or_none(value) or Decimal("0.00")


def _sanitize_state(state: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if state is None:
        return None
    sanitized = dict(state)
    policy_evidence = []
    for item in sanitized.get("policy_evidence", []):
        entry = dict(item)
        excerpt = entry.get("excerpt")
        if isinstance(excerpt, str) and len(excerpt) > 280:
            entry["excerpt"] = f"{excerpt[:277]}..."
        policy_evidence.append(entry)
    sanitized["policy_evidence"] = policy_evidence
    return sanitized


def _summarize_state(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "claim_id": state.get("claim_id"),
        "current_node": state.get("current_node"),
        "next_action": state.get("next_action"),
        "requires_human_review": state.get("requires_human_review"),
        "recommendation": (state.get("adjudication_decision") or {}).get("recommendation"),
        "reason_code": (state.get("adjudication_decision") or {}).get("reason_code"),
        "readiness_score": (state.get("readiness_score") or {}).get("total_score"),
        "judge_score": (state.get("judge_evaluation") or {}).get("judge_score"),
        "verdict": (state.get("judge_evaluation") or {}).get("verdict"),
        "routing_decision": state.get("routing_decision"),
        "evidence_count": len(state.get("policy_evidence", [])),
        "human_review": state.get("human_review"),
    }


def _normalize_support_packet_state(graph_state: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(graph_state)
    requires_human_review = _should_require_human_review(normalized)
    normalized["requires_human_review"] = requires_human_review

    routing_decision = dict(normalized.get("routing_decision") or {})
    reasons = list(routing_decision.get("reasons", []))
    if requires_human_review:
        normalized["next_action"] = "READY_FOR_HUMAN_DECISION"
        reasons.append("final_binding_decision_requires_human_reviewer")
        routing_decision.update(
            {
                "route": "READY_FOR_HUMAN_DECISION",
                "requires_human_review": True,
                "reasons": list(dict.fromkeys(reasons)),
            }
        )
    else:
        routing_decision.update(
            {
                "requires_human_review": False,
                "reasons": list(dict.fromkeys(reasons)),
            }
        )
    normalized["routing_decision"] = routing_decision
    normalized["interrupt_payload"] = (
        {
            "type": "HUMAN_REVIEW_REQUIRED",
            "claim_id": normalized.get("claim_id"),
            "run_id": normalized.get("run_id"),
            "recommendation": normalized.get("adjudication_decision"),
            "readiness_score": normalized.get("readiness_score"),
            "judge_evaluation": normalized.get("judge_evaluation"),
            "routing_decision": normalized.get("routing_decision"),
            "required_action": "Review support packet and submit final human decision.",
        }
        if requires_human_review
        else None
    )
    return normalized


def _should_require_human_review(graph_state: dict[str, Any]) -> bool:
    if graph_state.get("human_review"):
        return False
    if graph_state.get("requires_human_review"):
        return True

    decision = graph_state.get("adjudication_decision") or {}
    recommendation = decision.get("recommendation")
    if recommendation in {"DENY", "APPROVE_PARTIAL", "REQUEST_INFO", "MANUAL_REVIEW"}:
        return True

    readiness = graph_state.get("readiness_score") or {}
    if readiness.get("requires_human_review") is True:
        return True

    judge = graph_state.get("judge_evaluation") or {}
    if judge.get("requires_human_review") is True:
        return True

    routing_decision = graph_state.get("routing_decision") or {}
    return bool(routing_decision.get("requires_human_review"))
