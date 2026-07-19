from __future__ import annotations

from pydantic import BaseModel, Field


class RecommendationCount(BaseModel):
    recommendation: str
    count: int


class FinalDecisionCount(BaseModel):
    final_decision: str
    count: int


class ReasonCodeCount(BaseModel):
    reason_code: str
    count: int


class FeedbackAnalyticsResponse(BaseModel):
    total_claims: int
    total_claims_reviewed: int
    total_ai_recommendations: int
    total_human_overrides: int
    human_review_required: int
    override_rate: float
    average_judge_score: float
    count_by_recommendation_type: list[RecommendationCount] = Field(default_factory=list)
    count_by_final_decision_type: list[FinalDecisionCount] = Field(default_factory=list)
    common_reason_codes: list[ReasonCodeCount] = Field(default_factory=list)
