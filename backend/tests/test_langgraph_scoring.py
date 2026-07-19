from __future__ import annotations

from app.services.langgraph_adjudication_service import start_langgraph_adjudication
from app.services.scoring_service import ReadinessScoringService


def test_readiness_scoring_is_deterministic(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-APPROVE-1001")
    state = result["state"]

    scoring_service = ReadinessScoringService()
    rescored = scoring_service.score(
        claim=state["claim"],
        member=state.get("member"),
        provider=state.get("provider"),
        policy_evidence=state.get("policy_evidence", []),
        evidence_scoring_result=state.get("evidence_scoring_result"),
        rule_results=state.get("rule_results") or {},
        adjudication_decision=state.get("adjudication_decision"),
    )

    assert rescored["total_score"] == state["readiness_score"]["total_score"]
    assert rescored["decision_confidence"] == state["readiness_score"]["decision_confidence"]


def test_score_under_threshold_requires_human_review(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-ADJUST-1003")
    state = result["state"]

    assert state["readiness_score"]["requires_human_review"] is True
    assert state["adjudication_decision"]["recommendation"] == "APPROVE_PARTIAL"
    assert state["readiness_score"]["routing_reasons"]


def test_judge_summary_fallback_stays_deterministic(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-APPROVE-1001")
    judge = result["state"]["judge_evaluation"]

    assert judge["judge_score"] >= 0
    assert judge["verdict"] in {"PASS", "PASS_WITH_WARNING", "NEEDS_HUMAN_REVIEW", "FAIL"}
    assert judge["summary_source"] == "DETERMINISTIC_TEMPLATE"
    assert judge["llm_used"] is False
    assert judge["fallback_used"] is True
    assert judge["judge_summary"]


def test_strong_evidence_increases_policy_evidence_score():
    scoring_service = ReadinessScoringService()

    result = scoring_service.score(
        claim={"prior_auth_required": False},
        member={},
        provider={},
        policy_evidence=[
            {
                "source_title": "Dental Policy 2026",
                "source_section": "Preventive Care",
                "supports_field": "procedure_code_coverage",
                "evidence_strength": "STRONG",
                "selected_for_decision": True,
            }
        ],
        evidence_scoring_result={
            "selected_evidence": [
                {
                    "source_title": "Dental Policy 2026",
                    "source_section": "Preventive Care",
                    "supports_field": "procedure_code_coverage",
                    "evidence_strength": "STRONG",
                    "selected_for_decision": True,
                }
            ],
            "all_candidates": [
                {
                    "source_title": "Dental Policy 2026",
                    "source_section": "Preventive Care",
                    "supports_field": "procedure_code_coverage",
                    "evidence_strength": "STRONG",
                    "selected_for_decision": True,
                }
            ],
        },
        rule_results={
            "required_fields": {"passed": True},
            "eligibility": {"passed": True},
            "provider": {"passed": True},
            "fee_schedule": {"within_allowed_amount": True},
            "prior_authorization": {"passed": True},
            "duplicate_check": {"is_duplicate": False},
            "risk_flags": [],
        },
        adjudication_decision={"recommendation": "APPROVE"},
    )

    evidence_breakdown = next(
        item for item in result["breakdown"] if item.get("category") == "Policy Evidence Score"
    )
    assert evidence_breakdown["earned"] >= 15
    assert result["requires_human_review"] is False


def test_no_evidence_routes_to_human_review():
    scoring_service = ReadinessScoringService()

    result = scoring_service.score(
        claim={"prior_auth_required": False},
        member={},
        provider={},
        policy_evidence=[],
        evidence_scoring_result={
            "selected_evidence": [],
            "all_candidates": [],
        },
        rule_results={
            "required_fields": {"passed": True},
            "eligibility": {"passed": True},
            "provider": {"passed": True},
            "fee_schedule": {"within_allowed_amount": True},
            "prior_authorization": {"passed": True},
            "duplicate_check": {"is_duplicate": False},
            "risk_flags": [],
        },
        adjudication_decision={"recommendation": "APPROVE"},
    )

    evidence_breakdown = next(
        item for item in result["breakdown"] if item.get("category") == "Policy Evidence Score"
    )
    assert evidence_breakdown["earned"] == 0
    assert "No strong or moderate policy evidence found" in result["routing_reasons"]
    assert result["requires_human_review"] is True


def test_weak_evidence_routes_to_human_review():
    scoring_service = ReadinessScoringService()

    result = scoring_service.score(
        claim={"prior_auth_required": False},
        member={},
        provider={},
        policy_evidence=[],
        evidence_scoring_result={
            "selected_evidence": [],
            "all_candidates": [
                {
                    "source_title": "Weak Policy Note",
                    "source_section": "General",
                    "supports_field": "general_policy_support",
                    "evidence_strength": "WEAK",
                    "selected_for_decision": False,
                }
            ],
        },
        rule_results={
            "required_fields": {"passed": True},
            "eligibility": {"passed": True},
            "provider": {"passed": True},
            "fee_schedule": {"within_allowed_amount": True},
            "prior_authorization": {"passed": True},
            "duplicate_check": {"is_duplicate": False},
            "risk_flags": [],
        },
        adjudication_decision={"recommendation": "APPROVE"},
    )

    assert "Only weak evidence found" in result["routing_reasons"]
    assert result["requires_human_review"] is True


def test_moderate_evidence_with_risk_flag_routes_to_human_review():
    scoring_service = ReadinessScoringService()

    result = scoring_service.score(
        claim={"prior_auth_required": False},
        member={},
        provider={},
        policy_evidence=[
            {
                "source_title": "Vision Coverage Policy",
                "source_section": "Routine Vision",
                "supports_field": "procedure_code_coverage",
                "evidence_strength": "MODERATE",
                "selected_for_decision": True,
            }
        ],
        evidence_scoring_result={
            "selected_evidence": [
                {
                    "source_title": "Vision Coverage Policy",
                    "source_section": "Routine Vision",
                    "supports_field": "procedure_code_coverage",
                    "evidence_strength": "MODERATE",
                    "selected_for_decision": True,
                }
            ],
            "all_candidates": [
                {
                    "source_title": "Vision Coverage Policy",
                    "source_section": "Routine Vision",
                    "supports_field": "procedure_code_coverage",
                    "evidence_strength": "MODERATE",
                    "selected_for_decision": True,
                }
            ],
        },
        rule_results={
            "required_fields": {"passed": True},
            "eligibility": {"passed": True},
            "provider": {"passed": True},
            "fee_schedule": {"within_allowed_amount": True},
            "prior_authorization": {"passed": True},
            "duplicate_check": {"is_duplicate": False},
            "risk_flags": ["manual_pricing_review"],
        },
        adjudication_decision={"recommendation": "APPROVE"},
    )

    assert "Moderate evidence with risk flags requires human review" in result["routing_reasons"]
    assert result["requires_human_review"] is True
