from __future__ import annotations

from typing import Any


class JudgeScoringService:
    """Deterministic adjudication validation scoring."""

    def score(
        self,
        *,
        adjudication_decision: dict[str, Any],
        policy_evidence: list[dict[str, Any]],
        rule_results: dict[str, Any],
        readiness_score: dict[str, Any] | None,
        next_action: str | None,
    ) -> dict[str, Any]:
        issues: list[str] = []
        breakdown: list[dict[str, Any]] = []
        judge_score = 100

        evidence_titles = {
            str(item.get("source_title", "")).strip().lower()
            for item in policy_evidence
            if item.get("source_title")
        }
        decision_evidence_titles = {
            str(item.get("source_title", "")).strip().lower()
            for item in adjudication_decision.get("evidence_used", [])
            if isinstance(item, dict) and item.get("source_title")
        }
        evidence_reference_ids = set(adjudication_decision.get("evidence_reference_ids", []))
        explanation_text = str(adjudication_decision.get("explanation", "")).lower()
        recommendation = adjudication_decision.get("recommendation")

        policy_evidence_used_correctly = True
        hallucination_detected = False

        if not policy_evidence:
            issues.append("No policy evidence was attached to the adjudication decision.")
            judge_score -= 20
            breakdown.append(
                {
                    "check": "policy_evidence_present",
                    "passed": False,
                    "impact": -20,
                    "reason": "No evidence snippets were available for validation.",
                }
            )
        else:
            breakdown.append(
                {
                    "check": "policy_evidence_present",
                    "passed": True,
                    "impact": 0,
                    "reason": "Evidence snippets were available for validation.",
                }
            )

        if evidence_titles and not (
            any(title in explanation_text for title in evidence_titles)
            or bool(evidence_titles.intersection(decision_evidence_titles))
        ):
            policy_evidence_used_correctly = False
            issues.append("Explanation does not clearly reference the retrieved policy evidence.")
            judge_score -= 12
            breakdown.append(
                {
                    "check": "evidence_reference_alignment",
                    "passed": False,
                    "impact": -12,
                    "reason": "Retrieved evidence titles were not reflected in the explanation text.",
                }
            )
        else:
            breakdown.append(
                {
                    "check": "evidence_reference_alignment",
                    "passed": True,
                    "impact": 0,
                    "reason": "Explanation aligns with retrieved evidence references.",
                }
            )

        if evidence_reference_ids and not adjudication_decision.get("evidence_used"):
            hallucination_detected = True
            issues.append("Decision cites evidence references but no evidence payloads were attached.")
            judge_score -= 25
            breakdown.append(
                {
                    "check": "evidence_payload_consistency",
                    "passed": False,
                    "impact": -25,
                    "reason": "Evidence references were listed without attached evidence payloads.",
                }
            )
        else:
            breakdown.append(
                {
                    "check": "evidence_payload_consistency",
                    "passed": True,
                    "impact": 0,
                    "reason": "Evidence references and evidence payloads are consistent.",
                }
            )

        risky_recommendation = recommendation in {
            "DENY",
            "APPROVE_PARTIAL",
            "REQUEST_INFO",
            "MANUAL_REVIEW",
        }
        should_route_to_human = risky_recommendation or (
            readiness_score is not None and readiness_score.get("requires_human_review", False)
        )
        routed_to_human = next_action == "HUMAN_REVIEW_REQUIRED"

        if should_route_to_human and not routed_to_human:
            issues.append("Risky recommendation was not routed to human review.")
            judge_score -= 25
            breakdown.append(
                {
                    "check": "routing_rule_alignment",
                    "passed": False,
                    "impact": -25,
                    "reason": "Recommendation required human routing but next_action did not reflect that.",
                }
            )
        else:
            breakdown.append(
                {
                    "check": "routing_rule_alignment",
                    "passed": True,
                    "impact": 0,
                    "reason": "Routing behavior is aligned with adjudication risk.",
                }
            )

        failed_rules = list(rule_results.get("failed_rules", []))
        if failed_rules and recommendation == "APPROVE":
            issues.append("Claim was approved even though deterministic rules were flagged.")
            judge_score -= 20
            breakdown.append(
                {
                    "check": "rule_to_recommendation_alignment",
                    "passed": False,
                    "impact": -20,
                    "reason": "Approval recommendation conflicts with failed deterministic checks.",
                }
            )
        else:
            breakdown.append(
                {
                    "check": "rule_to_recommendation_alignment",
                    "passed": True,
                    "impact": 0,
                    "reason": "Recommendation is aligned with deterministic rule outcomes.",
                }
            )

        judge_score = max(0, judge_score)
        requires_human_review = (
            judge_score < 75
            or hallucination_detected
            or not policy_evidence_used_correctly
            or (should_route_to_human and not routed_to_human)
        )

        if hallucination_detected or judge_score < 60:
            verdict = "FAIL"
        elif requires_human_review:
            verdict = "NEEDS_HUMAN_REVIEW"
        elif judge_score < 90:
            verdict = "PASS_WITH_WARNING"
        else:
            verdict = "PASS"

        if verdict in {"NEEDS_HUMAN_REVIEW", "FAIL"}:
            requires_human_review = True

        return {
            "judge_score": judge_score,
            "verdict": verdict,
            "requires_human_review": requires_human_review,
            "hallucination_detected": hallucination_detected,
            "policy_evidence_used_correctly": policy_evidence_used_correctly,
            "issues": issues,
            "breakdown": breakdown,
        }
