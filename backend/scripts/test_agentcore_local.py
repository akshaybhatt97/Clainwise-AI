from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentcore_app import invoke
from app.db import SessionLocal, init_db
from app.models.claim import Claim
from app.models.enums import ClaimStatus


DEMO_CASES = [
    "CLM-DEMO-APPROVE",
    "CLM-DEMO-PARTIAL",
    "CLM-DEMO-DENY-INACTIVE",
]


def main() -> None:
    init_db()
    _ensure_demo_claims()

    for claim_id in DEMO_CASES:
        result = invoke(
            {
                "claim_id": claim_id,
                "mode": "adjudicate",
                "debug": False,
            }
        )
        routing_decision = result.get("routing_decision") or {}
        readiness_score = result.get("readiness_score") or {}
        top_evidence = list(result.get("top_evidence") or [])
        workflow_trace = list(result.get("workflow_trace_summary") or [])

        print(f"claim_id: {result.get('claim_id')}")
        print(f"run_id: {result.get('run_id')}")
        print(f"status: {result.get('status')}")
        print(f"recommendation: {result.get('recommendation')}")
        print(f"readiness_score.total_score: {readiness_score.get('total_score')}")
        print(f"requires_human_review: {result.get('requires_human_review')}")
        print(
            "routing reasons: "
            f"{routing_decision.get('routing_reasons') or routing_decision.get('reasons') or []}"
        )
        print(f"evidence count: {len(top_evidence)}")
        print(f"workflow trace node count: {len(workflow_trace)}")
        print("-" * 60)


def _ensure_demo_claims() -> None:
    today = date.today()
    demo_claims = [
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

    with SessionLocal() as session:
        existing_ids = {
            item[0]
            for item in session.query(Claim.claim_id)
            .filter(Claim.claim_id.in_(DEMO_CASES))
            .all()
        }
        to_add = [claim for claim in demo_claims if claim.claim_id not in existing_ids]
        if to_add:
            session.add_all(to_add)
            session.commit()


if __name__ == "__main__":
    main()
