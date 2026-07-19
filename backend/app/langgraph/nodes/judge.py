from __future__ import annotations

from time import perf_counter

from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.services.bedrock_explanation_service import generate_judge_summary_with_bedrock
from app.services.judge_scoring_service import JudgeScoringService
from app.services.observability_service import (
    default_generation_model_id,
    elapsed_ms,
    emit_observability_event,
    metadata_from_state,
    start_timer,
)


def judge_node(state: ClaimAdjudicationGraphState) -> dict:
    node_started_at = start_timer()
    adjudication_decision = state.get("adjudication_decision") or {}
    policy_evidence = list(state.get("policy_evidence", []))
    rule_results = state.get("rule_results") or {}
    readiness_score = state.get("readiness_score")
    next_action = state.get("next_action")
    claim_id = state["claim_id"]

    emit_observability_event(
        "NODE_STARTED",
        metadata_from_state(
            state,
            extra={
                "node": "Judge Agent",
                "recommendation": adjudication_decision.get("recommendation"),
            },
        ),
    )

    scoring_service = JudgeScoringService()
    deterministic_evaluation = scoring_service.score(
        adjudication_decision=adjudication_decision,
        policy_evidence=policy_evidence,
        rule_results=rule_results,
        readiness_score=readiness_score,
        next_action=next_action,
    )
    emit_observability_event(
        "MODEL_EXPLANATION_STARTED",
        metadata_from_state(
            state,
            model_id=default_generation_model_id(),
            extra={
                "node": "Judge Agent",
                "purpose": "JUDGE_SUMMARY",
            },
        ),
    )
    judge_started_at = start_timer()
    judge_evaluation = _attach_judge_summary(
        deterministic_evaluation=deterministic_evaluation,
        policy_evidence=policy_evidence,
        rule_results=rule_results,
        readiness_score=readiness_score or {},
    )
    model_latency_ms = elapsed_ms(judge_started_at)
    emit_observability_event(
        "MODEL_EXPLANATION_COMPLETED",
        metadata_from_state(
            state,
            model_id=judge_evaluation.get("model_id") or default_generation_model_id(),
            model_latency_ms=model_latency_ms,
            fallback_used=bool(judge_evaluation.get("fallback_used", True)),
            extra={
                "node": "Judge Agent",
                "purpose": "JUDGE_SUMMARY",
                "llm_used": judge_evaluation.get("llm_used", False),
                "verdict": judge_evaluation.get("verdict"),
            },
        ),
    )

    summary = f"Judge verdict: {judge_evaluation['verdict']} with score {judge_evaluation['judge_score']}."
    trace_item = make_node_trace(
        node_name="Judge Agent",
        node_type=NodeType.JUDGE.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "recommendation": adjudication_decision.get("recommendation"),
            "readiness_score": readiness_score,
            "next_action": next_action,
        },
        output_snapshot=judge_evaluation,
        evidence_used=policy_evidence,
        rule_results=rule_results,
        score=float(judge_evaluation["judge_score"]),
        score_breakdown={"breakdown": judge_evaluation["breakdown"]},
        scoring_method="DETERMINISTIC_JUDGE_SCORING",
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Judge Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
        score={
            "judge_score": judge_evaluation["judge_score"],
            "verdict": judge_evaluation["verdict"],
        },
    )
    audit_events: list[dict] = []
    summary_event_type = (
        "BEDROCK_JUDGE_SUMMARY_USED"
        if judge_evaluation.get("llm_used")
        else "BEDROCK_JUDGE_SUMMARY_FALLBACK"
    )
    audit_events = append_audit_event(
        {"audit_events": audit_events},
        event_type=summary_event_type,
        payload={
            "claim_id": claim_id,
            "purpose": "JUDGE_SUMMARY",
            "model_id": judge_evaluation.get("model_id"),
            "summary_source": judge_evaluation.get("summary_source"),
            "llm_used": judge_evaluation.get("llm_used", False),
            "fallback_used": judge_evaluation.get("fallback_used", True),
        },
    )["audit_events"]
    audit_state = append_audit_event(
        {"audit_events": audit_events},
        event_type="JUDGE_COMPLETED",
        payload={
            "claim_id": claim_id,
            "judge_score": judge_evaluation["judge_score"],
            "verdict": judge_evaluation["verdict"],
            "requires_human_review": judge_evaluation["requires_human_review"],
            "hallucination_detected": judge_evaluation["hallucination_detected"],
            "summary_source": judge_evaluation["summary_source"],
            "llm_used": judge_evaluation["llm_used"],
        },
    )

    requires_human_review = (
        state.get("requires_human_review", False)
        or judge_evaluation["requires_human_review"]
    )

    emit_observability_event(
        "NODE_COMPLETED",
        metadata_from_state(
            state,
            model_id=judge_evaluation.get("model_id") or default_generation_model_id(),
            model_latency_ms=model_latency_ms,
            total_latency_ms=elapsed_ms(node_started_at),
            fallback_used=bool(judge_evaluation.get("fallback_used", True)),
            human_review_required=requires_human_review,
            extra={
                "node": "Judge Agent",
                "judge_score": judge_evaluation.get("judge_score"),
                "verdict": judge_evaluation.get("verdict"),
            },
        ),
    )

    return {
        "judge_evaluation": judge_evaluation,
        "requires_human_review": requires_human_review,
        "current_node": "Judge Agent",
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }


def _attach_judge_summary(
    *,
    deterministic_evaluation: dict,
    policy_evidence: list[dict],
    rule_results: dict,
    readiness_score: dict,
) -> dict:
    summary_result = generate_judge_summary_with_bedrock(
        judge_evaluation=deterministic_evaluation,
        rule_results=rule_results,
        readiness_score=readiness_score,
        evidence_used=policy_evidence,
    )
    updated = dict(deterministic_evaluation)
    updated["judge_summary"] = summary_result["explanation"]
    updated["summary_source"] = (
        "BEDROCK_LLM" if summary_result["llm_used"] else "DETERMINISTIC_TEMPLATE"
    )
    updated["llm_used"] = bool(summary_result["llm_used"])
    updated["fallback_used"] = bool(summary_result["fallback_used"])
    updated["model_id"] = summary_result.get("model_id")
    return updated
