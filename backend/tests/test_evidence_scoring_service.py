from __future__ import annotations

from app.services.evidence_scoring_service import (
    SCORING_METHOD,
    score_evidence_candidates,
)


def build_claim(**overrides: object) -> dict:
    claim = {
        "procedure_code": "D1110",
        "diagnosis_code": "K02.9",
        "place_of_service": "Office",
        "prior_auth_required": False,
        "billed_amount": 125.0,
    }
    claim.update(overrides)
    return claim


def build_member(**overrides: object) -> dict:
    member = {"plan_id": "DV-PPO-2026"}
    member.update(overrides)
    return member


def build_provider(**overrides: object) -> dict:
    provider = {"network_status": "IN_NETWORK"}
    provider.update(overrides)
    return provider


def test_scores_strong_evidence_candidate() -> None:
    result = score_evidence_candidates(
        candidates=[
            {
                "source_type": "POLICY_DOCUMENT",
                "source_title": "Dental Policy Document 2026",
                "source_section": "Preventive Services",
                "excerpt": (
                    "DV-PPO-2026 dental D1110 K02.9 office preventive cleaning "
                    "is covered for in network providers."
                ),
                "bedrock_score": 0.82,
                "metadata": {
                    "document_type": "dental_policy",
                    "claim_type": "dental",
                    "version": "2026",
                },
                "retrieval_method": "BEDROCK_KB_VECTOR",
            }
        ],
        claim=build_claim(),
        member=build_member(),
        provider=build_provider(),
    )

    candidate = result["all_candidates"][0]
    assert candidate["evidence_strength"] == "STRONG"
    assert candidate["selected_for_decision"] is True
    assert candidate["final_relevance_score"] >= 80
    assert candidate["rejection_reason"] is None
    assert result["selected_count"] == 1
    assert result["strong_count"] == 1
    assert result["scoring_method"] == SCORING_METHOD


def test_scores_moderate_evidence_candidate() -> None:
    result = score_evidence_candidates(
        candidates=[
            {
                "source_type": "POLICY_DOCUMENT",
                "source_title": "Dental Benefit Policy",
                "source_section": "General Coverage",
                "excerpt": (
                    "DV-PPO-2026 dental office benefits are available for "
                    "preventive services from in network providers."
                ),
                "bedrock_score": 0.68,
                "metadata": {
                    "document_type": "dental_policy",
                    "claim_type": "dental",
                    "version": "2025",
                },
                "retrieval_method": "BEDROCK_KB_VECTOR",
            }
        ],
        claim=build_claim(),
        member=build_member(),
        provider=build_provider(),
    )

    candidate = result["all_candidates"][0]
    assert candidate["evidence_strength"] == "MODERATE"
    assert candidate["selected_for_decision"] is True
    assert 65 <= candidate["final_relevance_score"] < 80
    assert result["moderate_count"] == 1


def test_scores_weak_evidence_candidate() -> None:
    result = score_evidence_candidates(
        candidates=[
            {
                "source_type": "POLICY_DOCUMENT",
                "source_title": "Legacy Vision Reference",
                "source_section": "Historical Notes",
                "excerpt": "Archived office guidance for member benefit review.",
                "bedrock_score": 0.72,
                "metadata": {
                    "document_type": "reference_note",
                    "claim_type": "vision",
                    "version": "2024",
                },
                "retrieval_method": "BEDROCK_KB_VECTOR",
            }
        ],
        claim=build_claim(),
        member=build_member(),
        provider=build_provider(),
    )

    candidate = result["all_candidates"][0]
    assert candidate["evidence_strength"] == "WEAK"
    assert candidate["selected_for_decision"] is False
    assert 50 <= candidate["final_relevance_score"] < 65
    assert candidate["rejection_reason"] == "Weak evidence score"
    assert result["weak_count"] == 1


def test_scores_rejected_evidence_candidate() -> None:
    result = score_evidence_candidates(
        candidates=[
            {
                "source_type": "POLICY_DOCUMENT",
                "source_title": "Unrelated Source",
                "source_section": "Miscellaneous",
                "excerpt": "Generic archival note without claim matching detail.",
                "bedrock_score": 0.2,
                "metadata": {
                    "document_type": "reference_note",
                    "claim_type": "other",
                    "version": "2023",
                },
                "retrieval_method": "BEDROCK_KB_VECTOR",
            }
        ],
        claim=build_claim(),
        member=build_member(),
        provider=build_provider(),
    )

    candidate = result["all_candidates"][0]
    assert candidate["evidence_strength"] == "REJECTED"
    assert candidate["selected_for_decision"] is False
    assert candidate["final_relevance_score"] < 50
    assert candidate["rejection_reason"] == "Below evidence threshold"
    assert result["rejected_count"] == 1
