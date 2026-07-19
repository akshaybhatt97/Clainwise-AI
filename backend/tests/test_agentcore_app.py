from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import json

from sqlalchemy.orm import Session, sessionmaker

import agentcore_app
from app.models.claim import Claim
from app.models.enums import ClaimStatus


def test_agentcore_output_is_json_serializable_and_hides_secrets(test_db, monkeypatch):
    _configure_agentcore_test_db(test_db, monkeypatch)
    _seed_demo_claims(test_db)

    result = agentcore_app.invoke({"claim_id": "CLM-DEMO-APPROVE", "mode": "adjudicate"})
    serialized = json.dumps(result)

    assert result["status"] == "COMPLETED"
    assert result["claim_id"] == "CLM-DEMO-APPROVE"
    assert "OPENAI_API_KEY" not in serialized
    assert "AWS_SECRET_ACCESS_KEY" not in serialized
    assert "aws_secret_access_key" not in serialized
    assert "openai_api_key" not in serialized


def test_agentcore_partial_claim_requires_human_review(test_db, monkeypatch):
    _configure_agentcore_test_db(test_db, monkeypatch)
    _seed_demo_claims(test_db)

    result = agentcore_app.invoke({"claim_id": "CLM-DEMO-PARTIAL", "mode": "adjudicate"})

    assert result["status"] == "WAITING_FOR_HUMAN_REVIEW"
    assert result["recommendation"] == "APPROVE_PARTIAL"
    assert result["requires_human_review"] is True


def test_agentcore_approve_claim_completes_without_human_review(test_db, monkeypatch):
    _configure_agentcore_test_db(test_db, monkeypatch)
    _seed_demo_claims(test_db)

    result = agentcore_app.invoke({"claim_id": "CLM-DEMO-APPROVE", "mode": "adjudicate"})

    assert result["status"] == "COMPLETED"
    assert result["recommendation"] == "APPROVE"
    assert result["requires_human_review"] is False


def test_agentcore_missing_claim_returns_safe_failed_response(test_db, monkeypatch):
    _configure_agentcore_test_db(test_db, monkeypatch)

    result = agentcore_app.invoke({"claim_id": "CLM-DOES-NOT-EXIST", "mode": "adjudicate"})

    assert result["status"] == "FAILED"
    assert result["claim_id"] == "CLM-DOES-NOT-EXIST"
    assert result["recommendation"] is None
    assert result["top_evidence"] == []
    assert "not found" in result["error"].lower()


def _configure_agentcore_test_db(test_db: Session, monkeypatch) -> None:
    testing_session_local = sessionmaker(
        bind=test_db.get_bind(),
        autoflush=False,
        autocommit=False,
        class_=Session,
    )
    monkeypatch.setattr(agentcore_app, "SessionLocal", testing_session_local)
    monkeypatch.setattr(agentcore_app, "init_db", lambda: None)


def _seed_demo_claims(test_db: Session) -> None:
    today = date.today()
    claims = [
        Claim(
            claim_id="CLM-DEMO-APPROVE",
            member_id="MBR-1001",
            provider_id="PRV-2001",
            procedure_code="99213",
            diagnosis_code="J20.9",
            billed_amount=Decimal("125.00"),
            date_of_service=today - timedelta(days=40),
            place_of_service="Office",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
        Claim(
            claim_id="CLM-DEMO-PARTIAL",
            member_id="MBR-1003",
            provider_id="PRV-2003",
            procedure_code="70450",
            diagnosis_code="R51.9",
            billed_amount=Decimal("1850.00"),
            date_of_service=today - timedelta(days=41),
            place_of_service="Imaging Center",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
        Claim(
            claim_id="CLM-DEMO-DENY-INACTIVE",
            member_id="MBR-1002",
            provider_id="PRV-2001",
            procedure_code="80053",
            diagnosis_code="Z00.00",
            billed_amount=Decimal("85.00"),
            date_of_service=today - timedelta(days=42),
            place_of_service="Independent Lab",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
    ]

    existing_ids = {
        item[0]
        for item in test_db.query(Claim.claim_id)
        .filter(Claim.claim_id.in_([claim.claim_id for claim in claims]))
        .all()
    }
    to_add = [claim for claim in claims if claim.claim_id not in existing_ids]
    if to_add:
        test_db.add_all(to_add)
        test_db.commit()
