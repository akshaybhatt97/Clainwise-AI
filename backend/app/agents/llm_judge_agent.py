from __future__ import annotations

from app.agents.state import ClaimAdjudicationState
from app.models.enums import JudgeVerdict, RecommendationType
from app.schemas.workflow import JudgeEvaluationPayload, WorkflowNodeResult
from app.services.llm_service import LLMJudgeOutput, LLMService


class LLMJudgeAgent:
    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.llm_service = llm_service or LLMService()

    def run(self, state: ClaimAdjudicationState) -> WorkflowNodeResult:
        deterministic_evaluation = self._build_deterministic_evaluation(state)
        judge_evaluation = self._maybe_enhance_with_llm(state, deterministic_evaluation)
        state.judge_evaluation = judge_evaluation
        return WorkflowNodeResult(
            name="LLM Judge Agent",
            status="completed",
            summary=f"Judge verdict: {judge_evaluation.verdict.value}.",
            details={
                "verdict": judge_evaluation.verdict.value,
                "score": judge_evaluation.score,
                "issues": judge_evaluation.issues,
                "requires_human_review": judge_evaluation.requires_human_review,
                "llm_enabled": self.llm_service.enabled,
                "llm_enhanced": judge_evaluation != deterministic_evaluation,
            },
        )

    def _build_deterministic_evaluation(
        self,
        state: ClaimAdjudicationState,
    ) -> JudgeEvaluationPayload:
        decision = state.adjudication_decision
        issues: list[str] = []
        score = 1.0

        if decision is None:
            raise ValueError("Adjudication decision must exist before judge evaluation.")

        if not decision.evidence:
            issues.append("No policy evidence was attached to the recommendation.")
            score -= 0.25

        rule_names = [result.rule_name for result in state.rule_results]
        explanation_text = decision.explanation.lower()
        if not any(rule_name.lower() in explanation_text for rule_name in rule_names):
            issues.append("Explanation does not clearly reference the evaluated rule results.")
            score -= 0.2

        if decision.confidence > 0.92 and len(decision.evidence) < 2:
            issues.append("Confidence is high relative to the amount of supporting evidence.")
            score -= 0.15

        risky_case = decision.recommendation in {
            RecommendationType.DENY,
            RecommendationType.APPROVE_PARTIAL,
            RecommendationType.MANUAL_REVIEW,
        } or any(
            result.rule_name in {"prior_authorization", "provider_network_status", "duplicate_claim_check"}
            and not result.passed
            for result in state.rule_results
        )
        if risky_case:
            issues.append("Risky claim pattern detected, so a human reviewer should confirm the AI recommendation.")
            score -= 0.1

        score = max(0.0, round(score, 2))
        if score >= 0.9 and not risky_case and not issues:
            verdict = JudgeVerdict.PASS
        elif score >= 0.8 and not risky_case:
            verdict = JudgeVerdict.PASS_WITH_WARNING
        elif risky_case:
            verdict = JudgeVerdict.NEEDS_HUMAN_REVIEW
        else:
            verdict = JudgeVerdict.FAIL

        return JudgeEvaluationPayload(
            claim_id=state.claim.claim_id,
            verdict=verdict,
            score=score,
            hallucination_detected=False,
            policy_evidence_used_correctly=bool(decision.evidence),
            issues=issues,
            requires_human_review=risky_case or score < 0.85,
        )

    def _maybe_enhance_with_llm(
        self,
        state: ClaimAdjudicationState,
        deterministic_evaluation: JudgeEvaluationPayload,
    ) -> JudgeEvaluationPayload:
        decision = state.adjudication_decision
        if decision is None:
            return deterministic_evaluation

        llm_result = self.llm_service.generate_judge_reasoning(
            adjudication_decision=decision,
            policy_evidence=state.retrieved_policy_evidence,
            rule_results=state.rule_results,
            deterministic_judge=deterministic_evaluation,
        )

        if not llm_result.enabled or llm_result.content is None:
            return deterministic_evaluation

        if llm_result.invalid_output:
            return deterministic_evaluation.model_copy(
                update={
                    "score": min(deterministic_evaluation.score, 0.84),
                    "issues": deterministic_evaluation.issues
                    + [f"LLM fallback triggered because structured output was invalid: {llm_result.error}"],
                    "requires_human_review": True,
                    "verdict": JudgeVerdict.NEEDS_HUMAN_REVIEW,
                }
            )

        llm_output = llm_result.content
        if not isinstance(llm_output, LLMJudgeOutput):
            return deterministic_evaluation

        merged_issues = list(dict.fromkeys(deterministic_evaluation.issues + llm_output.issues))
        score = min(deterministic_evaluation.score, llm_output.score)
        requires_human_review = (
            deterministic_evaluation.requires_human_review
            or llm_output.requires_human_review
            or llm_output.hallucination_detected
        )
        verdict = deterministic_evaluation.verdict
        if requires_human_review and verdict == JudgeVerdict.PASS:
            verdict = JudgeVerdict.NEEDS_HUMAN_REVIEW

        return deterministic_evaluation.model_copy(
            update={
                "score": score,
                "hallucination_detected": llm_output.hallucination_detected,
                "policy_evidence_used_correctly": (
                    deterministic_evaluation.policy_evidence_used_correctly
                    and llm_output.policy_evidence_used_correctly
                ),
                "issues": merged_issues,
                "requires_human_review": requires_human_review,
                "verdict": verdict,
            }
        )
