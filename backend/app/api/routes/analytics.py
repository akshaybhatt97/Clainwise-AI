from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.agent_decision import AgentDecision
from app.models.claim import Claim
from app.models.human_review import HumanReview
from app.models.judge_evaluation import JudgeEvaluation
from app.schemas.analytics import (
    FeedbackAnalyticsResponse,
    FinalDecisionCount,
    ReasonCodeCount,
    RecommendationCount,
)

router = APIRouter()


@router.get("/feedback", response_model=FeedbackAnalyticsResponse)
def get_feedback_analytics(db: Session = Depends(get_db)) -> FeedbackAnalyticsResponse:
    total_claims = db.query(func.count(Claim.id)).scalar() or 0
    total_claims_reviewed = db.query(func.count(HumanReview.id)).scalar() or 0
    total_ai_recommendations = db.query(func.count(AgentDecision.id)).scalar() or 0
    total_human_overrides = (
        db.query(func.count(HumanReview.id))
        .filter(HumanReview.human_overrode_ai.is_(True))
        .scalar()
        or 0
    )
    human_review_required = (
        db.query(func.count(Claim.id))
        .filter(Claim.status == "HUMAN_REVIEW_REQUIRED")
        .scalar()
        or 0
    )
    average_judge_score = db.query(func.avg(JudgeEvaluation.score)).scalar() or 0.0

    recommendation_counts = (
        db.query(AgentDecision.recommendation, func.count(AgentDecision.id))
        .group_by(AgentDecision.recommendation)
        .order_by(func.count(AgentDecision.id).desc())
        .all()
    )
    final_decision_counts = (
        db.query(HumanReview.final_decision, func.count(HumanReview.id))
        .group_by(HumanReview.final_decision)
        .order_by(func.count(HumanReview.id).desc())
        .all()
    )
    reason_code_counts = (
        db.query(AgentDecision.reason_code, func.count(AgentDecision.id))
        .group_by(AgentDecision.reason_code)
        .order_by(func.count(AgentDecision.id).desc())
        .limit(10)
        .all()
    )

    override_rate = (
        round(total_human_overrides / total_claims_reviewed, 4)
        if total_claims_reviewed
        else 0.0
    )

    return FeedbackAnalyticsResponse(
        total_claims=total_claims,
        total_claims_reviewed=total_claims_reviewed,
        total_ai_recommendations=total_ai_recommendations,
        total_human_overrides=total_human_overrides,
        human_review_required=human_review_required,
        override_rate=override_rate,
        average_judge_score=round(float(average_judge_score), 4),
        count_by_recommendation_type=[
            RecommendationCount(
                recommendation=recommendation.value if recommendation is not None else "UNKNOWN",
                count=count,
            )
            for recommendation, count in recommendation_counts
        ],
        count_by_final_decision_type=[
            FinalDecisionCount(final_decision=final_decision, count=count)
            for final_decision, count in final_decision_counts
        ],
        common_reason_codes=[
            ReasonCodeCount(reason_code=reason_code, count=count)
            for reason_code, count in reason_code_counts
        ],
    )
