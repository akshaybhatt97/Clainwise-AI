from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
EVAL_DATASET = REPO_ROOT / "evals" / "claimwise_eval_cases.jsonl"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentcore_app import invoke
from app.db import SessionLocal, init_db
from app.models.claim import Claim
from app.models.enums import ClaimStatus, NetworkStatus
from app.models.member import Member
from app.models.policy_document import PolicyDocument
from app.models.provider import Provider
from scripts.seed import seed_members, seed_policy_documents, seed_providers


def main() -> None:
    init_db()
    _ensure_seed_reference_data()
    _ensure_eval_demo_claims()

    cases = _load_eval_cases(EVAL_DATASET)
    passed = 0

    for case in cases:
        result = invoke(
            {
                "claim_id": case["claim_id"],
                "mode": "adjudicate",
                "debug": True,
            }
        )
        evaluation = _evaluate_case(case, result)
        status_label = "PASS" if evaluation["passed"] else "FAIL"
        if evaluation["passed"]:
            passed += 1

        print(f"[{status_label}] {case['case_id']} :: {case['claim_id']}")
        print(f"  recommendation: {result.get('recommendation')}")
        print(f"  status: {result.get('status')}")
        print(
            "  readiness_score: "
            f"{(result.get('readiness_score') or {}).get('total_score')}"
        )
        print(f"  requires_human_review: {result.get('requires_human_review')}")
        print(f"  checks_passed: {evaluation['passed_checks']}/{evaluation['total_checks']}")
        if evaluation["failures"]:
            print("  failures:")
            for failure in evaluation["failures"]:
                print(f"    - {failure}")
        print()

    print(f"Summary: {passed}/{len(cases)} cases passed")


def _load_eval_cases(path: Path) -> list[dict]:
    cases: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        cases.append(json.loads(line))
    return cases


def _evaluate_case(case: dict, result: dict) -> dict:
    expected = case.get("expected", {})
    debug_state = result.get("debug_state") or {}
    decision = debug_state.get("adjudication_decision") or {}
    routing_decision = result.get("routing_decision") or {}
    readiness_score = result.get("readiness_score") or {}
    workflow_trace = list(result.get("workflow_trace_summary") or [])
    audit_summary = result.get("audit_summary") or {}

    checks: list[tuple[bool, str]] = []

    if "recommendation" in expected:
        checks.append(
            (
                result.get("recommendation") == expected["recommendation"],
                f"expected recommendation {expected['recommendation']}, got {result.get('recommendation')}",
            )
        )

    if "requires_human_review" in expected:
        checks.append(
            (
                bool(result.get("requires_human_review")) == bool(expected["requires_human_review"]),
                (
                    "expected requires_human_review "
                    f"{expected['requires_human_review']}, got {result.get('requires_human_review')}"
                ),
            )
        )

    if "allowed_statuses" in expected:
        checks.append(
            (
                result.get("status") in expected["allowed_statuses"],
                f"expected status in {expected['allowed_statuses']}, got {result.get('status')}",
            )
        )

    total_score = readiness_score.get("total_score")
    if "readiness_score_min" in expected:
        checks.append(
            (
                isinstance(total_score, (int, float)) and total_score >= expected["readiness_score_min"],
                f"expected readiness_score >= {expected['readiness_score_min']}, got {total_score}",
            )
        )
    if "readiness_score_max" in expected:
        checks.append(
            (
                isinstance(total_score, (int, float)) and total_score <= expected["readiness_score_max"],
                f"expected readiness_score <= {expected['readiness_score_max']}, got {total_score}",
            )
        )

    combined_reason_text = " ".join(
        [
            " ".join(str(item) for item in (routing_decision.get("routing_reasons") or [])),
            " ".join(str(item) for item in (routing_decision.get("reasons") or [])),
            str(decision.get("reason_code") or ""),
            str(decision.get("explanation") or ""),
        ]
    ).lower()
    for phrase in expected.get("routing_reason_contains", []):
        checks.append(
            (
                phrase.lower() in combined_reason_text,
                f"expected routing/support packet to include phrase '{phrase}'",
            )
        )

    checks.append(
        (
            isinstance(total_score, (int, float)),
            "expected deterministic readiness_score.total_score to be present",
        )
    )
    checks.append(
        (
            len(workflow_trace) > 0,
            "expected workflow trace summary to be present",
        )
    )
    checks.append(
        (
            int(audit_summary.get("total_events", 0)) > 0,
            "expected audit summary to report at least one event",
        )
    )
    checks.append(
        (
            _evidence_grounded(debug_state),
            "expected adjudication evidence to be grounded in retrieved policy evidence",
        )
    )
    checks.append(
        (
            _no_sensitive_data_exposed(result),
            "expected output to avoid secrets or credential-like fields",
        )
    )

    failures = [message for passed, message in checks if not passed]
    return {
        "passed": not failures,
        "failures": failures,
        "passed_checks": len(checks) - len(failures),
        "total_checks": len(checks),
    }


def _evidence_grounded(debug_state: dict) -> bool:
    decision = debug_state.get("adjudication_decision") or {}
    evidence_used = list(decision.get("evidence_used") or [])
    if not evidence_used:
        return True

    selected_titles = {
        str(item.get("source_title") or "").strip()
        for item in debug_state.get("policy_evidence", [])
        if item.get("source_title")
    }
    for item in evidence_used:
        title = str(item.get("source_title") or "").strip()
        if title and title not in selected_titles:
            return False
    return True


def _no_sensitive_data_exposed(result: dict) -> bool:
    serialized = json.dumps(result).lower()
    blocked_markers = [
        "aws_secret_access_key",
        "aws_access_key_id",
        "openai_api_key",
        "bedrock_guardrail_id",
        "secret",
        "password",
        "token",
    ]
    return not any(marker in serialized for marker in blocked_markers)


def _ensure_seed_reference_data() -> None:
    with SessionLocal() as session:
        if session.query(Member).count() == 0:
            session.add_all(seed_members())
        if session.query(Provider).count() == 0:
            session.add_all(seed_providers())
        if session.query(PolicyDocument).count() == 0:
            session.add_all(seed_policy_documents())
        session.commit()


def _ensure_eval_demo_claims() -> None:
    today = date.today()
    duplicate_service_day = today - timedelta(days=55)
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
        Claim(
            claim_id="CLM-DEMO-PRIOR-AUTH",
            member_id="MBR-1004",
            provider_id="PRV-2002",
            procedure_code="27447",
            diagnosis_code="M17.11",
            billed_amount=Decimal("18250.00"),
            date_of_service=today - timedelta(days=43),
            place_of_service="Outpatient Hospital",
            prior_auth_required=True,
            status=ClaimStatus.PENDING,
        ),
        Claim(
            claim_id="CLM-DEMO-DUPLICATE",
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
            claim_id="CLM-DEMO-DUPLICATE-MATCH",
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
            claim_id="CLM-DEMO-WEAK-EVIDENCE",
            member_id="MBR-1001",
            provider_id="PRV-2001",
            procedure_code="ZZZ01",
            diagnosis_code="Q99.9",
            billed_amount=Decimal("450.00"),
            date_of_service=today - timedelta(days=44),
            place_of_service="Mobile Diagnostic Unit",
            prior_auth_required=False,
            status=ClaimStatus.PENDING,
        ),
    ]

    expected_ids = [claim.claim_id for claim in claims]
    with SessionLocal() as session:
        existing_ids = {
            item[0]
            for item in session.query(Claim.claim_id)
            .filter(Claim.claim_id.in_(expected_ids))
            .all()
        }
        to_add = [claim for claim in claims if claim.claim_id not in existing_ids]
        if to_add:
            session.add_all(to_add)
            session.commit()


if __name__ == "__main__":
    main()
