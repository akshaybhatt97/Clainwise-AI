from __future__ import annotations

from typing import Any


HUMAN_REVIEW_RECOMMENDATIONS = {
    "DENY",
    "APPROVE_PARTIAL",
    "REQUEST_INFO",
    "MANUAL_REVIEW",
}


def validate_agent_output_policy(
    adjudication_decision: dict,
    readiness_score: dict,
    judge_evaluation: dict,
    rule_results: dict,
    evidence_scoring_result: dict | None,
) -> dict:
    violations: list[dict[str, str]] = []
    forced_human_review = False

    recommendation = str(adjudication_decision.get("recommendation") or "").upper()
    approved_amount = _to_float(adjudication_decision.get("approved_amount"))
    allowed_amount = _to_float((rule_results.get("fee_schedule") or {}).get("allowed_amount"))
    readiness_total = float(readiness_score.get("total_score") or 0)

    selected_evidence = list((evidence_scoring_result or {}).get("selected_evidence", []))
    all_candidates = list((evidence_scoring_result or {}).get("all_candidates", []))
    evidence_used = list(adjudication_decision.get("evidence_used") or [])

    if recommendation in HUMAN_REVIEW_RECOMMENDATIONS:
        forced_human_review = True
        violations.append(
            _violation(
                code=f"RECOMMENDATION_{recommendation}_REQUIRES_HUMAN_REVIEW",
                message=f"{recommendation} recommendations must remain subject to human review.",
                severity="HIGH",
            )
        )

    if readiness_total < 85:
        forced_human_review = True
        violations.append(
            _violation(
                code="READINESS_SCORE_BELOW_THRESHOLD",
                message="Readiness score is below the minimum threshold for unsupported auto progression.",
                severity="HIGH",
            )
        )

    if _has_weak_or_no_evidence(selected_evidence, all_candidates):
        forced_human_review = True
        violations.append(
            _violation(
                code="INSUFFICIENT_POLICY_EVIDENCE",
                message="Selected policy evidence is missing or too weak to support reviewer assistance without manual scrutiny.",
                severity="HIGH",
            )
        )

    duplicate_check = rule_results.get("duplicate_check") or {}
    if bool(duplicate_check.get("is_duplicate", False)):
        forced_human_review = True
        violations.append(
            _violation(
                code="DUPLICATE_RISK_REQUIRES_REVIEW",
                message="Potential duplicate claim activity must be escalated for human review.",
                severity="HIGH",
            )
        )

    prior_auth = rule_results.get("prior_authorization") or {}
    if not bool(prior_auth.get("passed", True)):
        forced_human_review = True
        violations.append(
            _violation(
                code="PRIOR_AUTH_REQUIRES_REVIEW",
                message="Missing or unresolved prior authorization requires human review.",
                severity="HIGH",
            )
        )

    if approved_amount is not None and allowed_amount is not None and approved_amount > allowed_amount:
        violations.append(
            _violation(
                code="APPROVED_AMOUNT_EXCEEDS_ALLOWED_AMOUNT",
                message="Approved amount cannot exceed the allowed amount from the fee schedule.",
                severity="HIGH",
            )
        )

    unsupported_evidence = _find_unsupported_evidence_references(
        adjudication_decision=adjudication_decision,
        selected_evidence=selected_evidence,
        all_candidates=all_candidates,
    )
    if unsupported_evidence:
        violations.append(
            _violation(
                code="UNSUPPORTED_EVIDENCE_REFERENCE",
                message=(
                    "Adjudication explanation or evidence payload references policy support that was not selected for decision use: "
                    + ", ".join(unsupported_evidence)
                ),
                severity="HIGH",
            )
        )

    if judge_evaluation.get("requires_human_review", False):
        forced_human_review = True

    unique_violations = _dedupe_violations(violations)
    return {
        "policy_passed": len(unique_violations) == 0,
        "violations": unique_violations,
        "forced_human_review": forced_human_review or bool(unique_violations),
    }


def _has_weak_or_no_evidence(selected_evidence: list[dict], all_candidates: list[dict]) -> bool:
    if not selected_evidence:
        return True

    strengths = {
        str(item.get("evidence_strength") or "").upper()
        for item in selected_evidence
        if item.get("selected_for_decision", True)
    }
    if not strengths:
        return True
    return strengths.issubset({"WEAK", "REJECTED", ""})


def _find_unsupported_evidence_references(
    *,
    adjudication_decision: dict,
    selected_evidence: list[dict],
    all_candidates: list[dict],
) -> list[str]:
    selected_titles = {
        str(item.get("source_title") or "").strip()
        for item in selected_evidence
        if item.get("source_title")
    }
    selected_ids = {
        str(item.get("candidate_id") or item.get("id") or "").strip()
        for item in selected_evidence
        if item.get("candidate_id") or item.get("id")
    }
    candidate_titles = {
        str(item.get("source_title") or "").strip()
        for item in all_candidates
        if item.get("source_title")
    }
    evidence_used = list(adjudication_decision.get("evidence_used") or [])
    explanation = str(adjudication_decision.get("explanation") or "")
    unsupported: list[str] = []

    for item in evidence_used:
        title = str(item.get("source_title") or "").strip()
        candidate_id = str(item.get("candidate_id") or item.get("id") or "").strip()
        if title and title not in selected_titles:
            unsupported.append(title)
        elif candidate_id and candidate_id not in selected_ids:
            unsupported.append(candidate_id)

    non_selected_titles = sorted(title for title in candidate_titles if title and title not in selected_titles)
    explanation_lower = explanation.lower()
    for title in non_selected_titles:
        if title.lower() in explanation_lower:
            unsupported.append(title)

    return list(dict.fromkeys(unsupported))


def _dedupe_violations(violations: list[dict[str, str]]) -> list[dict[str, str]]:
    unique: dict[str, dict[str, str]] = {}
    for violation in violations:
        unique[violation["code"]] = violation
    return list(unique.values())


def _violation(code: str, message: str, severity: str) -> dict[str, str]:
    return {
        "code": code,
        "message": message,
        "severity": severity,
    }


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
