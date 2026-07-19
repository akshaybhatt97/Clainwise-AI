from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.evidence_candidate import EvidenceCandidate
from app.models.evidence_retrieval_trace import EvidenceRetrievalTrace


def save_retrieval_trace(
    db: Session,
    claim_id: str,
    run_id: str,
    retrieval_result: dict[str, Any],
    scoring_result: dict[str, Any] | None,
) -> int:
    trace = EvidenceRetrievalTrace(
        claim_id=claim_id,
        run_id=run_id,
        query_text=str(retrieval_result.get("query_text") or ""),
        structured_query_json=_safe_dict(retrieval_result.get("structured_query_json")),
        retrieval_method=str(retrieval_result.get("retrieval_method") or "FALLBACK_LOCAL"),
        knowledge_base_id=str(retrieval_result.get("knowledge_base_id") or "") or None,
        embedding_model=str(retrieval_result.get("embedding_model") or "") or None,
        top_k=int(retrieval_result.get("top_k") or 0),
        retrieved_count=int(retrieval_result.get("retrieved_count") or 0),
        selected_count=int((scoring_result or {}).get("selected_count", 0)),
        strong_count=int((scoring_result or {}).get("strong_count", 0)),
        moderate_count=int((scoring_result or {}).get("moderate_count", 0)),
        weak_count=int((scoring_result or {}).get("weak_count", 0)),
        rejected_count=int((scoring_result or {}).get("rejected_count", 0)),
        fallback_used=bool(retrieval_result.get("fallback_used", False)),
        error_message=str(retrieval_result.get("error_message") or "") or None,
    )
    db.add(trace)
    db.flush()
    return trace.id


def save_evidence_candidates(
    db: Session,
    claim_id: str,
    run_id: str,
    trace_id: int,
    candidates: list[dict[str, Any]],
) -> list[str]:
    candidate_ids: list[str] = []
    for candidate in candidates:
        record = EvidenceCandidate(
            claim_id=claim_id,
            run_id=run_id,
            retrieval_trace_id=trace_id,
            source_type=str(candidate.get("source_type") or "POLICY_DOCUMENT"),
            source_title=str(candidate.get("source_title") or ""),
            source_section=str(candidate.get("source_section") or "General"),
            excerpt=str(candidate.get("excerpt") or ""),
            bedrock_score=_float_or_none(candidate.get("bedrock_score")),
            bedrock_vector_score=int(candidate.get("bedrock_vector_score") or 0),
            code_match_score=int(candidate.get("code_match_score") or 0),
            metadata_match_score=int(candidate.get("metadata_match_score") or 0),
            policy_version_score=int(candidate.get("policy_version_score") or 0),
            source_authority_score=int(candidate.get("source_authority_score") or 0),
            final_relevance_score=int(candidate.get("final_relevance_score") or 0),
            evidence_strength=str(candidate.get("evidence_strength") or "REJECTED"),
            selected_for_decision=bool(candidate.get("selected_for_decision", False)),
            rejection_reason=str(candidate.get("rejection_reason") or "") or None,
            metadata_json=_safe_dict(candidate.get("metadata")),
            location_json=_safe_dict(candidate.get("location")),
        )
        db.add(record)
        db.flush()
        candidate_ids.append(f"EVC-{record.id}")
    return candidate_ids


def _safe_dict(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key): item
        for key, item in value.items()
        if key not in {"aws_access_key_id", "aws_secret_access_key", "aws_session_token"}
    }


def _float_or_none(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None
