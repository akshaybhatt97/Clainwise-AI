from __future__ import annotations

from app.services.bedrock_client import BedrockOperationResult
from app.services.bedrock_explanation_service import (
    generate_adjudication_explanation_with_bedrock,
    generate_judge_summary_with_bedrock,
)


def _sample_claim() -> dict:
    return {
        "claim_id": "CLM-APPROVE-1001",
        "member_id": "MBR-1001",
        "procedure_code": "D1110",
        "diagnosis_code": "K02.9",
        "billed_amount": 125.0,
        "date_of_service": "2026-07-01",
        "place_of_service": "Office",
        "prior_auth_required": False,
        "status": "PENDING",
        "full_name": "Should Not Be Sent",
    }


def _sample_rule_results() -> dict:
    return {
        "failed_rules": ["fee_schedule"],
        "risk_flags": ["pricing"],
        "fee_schedule": {"allowed_amount": 100.0, "billed_amount": 125.0},
    }


def _sample_readiness_score() -> dict:
    return {
        "total_score": 82,
        "decision_confidence": 0.82,
        "risk_level": "MEDIUM",
        "requires_human_review": True,
        "routing_reasons": ["fee schedule mismatch"],
        "breakdown": [{"name": "fee_schedule_alignment", "passed": False}],
    }


def _sample_decision() -> dict:
    return {
        "recommendation": "APPROVE_PARTIAL",
        "approved_amount": 100.0,
        "denied_amount": 25.0,
        "reason_code": "FEE_SCHEDULE_LIMIT",
        "confidence": 0.82,
        "human_review_recommended": True,
        "routing_decision": "UNCHANGED",
    }


def _sample_judge() -> dict:
    return {
        "judge_score": 78,
        "verdict": "PASS_WITH_WARNING",
        "requires_human_review": True,
        "hallucination_detected": False,
        "policy_evidence_used_correctly": True,
        "issues": ["Fee schedule mismatch requires reviewer confirmation."],
    }


def _sample_evidence() -> list[dict]:
    return [
        {
            "evidence_id": "EVR-123",
            "source_title": "Dental Fee Schedule 2026",
            "source_section": "Preventive",
            "excerpt": "D1110 allowed amount is 100 for in-network preventive services.",
            "supports_field": "procedure_code_coverage",
        }
    ]


def test_disabled_mode_returns_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.bedrock_settings.enable_bedrock_explanations",
        False,
    )

    result = generate_adjudication_explanation_with_bedrock(
        claim=_sample_claim(),
        rule_results=_sample_rule_results(),
        readiness_score=_sample_readiness_score(),
        adjudication_decision=_sample_decision(),
        evidence_used=_sample_evidence(),
    )

    assert result["fallback_used"] is True
    assert result["llm_used"] is False
    assert result["audit_event"]["fallback_used"] is True


def test_missing_config_returns_fallback(monkeypatch):
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.bedrock_settings.enable_bedrock_judge_summary",
        True,
    )
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.BedrockClient.judge_summary_enabled",
        property(lambda self: False),
    )

    result = generate_judge_summary_with_bedrock(
        judge_evaluation=_sample_judge(),
        rule_results=_sample_rule_results(),
        readiness_score=_sample_readiness_score(),
        evidence_used=_sample_evidence(),
    )

    assert result["fallback_used"] is True
    assert result["llm_used"] is False


def test_successful_mocked_bedrock_response_returns_explanation(monkeypatch):
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.bedrock_settings.enable_bedrock_explanations",
        True,
    )
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.BedrockClient.explanation_enabled",
        property(lambda self: True),
    )
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.bedrock_settings.bedrock_generation_model_id",
        "anthropic.test-model",
    )

    def fake_converse(self, **kwargs):
        return BedrockOperationResult(
            enabled=True,
            used=True,
            success=True,
            payload={
                "output": {
                    "message": {
                        "content": [
                            {
                                "text": (
                                    '{"explanation":"Allowed amount aligns with the selected fee schedule evidence.",'
                                    '"limitations":["Narrative is advisory only."],'
                                    '"used_evidence_ids":["EVR-123"]}'
                                )
                            }
                        ]
                    }
                }
            },
        )

    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.BedrockClient.converse",
        fake_converse,
    )

    result = generate_adjudication_explanation_with_bedrock(
        claim=_sample_claim(),
        rule_results=_sample_rule_results(),
        readiness_score=_sample_readiness_score(),
        adjudication_decision=_sample_decision(),
        evidence_used=_sample_evidence(),
    )

    assert result["fallback_used"] is False
    assert result["llm_used"] is True
    assert result["used_evidence_ids"] == ["EVR-123"]
    assert result["model_id"] == "anthropic.test-model"


def test_invalid_bedrock_output_returns_fallback(monkeypatch):
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.bedrock_settings.enable_bedrock_judge_summary",
        True,
    )
    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.BedrockClient.judge_summary_enabled",
        property(lambda self: True),
    )

    def fake_converse(self, **kwargs):
        return BedrockOperationResult(
            enabled=True,
            used=True,
            success=True,
            payload={
                "output": {
                    "message": {
                        "content": [{"text": '{"bad_json":"missing required fields"}'}]
                    }
                }
            },
        )

    monkeypatch.setattr(
        "app.services.bedrock_explanation_service.BedrockClient.converse",
        fake_converse,
    )

    result = generate_judge_summary_with_bedrock(
        judge_evaluation=_sample_judge(),
        rule_results=_sample_rule_results(),
        readiness_score=_sample_readiness_score(),
        evidence_used=_sample_evidence(),
    )

    assert result["fallback_used"] is True
    assert result["llm_used"] is False
