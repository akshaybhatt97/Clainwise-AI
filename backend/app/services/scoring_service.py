from __future__ import annotations

from typing import Any


class ReadinessScoringService:
    """Deterministic readiness scoring based on named checks and fixed weights."""

    def score(
        self,
        *,
        claim: dict[str, Any],
        member: dict[str, Any] | None,
        provider: dict[str, Any] | None,
        policy_evidence: list[dict[str, Any]],
        evidence_scoring_result: dict[str, Any] | None,
        rule_results: dict[str, Any],
        adjudication_decision: dict[str, Any] | None,
    ) -> dict[str, Any]:
        checks: list[dict[str, Any]] = []

        def add_check(name: str, weight: int, passed: bool, reason: str) -> None:
            checks.append(
                {
                    "name": name,
                    "weight": weight,
                    "passed": passed,
                    "awarded": weight if passed else 0,
                    "reason": reason,
                }
            )

        intake_result = rule_results.get("required_fields") or {}
        eligibility = rule_results.get("eligibility") or {}
        provider_result = rule_results.get("provider") or {}
        fee_schedule = rule_results.get("fee_schedule") or {}
        prior_auth = rule_results.get("prior_authorization") or {}
        duplicate = rule_results.get("duplicate_check") or {}

        add_check(
            "required_fields_present",
            20,
            bool(intake_result.get("passed", False)),
            "All required claim fields are present.",
        )
        add_check(
            "member_eligibility",
            20,
            bool(eligibility.get("passed", False)),
            "Member exists, is active, and coverage is valid on date of service.",
        )
        add_check(
            "provider_validation",
            10,
            bool(provider_result.get("passed", False)),
            "Provider exists and is in network.",
        )
        policy_evidence_breakdown = self._score_policy_evidence(
            claim=claim,
            policy_evidence=policy_evidence,
            evidence_scoring_result=evidence_scoring_result,
            fee_schedule=fee_schedule,
            prior_auth=prior_auth,
        )
        checks.append(policy_evidence_breakdown)
        add_check(
            "fee_schedule_alignment",
            10,
            bool(fee_schedule.get("within_allowed_amount", False)),
            "Billed amount is within the deterministic allowable amount.",
        )
        add_check(
            "prior_authorization_check",
            10,
            bool(prior_auth.get("passed", False)),
            "Prior authorization requirements are satisfied.",
        )
        add_check(
            "duplicate_claim_check",
            10,
            not bool(duplicate.get("is_duplicate", False)),
            "No duplicate-like claim pattern was detected.",
        )

        total_score = sum(
            int(item.get("awarded", item.get("earned", 0)))
            for item in checks
        )
        routing_reasons = [
            item["name"] for item in checks if item.get("passed") is False and item.get("name")
        ]
        routing_reasons.extend(policy_evidence_breakdown.get("routing_reasons", []))
        risk_flags = list(rule_results.get("risk_flags", []))
        if policy_evidence_breakdown.get("moderate_selected") and risk_flags:
            routing_reasons.append("Moderate evidence with risk flags requires human review")

        recommendation = None
        if adjudication_decision is not None:
            recommendation = adjudication_decision.get("recommendation")

        requires_human_review = total_score < 85 or bool(policy_evidence_breakdown.get("requires_human_review"))
        if policy_evidence_breakdown.get("moderate_selected") and risk_flags:
            requires_human_review = True
        if recommendation in {"DENY", "APPROVE_PARTIAL", "REQUEST_INFO", "MANUAL_REVIEW"}:
            requires_human_review = True
            routing_reasons.append(f"recommendation_requires_review:{recommendation}")

        risk_level = "LOW"
        if total_score < 70:
            risk_level = "HIGH"
        elif total_score < 85:
            risk_level = "MEDIUM"

        decision_confidence = round(total_score / 100, 2)

        return {
            "total_score": total_score,
            "decision_confidence": decision_confidence,
            "risk_level": risk_level,
            "requires_human_review": requires_human_review,
            "routing_reasons": list(dict.fromkeys(routing_reasons)),
            "breakdown": checks,
        }

    def _score_policy_evidence(
        self,
        *,
        claim: dict[str, Any],
        policy_evidence: list[dict[str, Any]],
        evidence_scoring_result: dict[str, Any] | None,
        fee_schedule: dict[str, Any],
        prior_auth: dict[str, Any],
    ) -> dict[str, Any]:
        selected_evidence = list((evidence_scoring_result or {}).get("selected_evidence", []))
        all_candidates = list((evidence_scoring_result or {}).get("all_candidates", []))

        if not all_candidates and policy_evidence:
            all_candidates = policy_evidence
        if not selected_evidence:
            selected_evidence = [
                item for item in policy_evidence if bool(item.get("selected_for_decision", False))
            ]

        strong_selected = any(
            item.get("evidence_strength") == "STRONG" and item.get("selected_for_decision", True)
            for item in selected_evidence
        )
        moderate_selected = any(
            item.get("evidence_strength") == "MODERATE" and item.get("selected_for_decision", True)
            for item in selected_evidence
        )
        weak_present = any(item.get("evidence_strength") == "WEAK" for item in all_candidates)

        supports_coverage = any(
            str(item.get("supports_field") or "").lower() in {
                "procedure_code_coverage",
                "place_of_service_coverage",
                "general_policy_support",
            }
            for item in selected_evidence
        )

        fee_or_prior_auth_relevant = (
            not bool(fee_schedule.get("within_allowed_amount", True))
            or not bool(prior_auth.get("passed", True))
            or bool(claim.get("prior_auth_required", False))
        )
        supports_fee_or_prior_auth = any(
            self._supports_fee_or_prior_auth(item)
            for item in selected_evidence
        )

        earned = 0
        evidence_checks: list[dict[str, Any]] = []

        def add_policy_check(name: str, points: int, passed: bool, reason: str) -> None:
            nonlocal earned
            awarded = points if passed else 0
            earned += awarded
            evidence_checks.append(
                {
                    "name": name,
                    "points": points,
                    "passed": passed,
                    "awarded": awarded,
                    "reason": reason,
                }
            )

        add_policy_check(
            "strong_selected_evidence",
            12,
            strong_selected,
            "At least one strong selected evidence item supports the claim decision.",
        )
        add_policy_check(
            "moderate_selected_evidence",
            8,
            (not strong_selected) and moderate_selected,
            "At least one moderate selected evidence item supports the claim decision.",
        )
        add_policy_check(
            "evidence_has_source_context",
            3,
            any(item.get("source_title") and item.get("source_section") for item in selected_evidence),
            "Selected evidence includes source title and section context.",
        )
        add_policy_check(
            "evidence_supports_coverage_decision",
            3,
            supports_coverage,
            "Selected evidence directly supports the coverage or procedure decision.",
        )
        add_policy_check(
            "evidence_supports_fee_or_prior_auth",
            2,
            fee_or_prior_auth_relevant and supports_fee_or_prior_auth,
            "Selected evidence directly supports fee schedule or prior authorization findings.",
        )

        earned = min(20, earned)
        routing_reasons: list[str] = []
        requires_human_review = False

        if not selected_evidence:
            requires_human_review = True
            if weak_present:
                routing_reasons.append("Only weak evidence found")
            else:
                routing_reasons.append("No strong or moderate policy evidence found")

        return {
            "category": "Policy Evidence Score",
            "weight": 20,
            "earned": earned,
            "checks": evidence_checks,
            "awarded": earned,
            "passed": bool(selected_evidence),
            "requires_human_review": requires_human_review,
            "routing_reasons": routing_reasons,
            "moderate_selected": moderate_selected,
            "name": "policy_evidence_score",
        }

    def _supports_fee_or_prior_auth(self, evidence: dict[str, Any]) -> bool:
        supports_field = str(evidence.get("supports_field") or "").lower()
        text = " ".join(
            [
                str(evidence.get("source_title") or ""),
                str(evidence.get("source_section") or ""),
                str(evidence.get("excerpt") or ""),
            ]
        ).lower()
        return supports_field == "prior_auth_requirement" or any(
            phrase in text
            for phrase in ["prior authorization", "prior auth", "fee schedule", "allowed amount"]
        )
