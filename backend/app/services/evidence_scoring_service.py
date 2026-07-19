from __future__ import annotations

from typing import Any, Optional

from app.services.policy_rag_service import infer_claim_type

STRONG_THRESHOLD = 80
MODERATE_THRESHOLD = 65
WEAK_THRESHOLD = 50
SCORING_METHOD = "DETERMINISTIC_HYBRID_EVIDENCE_SCORE"


def score_evidence_candidates(
    candidates: list[dict],
    claim: dict,
    member: dict | None = None,
    provider: dict | None = None,
) -> dict[str, Any]:
    scored_candidates = [
        _score_single_candidate(
            candidate=candidate,
            claim=claim,
            member=member,
            provider=provider,
        )
        for candidate in candidates
    ]

    selected_evidence = [
        candidate for candidate in scored_candidates if candidate["selected_for_decision"]
    ]

    strong_count = sum(1 for candidate in scored_candidates if candidate["evidence_strength"] == "STRONG")
    moderate_count = sum(1 for candidate in scored_candidates if candidate["evidence_strength"] == "MODERATE")
    weak_count = sum(1 for candidate in scored_candidates if candidate["evidence_strength"] == "WEAK")
    rejected_count = sum(1 for candidate in scored_candidates if candidate["evidence_strength"] == "REJECTED")

    return {
        "selected_evidence": selected_evidence,
        "all_candidates": scored_candidates,
        "strong_count": strong_count,
        "moderate_count": moderate_count,
        "weak_count": weak_count,
        "rejected_count": rejected_count,
        "selected_count": len(selected_evidence),
        "retrieved_count": len(scored_candidates),
        "scoring_method": SCORING_METHOD,
    }


def score_bedrock_evidence_candidates(
    *,
    claim: dict,
    member: dict | None,
    provider: dict | None,
    evidence_candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return score_evidence_candidates(
        candidates=evidence_candidates,
        claim=claim,
        member=member,
        provider=provider,
    )["all_candidates"]


def _score_single_candidate(
    *,
    candidate: dict[str, Any],
    claim: dict,
    member: dict | None,
    provider: dict | None,
) -> dict[str, Any]:
    procedure_code = str(claim.get("procedure_code") or "").strip()
    diagnosis_code = str(claim.get("diagnosis_code") or "").strip()
    place_of_service = str(claim.get("place_of_service") or "").strip()
    prior_auth_required = bool(claim.get("prior_auth_required", False))
    plan_id = str((member or {}).get("plan_id") or "").strip()
    network_status = str((provider or {}).get("network_status") or "").strip()
    claim_type = infer_claim_type(procedure_code, place_of_service)

    metadata = candidate.get("metadata") if isinstance(candidate.get("metadata"), dict) else {}
    excerpt = str(candidate.get("excerpt") or "")
    source_title = str(candidate.get("source_title") or "Unknown source")
    source_section = str(candidate.get("source_section") or "General")
    search_text = _build_search_text(
        excerpt=excerpt,
        metadata=metadata,
        source_title=source_title,
        source_section=source_section,
    )

    bedrock_vector_score = _score_bedrock_vector(candidate.get("bedrock_score"))
    code_match_score = _score_code_match(
        search_text=search_text,
        procedure_code=procedure_code,
        diagnosis_code=diagnosis_code,
        place_of_service=place_of_service,
        prior_auth_required=prior_auth_required,
    )
    metadata_match_score = _score_metadata_match(
        search_text=search_text,
        metadata=metadata,
        plan_id=plan_id,
        claim_type=claim_type,
        network_status=network_status,
    )
    policy_version_score = _score_policy_version(metadata)
    source_authority_score = _score_source_authority(source_title=source_title, metadata=metadata)

    final_relevance_score = min(
        100,
        bedrock_vector_score
        + code_match_score
        + metadata_match_score
        + policy_version_score
        + source_authority_score,
    )
    evidence_strength = _classify_strength(final_relevance_score)
    selected_for_decision = evidence_strength in {"STRONG", "MODERATE"}

    rejection_reason: Optional[str] = None
    if evidence_strength == "WEAK":
        rejection_reason = "Weak evidence score"
    elif evidence_strength == "REJECTED":
        rejection_reason = "Below evidence threshold"

    return {
        "source_type": str(candidate.get("source_type") or "POLICY_DOCUMENT"),
        "source_title": source_title,
        "source_section": source_section,
        "excerpt": excerpt,
        "bedrock_score": candidate.get("bedrock_score"),
        "bedrock_vector_score": bedrock_vector_score,
        "code_match_score": code_match_score,
        "metadata_match_score": metadata_match_score,
        "policy_version_score": policy_version_score,
        "source_authority_score": source_authority_score,
        "final_relevance_score": final_relevance_score,
        "evidence_strength": evidence_strength,
        "selected_for_decision": selected_for_decision,
        "rejection_reason": rejection_reason,
        "score_breakdown": {
            "bedrock_vector_score": bedrock_vector_score,
            "code_match_score": code_match_score,
            "metadata_match_score": metadata_match_score,
            "policy_version_score": policy_version_score,
            "source_authority_score": source_authority_score,
            "final_relevance_score": final_relevance_score,
        },
        "location": candidate.get("location") if isinstance(candidate.get("location"), dict) else {},
        "metadata": metadata,
        "retrieval_method": str(candidate.get("retrieval_method") or "BEDROCK_KB_VECTOR"),
    }


def _score_bedrock_vector(raw_score: Any) -> int:
    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        return 0

    normalized = score / 100 if score > 1 else score
    normalized = max(0.0, min(1.0, normalized))
    return int(round(normalized * 50))


def _score_code_match(
    *,
    search_text: str,
    procedure_code: str,
    diagnosis_code: str,
    place_of_service: str,
    prior_auth_required: bool,
) -> int:
    score = 0

    if procedure_code and procedure_code.lower() in search_text:
        score += 8
    if diagnosis_code and diagnosis_code.lower() in search_text:
        score += 4

    normalized_place = place_of_service.lower()
    if normalized_place and (
        normalized_place in search_text or _near_place_match(normalized_place, search_text)
    ):
        score += 4

    if prior_auth_required:
        if "prior authorization" in search_text or "prior auth" in search_text:
            score += 4

    return min(20, score)


def _score_metadata_match(
    *,
    search_text: str,
    metadata: dict[str, Any],
    plan_id: str,
    claim_type: str,
    network_status: str,
) -> int:
    score = 0
    document_type = str(metadata.get("document_type") or "").lower()
    metadata_claim_type = str(metadata.get("claim_type") or "").lower()

    if plan_id and plan_id.lower() in search_text:
        score += 3
    if document_type and _document_type_supports_claim_type(document_type, claim_type):
        score += 3
    if claim_type and claim_type.lower() == metadata_claim_type:
        score += 2
    elif claim_type and claim_type.lower() in search_text:
        score += 2
    if network_status and network_status.replace("_", " ").lower() in search_text:
        score += 2

    return min(10, score)


def _score_policy_version(metadata: dict[str, Any]) -> int:
    version = str(metadata.get("version") or metadata.get("effective_year") or "").strip()
    version_year = _extract_version_year(version)
    if version_year == 2026:
        return 10
    if version_year == 2025:
        return 7
    return 5


def _score_source_authority(*, source_title: str, metadata: dict[str, Any]) -> int:
    document_type = str(metadata.get("document_type") or "").lower()
    lowered_title = source_title.lower()

    if "fee_schedule" in document_type or "fee schedule" in lowered_title:
        return 10
    if (
        "policy" in document_type
        or "policy document" in lowered_title
        or "official policy" in lowered_title
    ):
        return 10
    if "prior_authorization_rule" in document_type or "prior auth" in lowered_title:
        return 9
    if "provider network" in lowered_title or "network" in document_type:
        return 8
    return 5


def _classify_strength(final_relevance_score: int) -> str:
    if final_relevance_score >= STRONG_THRESHOLD:
        return "STRONG"
    if final_relevance_score >= MODERATE_THRESHOLD:
        return "MODERATE"
    if final_relevance_score >= WEAK_THRESHOLD:
        return "WEAK"
    return "REJECTED"


def _extract_version_year(value: str) -> Optional[int]:
    digits = "".join(char if char.isdigit() else " " for char in value).split()
    for token in digits:
        if len(token) == 4:
            try:
                return int(token)
            except ValueError:
                continue
    return None


def _document_type_supports_claim_type(document_type: str, claim_type: str) -> bool:
    if not document_type or not claim_type:
        return False
    if claim_type == "vision" and "vision" in document_type:
        return True
    if claim_type == "dental" and "dental" in document_type:
        return True
    if claim_type == "medical" and ("policy" in document_type or "fee_schedule" in document_type):
        return True
    return False


def _near_place_match(place_of_service: str, search_text: str) -> bool:
    keywords = [token for token in place_of_service.split() if token]
    return any(token in search_text for token in keywords)


def _build_search_text(
    *,
    excerpt: str,
    metadata: dict[str, Any],
    source_title: str,
    source_section: str,
) -> str:
    parts = [
        excerpt,
        source_title,
        source_section,
        " ".join(
            f"{key} {value}"
            for key, value in metadata.items()
            if value is not None
        ),
    ]
    return " ".join(parts).lower()
