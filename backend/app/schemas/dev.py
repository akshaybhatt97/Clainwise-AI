from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class AWSStatusResponse(BaseModel):
    app_env: str
    region: Optional[str] = None
    bedrock_retrieval_enabled: bool
    bedrock_explanations_enabled: bool
    knowledge_base_configured: bool
    generation_model_configured: bool
    guardrail_configured: bool
    aws_profile_configured: bool


class BedrockRetrievalTestRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)


class BedrockRetrievalCandidatePreview(BaseModel):
    source_title: str
    excerpt_preview: str
    bedrock_score: Optional[float] = None


class BedrockRetrievalTestResponse(BaseModel):
    success: bool
    retrieved_count: int
    candidates: list[BedrockRetrievalCandidatePreview]
    error: Optional[str] = None


class ClaimLookupRequest(BaseModel):
    claim_id: str


class EvidenceScoringTestResponse(BaseModel):
    success: bool
    claim_id: str
    retrieval_method: str
    retrieved_count: int
    selected_count: int
    error: Optional[str] = None
    scoring_result: dict[str, Any]


class BedrockExplanationTestResponse(BaseModel):
    success: bool
    explanation: str
    fallback_used: bool
    model_id: Optional[str] = None
    limitations: list[str] = Field(default_factory=list)
    used_evidence_ids: list[str] = Field(default_factory=list)
    llm_used: bool = False
