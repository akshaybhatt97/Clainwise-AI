from app.agents.state import ClaimAdjudicationState
from app.models.enums import ClaimStatus, RecommendationType
from app.schemas.workflow import WorkflowNodeResult


class HumanReviewRouter:
    def run(self, state: ClaimAdjudicationState) -> WorkflowNodeResult:
        if state.adjudication_decision is None or state.judge_evaluation is None:
            raise ValueError("Decision and judge evaluation are required before routing.")

        recommendation = state.adjudication_decision.recommendation
        requires_human_review = (
            state.judge_evaluation.requires_human_review
            or state.adjudication_decision.confidence < 0.85
            or recommendation
            in {
                RecommendationType.DENY,
                RecommendationType.APPROVE_PARTIAL,
                RecommendationType.MANUAL_REVIEW,
            }
        )

        if requires_human_review:
            state.claim.status = ClaimStatus.HUMAN_REVIEW_REQUIRED
            state.next_action = "HUMAN_REVIEW_REQUIRED"
            return WorkflowNodeResult(
                name="Human Review Router",
                status="completed",
                summary="Claim was routed to human review.",
                details={
                    "route": "HUMAN_REVIEW_REQUIRED",
                    "claim_status": state.claim.status.value,
                    "confidence": state.adjudication_decision.confidence,
                },
            )

        state.claim.status = ClaimStatus.AI_REVIEWED
        state.next_action = "AUTO_READY"
        return WorkflowNodeResult(
            name="Human Review Router",
            status="completed",
            summary="Claim is auto-ready for downstream processing after AI review.",
            details={
                "route": "AUTO_READY",
                "claim_status": state.claim.status.value,
                "confidence": state.adjudication_decision.confidence,
            },
        )
