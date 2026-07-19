from __future__ import annotations

from datetime import date

from app.models.claim import Claim
from app.models.enums import ClaimStatus
from app.services.judge_scoring_service import JudgeScoringService
from app.services.langgraph_adjudication_service import (
    resume_langgraph_adjudication,
    start_langgraph_adjudication,
)


def test_partial_approval_claim_pauses_for_human_review(test_db):
    result = start_langgraph_adjudication(test_db, "CLM-ADJUST-1003")

    assert result["state"]["adjudication_decision"]["recommendation"] == "APPROVE_PARTIAL"
    assert result["state"]["readiness_score"]["breakdown"]
    assert any(
        item["name"] == "fee_schedule_alignment" and item["passed"] is False
        for item in result["state"]["readiness_score"]["breakdown"]
    )
    assert result["interrupt"] is not None
    assert result["status"] == "WAITING_FOR_HUMAN_REVIEW"


def test_resume_human_review_via_endpoint(client, test_db):
    start = start_langgraph_adjudication(test_db, "CLM-ADJUST-1003")
    run_id = start["run_id"]

    response = client.post(
        f"/api/v1/claims/CLM-ADJUST-1003/runs/{run_id}/resume-human-review",
        json={
            "final_decision": "ADJUSTED",
            "final_approved_amount": 975.0,
            "reviewer_comment": "Allowed amount confirmed after manual pricing review.",
            "reviewer_name": "Avery Johnson",
            "override_reason_category": "pricing_correction",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "COMPLETED"
    assert payload["interrupt"] is None

    claim = test_db.query(Claim).filter(Claim.claim_id == "CLM-ADJUST-1003").first()
    assert claim is not None
    assert claim.status == ClaimStatus.ADJUSTED


def test_judge_failure_routes_to_human_review(test_db, monkeypatch):
    original_score = JudgeScoringService.score

    def forced_fail_score(self, **kwargs):
        result = original_score(self, **kwargs)
        result.update(
            {
                "judge_score": 58,
                "verdict": "FAIL",
                "requires_human_review": True,
                "issues": list(dict.fromkeys(result["issues"] + ["Forced judge failure for routing validation."])),
            }
        )
        return result

    monkeypatch.setattr(JudgeScoringService, "score", forced_fail_score)

    claim = Claim(
        claim_id="CLM-JUDGE-FAIL-1010",
        member_id="MBR-1001",
        provider_id="PRV-2001",
        procedure_code="99999",
        diagnosis_code="Z13.9",
        billed_amount=50,
        date_of_service=date(2026, 7, 10),
        place_of_service="Office",
        prior_auth_required=False,
        status=ClaimStatus.PENDING,
    )
    test_db.add(claim)
    test_db.commit()

    result = start_langgraph_adjudication(test_db, "CLM-JUDGE-FAIL-1010")

    assert result["state"]["judge_evaluation"]["verdict"] in {"NEEDS_HUMAN_REVIEW", "FAIL"}
    assert result["interrupt"] is not None
