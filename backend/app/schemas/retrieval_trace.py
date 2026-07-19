from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import Field

from app.schemas.common import ORMBaseModel


class EvidenceCandidateResponse(ORMBaseModel):
    id: int
    source_type: str
    source_title: str
    source_section: str
    excerpt: str
    bedrock_score: Optional[float] = None
    bedrock_vector_score: int
    code_match_score: int
    metadata_match_score: int
    policy_version_score: int
    source_authority_score: int
    final_relevance_score: int
    evidence_strength: str
    selected_for_decision: bool
    rejection_reason: Optional[str] = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    location_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class EvidenceRetrievalTraceResponse(ORMBaseModel):
    claim_id: str
    run_id: str
    query_text: str
    structured_query_json: dict[str, Any] = Field(default_factory=dict)
    retrieval_method: str
    knowledge_base_id: Optional[str] = None
    embedding_model: Optional[str] = None
    top_k: int
    retrieved_count: int
    selected_count: int
    strong_count: int
    moderate_count: int
    weak_count: int
    rejected_count: int
    fallback_used: bool
    error_message: Optional[str] = None
    created_at: datetime
    candidates: list[EvidenceCandidateResponse] = Field(default_factory=list)
