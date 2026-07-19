from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import SessionLocal, init_db
from app.models.claim import Claim
from app.models.enums import ClaimStatus, NetworkStatus
from app.models.member import Member
from app.models.policy_document import PolicyDocument
from app.models.provider import Provider


def reset_demo_data() -> None:
    with SessionLocal() as session:
        session.query(Claim).delete()
        session.query(PolicyDocument).delete()
        session.query(Member).delete()
        session.query(Provider).delete()
        session.commit()


def seed_members() -> list[Member]:
    today = date.today()
    return [
        Member(
            member_id="MBR-1001",
            full_name="Jordan Hayes",
            plan_id="PPO-GOLD-100",
            coverage_start=today - timedelta(days=400),
            coverage_end=today + timedelta(days=180),
            is_active=True,
        ),
        Member(
            member_id="MBR-1002",
            full_name="Taylor Brooks",
            plan_id="HMO-SILVER-210",
            coverage_start=today - timedelta(days=800),
            coverage_end=today - timedelta(days=30),
            is_active=False,
        ),
        Member(
            member_id="MBR-1003",
            full_name="Casey Morgan",
            plan_id="EPO-CORE-330",
            coverage_start=today - timedelta(days=200),
            coverage_end=today + timedelta(days=365),
            is_active=True,
        ),
        Member(
            member_id="MBR-1004",
            full_name="Avery Bennett",
            plan_id="PPO-PLUS-410",
            coverage_start=today - timedelta(days=120),
            coverage_end=today + timedelta(days=240),
            is_active=True,
        ),
        Member(
            member_id="MBR-1005",
            full_name="Riley Foster",
            plan_id="HDHP-5500-520",
            coverage_start=today - timedelta(days=90),
            coverage_end=today + timedelta(days=275),
            is_active=True,
        ),
    ]


def seed_providers() -> list[Provider]:
    return [
        Provider(
            provider_id="PRV-2001",
            name="North Ridge Family Medicine",
            network_status=NetworkStatus.IN_NETWORK,
        ),
        Provider(
            provider_id="PRV-2002",
            name="Metro Surgical Associates",
            network_status=NetworkStatus.IN_NETWORK,
        ),
        Provider(
            provider_id="PRV-2003",
            name="Cedar Imaging Center",
            network_status=NetworkStatus.IN_NETWORK,
        ),
        Provider(
            provider_id="PRV-2004",
            name="Harbor Specialty Clinic",
            network_status=NetworkStatus.OUT_OF_NETWORK,
        ),
        Provider(
            provider_id="PRV-2005",
            name="Summit Ambulatory Care",
            network_status=NetworkStatus.IN_NETWORK,
        ),
    ]


def seed_claims() -> list[Claim]:
    today = date.today()
    duplicate_service_day = today - timedelta(days=12)
    return [
        Claim(
            claim_id="CLM-APPROVE-1001",
            member_id="MBR-1001",
            provider_id="PRV-2001",
            procedure_code="99213",
            diagnosis_code="J20.9",
            billed_amount=Decimal("125.00"),
            date_of_service=today - timedelta(days=14),
            place_of_service="Office",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
        Claim(
            claim_id="CLM-INACTIVE-1002",
            member_id="MBR-1002",
            provider_id="PRV-2001",
            procedure_code="80053",
            diagnosis_code="Z00.00",
            billed_amount=Decimal("85.00"),
            date_of_service=today - timedelta(days=10),
            place_of_service="Independent Lab",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
        Claim(
            claim_id="CLM-ADJUST-1003",
            member_id="MBR-1003",
            provider_id="PRV-2003",
            procedure_code="70450",
            diagnosis_code="R51.9",
            billed_amount=Decimal("1850.00"),
            date_of_service=today - timedelta(days=21),
            place_of_service="Imaging Center",
            prior_auth_required=False,
            status=ClaimStatus.AI_REVIEWED,
        ),
        Claim(
            claim_id="CLM-PRIORAUTH-1004",
            member_id="MBR-1004",
            provider_id="PRV-2002",
            procedure_code="27447",
            diagnosis_code="M17.11",
            billed_amount=Decimal("18250.00"),
            date_of_service=today - timedelta(days=7),
            place_of_service="Outpatient Hospital",
            prior_auth_required=True,
            status=ClaimStatus.HUMAN_REVIEW_REQUIRED,
        ),
        Claim(
            claim_id="CLM-DUPL-A-1005",
            member_id="MBR-1005",
            provider_id="PRV-2005",
            procedure_code="97110",
            diagnosis_code="M54.50",
            billed_amount=Decimal("220.00"),
            date_of_service=duplicate_service_day,
            place_of_service="Physical Therapy Center",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
        Claim(
            claim_id="CLM-OON-1006",
            member_id="MBR-1001",
            provider_id="PRV-2004",
            procedure_code="90837",
            diagnosis_code="F41.1",
            billed_amount=Decimal("310.00"),
            date_of_service=today - timedelta(days=4),
            place_of_service="Telehealth",
            prior_auth_required=False,
            status=ClaimStatus.AI_REVIEWED,
        ),
        Claim(
            claim_id="CLM-MISSINGDX-1007",
            member_id="MBR-1003",
            provider_id="PRV-2001",
            procedure_code="93000",
            diagnosis_code="",
            billed_amount=Decimal("140.00"),
            date_of_service=today - timedelta(days=3),
            place_of_service="Office",
            prior_auth_required=False,
            status=ClaimStatus.HUMAN_REVIEW_REQUIRED,
        ),
        Claim(
            claim_id="CLM-MANUAL-1008",
            member_id="MBR-1004",
            provider_id="PRV-2005",
            procedure_code="J3490",
            diagnosis_code="D48.9",
            billed_amount=Decimal("6400.00"),
            date_of_service=today - timedelta(days=1),
            place_of_service="Ambulatory Surgery Center",
            prior_auth_required=False,
            status=ClaimStatus.HUMAN_REVIEW_REQUIRED,
        ),
        Claim(
            claim_id="CLM-VISION-VIDEO-1009",
            member_id="MBR-1001",
            provider_id="PRV-2003",
            procedure_code="92014",
            diagnosis_code="H52.4",
            billed_amount=Decimal("265.00"),
            date_of_service=today - timedelta(days=2),
            place_of_service="Vision Center",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
    ]


def seed_policy_documents() -> list[PolicyDocument]:
    return [
        PolicyDocument(
            title="PPO Gold Preventive and Primary Care Coverage",
            document_type="policy",
            content=(
                "Routine office visits, preventive care, and common evaluation and management services are covered "
                "when medically necessary and billed by an in-network provider."
            ),
            version="2026.1",
        ),
        PolicyDocument(
            title="Advanced Imaging Medical Necessity Rules",
            document_type="policy",
            content=(
                "CT and MRI services require symptom-supported diagnosis coding and may be adjusted to the plan "
                "allowable amount when billed above contracted rates."
            ),
            version="2026.1",
        ),
        PolicyDocument(
            title="Out-of-Network Behavioral Health Reimbursement Policy",
            document_type="policy",
            content=(
                "Out-of-network behavioral health claims may reimburse at the plan's usual and customary limit and "
                "may require additional member cost share."
            ),
            version="2026.1",
        ),
        PolicyDocument(
            title="Vision Evaluation and Refraction Coverage Policy",
            document_type="policy",
            content=(
                "Routine vision evaluations and refraction-related services are covered when billed by an in-network "
                "vision provider. Reimbursement may be adjusted to the plan allowable amount when submitted charges "
                "exceed contracted rates."
            ),
            version="2026.1",
        ),
        PolicyDocument(
            title="2026 Professional Fee Schedule",
            document_type="fee_schedule",
            content=(
                "Sample allowable amounts: 99213=$125.00, 80053=$42.00, 70450=$975.00, 97110=$110.00, "
                "90837=$180.00, 93000=$95.00, 92014=$145.00."
            ),
            version="2026.1",
        ),
        PolicyDocument(
            title="Prior Authorization Rule Set for Elective Procedures",
            document_type="prior_authorization_rule",
            content=(
                "Elective joint replacement and selected high-cost procedures require prior authorization before the "
                "date of service unless an emergency exception is documented."
            ),
            version="2026.1",
        ),
    ]


def main() -> None:
    init_db()
    reset_demo_data()

    with SessionLocal() as session:
        members = seed_members()
        providers = seed_providers()
        claims = seed_claims()
        documents = seed_policy_documents()

        session.add_all(members)
        session.add_all(providers)
        session.add_all(claims)
        session.add_all(documents)
        session.commit()

    print("Seed complete.")
    print("Members: 5")
    print("Providers: 5")
    print("Claims: 9")
    print("Policy documents: 4")
    print("Fee schedule documents: 1")
    print("Prior authorization rule documents: 1")
    print(
        "Scenarios: clean approval, inactive member, over-allowable, prior auth, duplicate-like, "
        "out-of-network, missing diagnosis, manual review, vision over-allowable video case"
    )


if __name__ == "__main__":
    main()
