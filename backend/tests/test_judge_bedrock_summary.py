from __future__ import annotations

from app.langgraph.nodes.judge import judge_node
from app.services.judge_scoring_service import JudgeScoringService


def _state() -> dict:
    return {
        "claim_id": "CLM-APPROVE-1001",
        "adjudication_decision": {
            "recommendation": "APPROVE",
            "approved_amount": 100.0,
            "denied_amount": 0.0,
            "reason_code": "CLEAN_CLAIM",
            "explanation": "Deterministic explanation.",
        },
        "policy_evidence": [
            {
                "source_title": "Vision Policy 2026",
                "source_section": "Routine Vision",
                "excerpt": "Routine vision exam is covered once per year.",
                "supports_field": "procedure_code_coverage",
            }
        ],
        "rule_results": {
            "failed_rules": [],
            "risk_flags": [],
        },
        "readiness_score": {
            "total_score": 92,
            "decision_confidence": 0.92,
            "risk_level": "LOW",
            "requires_human_review": False,
            "breakdown": [],
        },
        "next_action": "AUTO_READY",
        "requires_human_review": False,
    }


def test_bedrock_judge_summary_does_not_change_deterministic_verdict(monkeypatch):
    def fake_summary(**kwargs):
        return {
            "explanation": "Reviewer summary generated from Bedrock.",
            "limitations": ["Advisory summary only."],
            "used_evidence_ids": ["EVR-1"],
            "llm_used": True,
            "fallback_used": False,
            "model_id": "anthropic.test-model",
            "audit_event": {
                "event_type": "BEDROCK_LLM_USED",
                "purpose": "JUDGE_SUMMARY",
                "model_id": "anthropic.test-model",
                "guardrail_used": False,
                "fallback_used": False,
            },
        }

    monkeypatch.setattr(
        "app.langgraph.nodes.judge.generate_judge_summary_with_bedrock",
        fake_summary,
    )

    state = _state()
    baseline = JudgeScoringService().score(
        adjudication_decision=state["adjudication_decision"],
        policy_evidence=state["policy_evidence"],
        rule_results=state["rule_results"],
        readiness_score=state["readiness_score"],
        next_action=state["next_action"],
    )
    result = judge_node(state)
    judge = result["judge_evaluation"]

    assert judge["judge_score"] == baseline["judge_score"]
    assert judge["verdict"] == baseline["verdict"]
    assert judge["issues"] == baseline["issues"]
    assert judge["summary_source"] == "BEDROCK_LLM"
    assert judge["llm_used"] is True
    assert judge["fallback_used"] is False
    assert judge["judge_summary"] == "Reviewer summary generated from Bedrock."
    assert any(
        event["event_type"] == "BEDROCK_JUDGE_SUMMARY_USED"
        for event in result["audit_events"]
    )


def test_bedrock_judge_summary_fallback_emits_fallback_audit(monkeypatch):
    def fake_summary(**kwargs):
        return {
            "explanation": "Deterministic fallback summary.",
            "limitations": ["Fallback applied."],
            "used_evidence_ids": [],
            "llm_used": False,
            "fallback_used": True,
            "model_id": None,
            "audit_event": {
                "event_type": "BEDROCK_LLM_USED",
                "purpose": "JUDGE_SUMMARY",
                "model_id": None,
                "guardrail_used": False,
                "fallback_used": True,
            },
        }

    monkeypatch.setattr(
        "app.langgraph.nodes.judge.generate_judge_summary_with_bedrock",
        fake_summary,
    )

    state = _state()
    baseline = JudgeScoringService().score(
        adjudication_decision=state["adjudication_decision"],
        policy_evidence=state["policy_evidence"],
        rule_results=state["rule_results"],
        readiness_score=state["readiness_score"],
        next_action=state["next_action"],
    )
    result = judge_node(state)
    judge = result["judge_evaluation"]

    assert judge["judge_score"] == baseline["judge_score"]
    assert judge["verdict"] == baseline["verdict"]
    assert judge["issues"] == baseline["issues"]
    assert judge["summary_source"] == "DETERMINISTIC_TEMPLATE"
    assert judge["llm_used"] is False
    assert judge["fallback_used"] is True
    assert any(
        event["event_type"] == "BEDROCK_JUDGE_SUMMARY_FALLBACK"
        for event in result["audit_events"]
    )
