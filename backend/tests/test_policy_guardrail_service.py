from __future__ import annotations

from app.services.policy_guardrail_service import validate_agent_output_policy


def test_policy_guardrail_requires_review_for_partial_approval_and_low_score():
    result = validate_agent_output_policy(
        adjudication_decision={
            "recommendation": "APPROVE_PARTIAL",
            "approved_amount": 120.0,
            "explanation": "Fee schedule supports a partial payment outcome.",
            "evidence_used": [
                {
                    "candidate_id": "cand-1",
                    "source_title": "Dental Fee Schedule 2026",
                }
            ],
        },
        readiness_score={"total_score": 72},
        judge_evaluation={"requires_human_review": False},
        rule_results={
            "fee_schedule": {"allowed_amount": 100.0},
            "duplicate_check": {"is_duplicate": False},
            "prior_authorization": {"passed": True},
        },
        evidence_scoring_result={
            "selected_evidence": [
                {
                    "candidate_id": "cand-1",
                    "source_title": "Dental Fee Schedule 2026",
                    "evidence_strength": "STRONG",
                    "selected_for_decision": True,
                }
            ],
            "all_candidates": [
                {
                    "candidate_id": "cand-1",
                    "source_title": "Dental Fee Schedule 2026",
                    "evidence_strength": "STRONG",
                    "selected_for_decision": True,
                }
            ],
        },
    )

    assert result["policy_passed"] is False
    assert result["forced_human_review"] is True
    codes = {item["code"] for item in result["violations"]}
    assert "RECOMMENDATION_APPROVE_PARTIAL_REQUIRES_HUMAN_REVIEW" in codes
    assert "READINESS_SCORE_BELOW_THRESHOLD" in codes
    assert "APPROVED_AMOUNT_EXCEEDS_ALLOWED_AMOUNT" in codes


def test_policy_guardrail_detects_unsupported_evidence_reference():
    result = validate_agent_output_policy(
        adjudication_decision={
            "recommendation": "APPROVE",
            "approved_amount": 85.0,
            "explanation": (
                "Routine Vision Policy 2026 supports the service, and Legacy Exclusion Memo blocks a broader denial."
            ),
            "evidence_used": [
                {
                    "candidate_id": "cand-selected",
                    "source_title": "Routine Vision Policy 2026",
                },
                {
                    "candidate_id": "cand-rejected",
                    "source_title": "Legacy Exclusion Memo",
                },
            ],
        },
        readiness_score={"total_score": 92},
        judge_evaluation={"requires_human_review": False},
        rule_results={
            "fee_schedule": {"allowed_amount": 100.0},
            "duplicate_check": {"is_duplicate": False},
            "prior_authorization": {"passed": True},
        },
        evidence_scoring_result={
            "selected_evidence": [
                {
                    "candidate_id": "cand-selected",
                    "source_title": "Routine Vision Policy 2026",
                    "evidence_strength": "STRONG",
                    "selected_for_decision": True,
                }
            ],
            "all_candidates": [
                {
                    "candidate_id": "cand-selected",
                    "source_title": "Routine Vision Policy 2026",
                    "evidence_strength": "STRONG",
                    "selected_for_decision": True,
                },
                {
                    "candidate_id": "cand-rejected",
                    "source_title": "Legacy Exclusion Memo",
                    "evidence_strength": "REJECTED",
                    "selected_for_decision": False,
                },
            ],
        },
    )

    assert result["policy_passed"] is False
    codes = {item["code"] for item in result["violations"]}
    assert "UNSUPPORTED_EVIDENCE_REFERENCE" in codes


def test_policy_guardrail_flags_weak_or_missing_evidence():
    result = validate_agent_output_policy(
        adjudication_decision={
            "recommendation": "APPROVE",
            "approved_amount": 60.0,
            "explanation": "Approval recommendation generated with limited support.",
            "evidence_used": [],
        },
        readiness_score={"total_score": 90},
        judge_evaluation={"requires_human_review": False},
        rule_results={
            "fee_schedule": {"allowed_amount": 60.0},
            "duplicate_check": {"is_duplicate": False},
            "prior_authorization": {"passed": True},
        },
        evidence_scoring_result={
            "selected_evidence": [],
            "all_candidates": [
                {
                    "candidate_id": "cand-weak",
                    "source_title": "General Note",
                    "evidence_strength": "WEAK",
                    "selected_for_decision": False,
                }
            ],
        },
    )

    assert result["forced_human_review"] is True
    codes = {item["code"] for item in result["violations"]}
    assert "INSUFFICIENT_POLICY_EVIDENCE" in codes
