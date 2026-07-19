from __future__ import annotations

from decimal import Decimal

from app.agents.state import ClaimAdjudicationState
from app.models.enums import RecommendationType
from app.schemas.workflow import AdjudicationDecisionPayload, WorkflowNodeResult
from app.services.llm_service import LLMAdjudicationOutput, LLMService


def _decision_details(decision: AdjudicationDecisionPayload) -> dict[str, str | float]:
    return {
        "recommendation": decision.recommendation.value,
        "approved_amount": str(decision.approved_amount),
        "denied_amount": str(decision.denied_amount),
        "confidence": decision.confidence,
        "reason_code": decision.reason_code,
    }


class AdjudicationAgent:
    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.llm_service = llm_service or LLMService()

    def run(self, state: ClaimAdjudicationState) -> WorkflowNodeResult:
        deterministic_decision = self._build_decision(state)
        decision = self._maybe_enhance_with_llm(state, deterministic_decision)
        state.adjudication_decision = decision
        return WorkflowNodeResult(
            name="Adjudication Agent",
            status="completed",
            summary=f"Generated a {decision.recommendation.value} recommendation with structured validation.",
            details=_decision_details(decision)
            | {
                "llm_enabled": self.llm_service.enabled,
                "llm_enhanced": decision.explanation != deterministic_decision.explanation,
            },
        )

    def _build_decision(self, state: ClaimAdjudicationState) -> AdjudicationDecisionPayload:
        rule_map = {result.rule_name: result for result in state.rule_results}
        evidence = [snippet.model_dump() for snippet in state.retrieved_policy_evidence]
        billed_amount = state.claim.billed_amount

        if not rule_map.get("required_fields", None) or not rule_map["required_fields"].passed:
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.REQUEST_INFO,
                approved_amount=Decimal("0.00"),
                denied_amount=Decimal("0.00"),
                confidence=0.98,
                reason_code="MISSING_REQUIRED_FIELDS",
                explanation="The required_fields intake rule failed, so the claim needs more information before adjudication can continue.",
                evidence=evidence,
            )

        if any(
            not rule_map[rule_name].passed
            for rule_name in ("member_active", "date_of_service_covered")
            if rule_name in rule_map
        ):
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.DENY,
                approved_amount=Decimal("0.00"),
                denied_amount=billed_amount,
                confidence=0.96,
                reason_code="ELIGIBILITY_FAILURE",
                explanation="The member_active and date_of_service_covered eligibility rules indicate the claim is not covered for the submitted service date.",
                evidence=evidence,
            )

        duplicate_result = rule_map.get("duplicate_claim_check")
        if duplicate_result and not duplicate_result.passed:
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.MANUAL_REVIEW,
                approved_amount=Decimal("0.00"),
                denied_amount=Decimal("0.00"),
                confidence=0.86,
                reason_code="POTENTIAL_DUPLICATE",
                explanation="The duplicate_claim_check rule found a matching service pattern, so the claim should be reviewed by a human adjudicator.",
                evidence=evidence,
            )

        prior_auth_result = rule_map.get("prior_authorization")
        if prior_auth_result and not prior_auth_result.passed:
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.MANUAL_REVIEW,
                approved_amount=Decimal("0.00"),
                denied_amount=Decimal("0.00"),
                confidence=0.88,
                reason_code="PRIOR_AUTH_REVIEW",
                explanation="The prior_authorization rule flagged the claim, so a human reviewer should confirm whether authorization evidence exists.",
                evidence=evidence,
            )

        if state.claim.procedure_code == "J3490":
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.MANUAL_REVIEW,
                approved_amount=Decimal("0.00"),
                denied_amount=Decimal("0.00"),
                confidence=0.79,
                reason_code="UNLISTED_SERVICE",
                explanation="The claim uses an unlisted service code and needs a human reviewer to interpret medical necessity and pricing.",
                evidence=evidence,
            )

        fee_result = rule_map.get("fee_schedule_check")
        if fee_result and not fee_result.passed and fee_result.details.get("allowed_amount"):
            allowed_amount = Decimal(str(fee_result.details["allowed_amount"]))
            denied_amount = billed_amount - allowed_amount
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.APPROVE_PARTIAL,
                approved_amount=allowed_amount,
                denied_amount=denied_amount,
                confidence=0.91,
                reason_code="ABOVE_ALLOWABLE",
                explanation="The fee_schedule_check rule found billed charges above the mock allowable amount, so only the allowable portion is recommended.",
                evidence=evidence,
            )

        network_result = rule_map.get("provider_network_status")
        if network_result and not network_result.passed:
            return AdjudicationDecisionPayload(
                claim_id=state.claim.claim_id,
                recommendation=RecommendationType.MANUAL_REVIEW,
                approved_amount=Decimal("0.00"),
                denied_amount=Decimal("0.00"),
                confidence=0.84,
                reason_code="OUT_OF_NETWORK",
                explanation="The provider_network_status rule flagged an out-of-network claim and the reimbursement outcome should be reviewed by a human adjudicator.",
                evidence=evidence,
            )

        return AdjudicationDecisionPayload(
            claim_id=state.claim.claim_id,
            recommendation=RecommendationType.APPROVE,
            approved_amount=billed_amount,
            denied_amount=Decimal("0.00"),
            confidence=0.94,
            reason_code="CLEAN_CLAIM",
            explanation="The required_fields, member_active, date_of_service_covered, provider_network_status, and fee_schedule_check rules support a clean approval recommendation.",
            evidence=evidence,
        )

    def _maybe_enhance_with_llm(
        self,
        state: ClaimAdjudicationState,
        deterministic_decision: AdjudicationDecisionPayload,
    ) -> AdjudicationDecisionPayload:
        llm_result = self.llm_service.generate_adjudication_reasoning(
            claim=state.claim.model_dump(mode="json"),
            member_eligibility_result=[
                result.model_dump(mode="json")
                for result in state.rule_results
                if result.rule_name in {"member_active", "date_of_service_covered"}
            ],
            provider_result=[
                result.model_dump(mode="json")
                for result in state.rule_results
                if result.rule_name == "provider_network_status"
            ],
            policy_evidence=state.retrieved_policy_evidence,
            rule_results=state.rule_results,
            deterministic_decision=deterministic_decision,
        )

        if not llm_result.enabled or llm_result.content is None:
            return deterministic_decision

        if llm_result.invalid_output:
            return deterministic_decision.model_copy(
                update={
                    "confidence": min(deterministic_decision.confidence, 0.84),
                    "explanation": (
                        f"{deterministic_decision.explanation} "
                        f"LLM fallback triggered because structured output was invalid: {llm_result.error}"
                    ),
                }
            )

        llm_output = llm_result.content
        if not isinstance(llm_output, LLMAdjudicationOutput):
            return deterministic_decision

        if llm_output.recommendation != deterministic_decision.recommendation:
            return deterministic_decision.model_copy(
                update={
                    "confidence": min(deterministic_decision.confidence, 0.84),
                    "explanation": (
                        f"{deterministic_decision.explanation} "
                        "The optional LLM proposal disagreed with the deterministic recommendation, "
                        "so the system kept the validated deterministic outcome and routed conservatively."
                    ),
                }
            )

        confidence = min(deterministic_decision.confidence, llm_output.confidence)
        if llm_output.human_review_required:
            confidence = min(confidence, 0.84)

        evidence_lookup = {snippet.document_title: snippet for snippet in state.retrieved_policy_evidence}
        evidence = [
            evidence_lookup[title].model_dump(mode="json")
            for title in llm_output.evidence_used
            if title in evidence_lookup
        ] or deterministic_decision.evidence

        return deterministic_decision.model_copy(
            update={
                "confidence": confidence,
                "reason_code": llm_output.reason_code or deterministic_decision.reason_code,
                "explanation": llm_output.explanation.strip() or deterministic_decision.explanation,
                "evidence": evidence,
            }
        )
