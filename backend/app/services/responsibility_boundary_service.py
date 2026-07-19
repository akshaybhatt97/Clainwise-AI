from __future__ import annotations

from typing import Any


def build_responsibility_boundary(run_details: dict[str, Any]) -> dict[str, Any]:
    workflow_trace = run_details.get("workflow_trace", []) or []
    judge_evaluation = run_details.get("judge_evaluation") or {}
    audit_logs = run_details.get("audit_logs", []) or []
    human_review = run_details.get("human_review")

    retrieval_details = _find_workflow_details(workflow_trace, "Policy Retrieval Agent")
    retrieval_method = str(retrieval_details.get("retrieval_method") or "")

    bedrock_kb_used = retrieval_method == "BEDROCK_KB_VECTOR" or any(
        _matches_event(log, "BEDROCK_RETRIEVAL_USED") for log in audit_logs
    )
    evidence_scoring_used = bool(retrieval_details) and (
        any(
            retrieval_details.get(key, 0) > 0
            for key in ("strong_count", "moderate_count", "weak_count", "rejected_count")
        )
        or bool(run_details.get("evidence_lineage"))
    )
    rule_engine_used = any(
        _find_workflow_details(workflow_trace, node_name)
        for node_name in [
            "Eligibility Agent",
            "Provider Network Agent",
            "Rule Check Agent",
            "Adjudication Agent",
        ]
    )
    readiness_scoring_used = bool(_find_workflow_details(workflow_trace, "Readiness Scoring Agent")) or bool(
        run_details.get("readiness_score")
    )
    judge_scoring_used = bool(_find_workflow_details(workflow_trace, "Judge Agent")) or bool(
        run_details.get("judge_evaluation")
    )
    bedrock_llm_used = bool(judge_evaluation.get("llm_used")) or any(
        _matches_event(log, "BEDROCK_JUDGE_SUMMARY_USED")
        or _matches_event(log, "BEDROCK_LLM_USED")
        for log in audit_logs
    )
    human_reviewer_used = human_review is not None

    layers = [
        {
            "layer": "Bedrock Knowledge Base",
            "used_for": "Policy evidence retrieval",
            "method": "Embedding/vector retrieval",
            "decision_authority": "Evidence only",
            "was_used": bedrock_kb_used,
        },
        {
            "layer": "Evidence scoring service",
            "used_for": "Ranks retrieved policy chunks",
            "method": "Deterministic scoring",
            "decision_authority": "Evidence selection",
            "was_used": evidence_scoring_used,
        },
        {
            "layer": "Rule engine",
            "used_for": "Eligibility, provider, prior auth, fee schedule, duplicate checks",
            "method": "Deterministic validation",
            "decision_authority": "Claim validation",
            "was_used": rule_engine_used,
        },
        {
            "layer": "Readiness scoring",
            "used_for": "Confidence, risk, and review routing readiness",
            "method": "Deterministic scoring",
            "decision_authority": "Routing support",
            "was_used": readiness_scoring_used,
        },
        {
            "layer": "Judge scoring",
            "used_for": "Recommendation quality review and issue detection",
            "method": "Deterministic scoring",
            "decision_authority": "Quality control support",
            "was_used": judge_scoring_used,
        },
        {
            "layer": "Bedrock LLM",
            "used_for": "Reviewer explanation and judge summary",
            "method": "LLM-assisted text generation",
            "decision_authority": "No decision authority",
            "was_used": bedrock_llm_used,
        },
        {
            "layer": "Human reviewer",
            "used_for": "Final decision",
            "method": "Human-in-the-loop review",
            "decision_authority": "Final authority",
            "was_used": human_reviewer_used,
        },
    ]

    return {
        "layers": layers,
        "summary": (
            "Bedrock retrieves and explains. Deterministic services score and route. "
            "Human reviewer decides."
        ),
    }


def _find_workflow_details(
    workflow_trace: list[dict[str, Any]],
    node_name: str,
) -> dict[str, Any]:
    for item in workflow_trace:
        if item.get("node") == node_name:
            return item.get("details") or {}
    return {}


def _matches_event(log: Any, event_type: str) -> bool:
    if not isinstance(log, dict):
        return False
    return str(log.get("event_type") or "") == event_type
