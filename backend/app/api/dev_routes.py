from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.bedrock_config import bedrock_settings
from app.core.config import settings
from app.db import get_db
from app.models.claim import Claim
from app.models.member import Member
from app.models.provider import Provider
from app.schemas.dev import (
    AWSStatusResponse,
    BedrockExplanationTestResponse,
    BedrockRetrievalCandidatePreview,
    BedrockRetrievalTestRequest,
    BedrockRetrievalTestResponse,
    ClaimLookupRequest,
    EvidenceScoringTestResponse,
)
from app.services.bedrock_client import BedrockClient
from app.services.bedrock_explanation_service import (
    generate_adjudication_explanation_with_bedrock,
)
from app.services.bedrock_retrieval_service import (
    retrieve_policy_evidence_from_bedrock,
)
from app.services.evidence_scoring_service import score_evidence_candidates

router = APIRouter()


def _assert_dev_endpoints_enabled() -> None:
    if not settings.dev_endpoints_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")


@router.get("/aws-status", response_model=AWSStatusResponse)
def get_aws_status(_: None = Depends(_assert_dev_endpoints_enabled)) -> AWSStatusResponse:
    return AWSStatusResponse(
        app_env=settings.app_env,
        region=bedrock_settings.aws_region,
        bedrock_retrieval_enabled=bedrock_settings.enable_bedrock_retrieval,
        bedrock_explanations_enabled=bedrock_settings.enable_bedrock_explanations,
        knowledge_base_configured=bool(bedrock_settings.bedrock_knowledge_base_id),
        generation_model_configured=bool(bedrock_settings.bedrock_generation_model_id),
        guardrail_configured=bool(bedrock_settings.guardrail_config),
        aws_profile_configured=bool(bedrock_settings.aws_profile),
    )


@router.post("/test-bedrock-retrieval", response_model=BedrockRetrievalTestResponse)
def test_bedrock_retrieval(
    payload: BedrockRetrievalTestRequest,
    _: None = Depends(_assert_dev_endpoints_enabled),
) -> BedrockRetrievalTestResponse:
    client = BedrockClient()
    result = client.retrieve_from_knowledge_base(
        query_text=payload.query,
        top_k=bedrock_settings.bedrock_retrieval_top_k,
    )
    if not result.success or not result.payload:
        return BedrockRetrievalTestResponse(
            success=False,
            retrieved_count=0,
            candidates=[],
            error=result.error,
        )

    retrieval_results = result.payload.get("retrievalResults", []) or []
    previews: list[BedrockRetrievalCandidatePreview] = []
    for item in retrieval_results[:10]:
        if not isinstance(item, dict):
            continue
        content = item.get("content") or {}
        metadata = item.get("metadata") or {}
        excerpt = str(content.get("text") or item.get("text") or "")[:280]
        source_title = str(
            metadata.get("title")
            or metadata.get("document_title")
            or metadata.get("source_title")
            or "Bedrock Knowledge Base Document"
        )
        score = item.get("score")
        previews.append(
            BedrockRetrievalCandidatePreview(
                source_title=source_title,
                excerpt_preview=excerpt,
                bedrock_score=round(float(score), 4) if score is not None else None,
            )
        )

    return BedrockRetrievalTestResponse(
        success=True,
        retrieved_count=len(previews),
        candidates=previews,
        error=None,
    )


@router.post("/test-evidence-scoring", response_model=EvidenceScoringTestResponse)
def test_evidence_scoring(
    payload: ClaimLookupRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_assert_dev_endpoints_enabled),
) -> EvidenceScoringTestResponse:
    claim, member, provider = _load_claim_context(db, payload.claim_id)

    retrieval_method = "DISABLED"
    retrieval_error: str | None = None
    candidates: list[dict[str, Any]] = []

    if bedrock_settings.retrieval_enabled:
        retrieval_result = retrieve_policy_evidence_from_bedrock(
            claim=claim,
            member=member,
            provider=provider,
            top_k=bedrock_settings.bedrock_retrieval_top_k,
        )
        retrieval_method = str(retrieval_result.get("retrieval_method") or "FALLBACK")
        retrieval_error = retrieval_result.get("error")
        candidates = list(retrieval_result.get("evidence_candidates") or [])
    else:
        retrieval_error = "Bedrock retrieval is disabled. No remote evidence candidates were requested."

    scoring_result = score_evidence_candidates(
        candidates=candidates,
        claim=claim,
        member=member,
        provider=provider,
    )
    return EvidenceScoringTestResponse(
        success=True,
        claim_id=payload.claim_id,
        retrieval_method=retrieval_method,
        retrieved_count=int(scoring_result.get("retrieved_count", 0)),
        selected_count=int(scoring_result.get("selected_count", 0)),
        error=retrieval_error,
        scoring_result=scoring_result,
    )


@router.post("/test-bedrock-explanation", response_model=BedrockExplanationTestResponse)
def test_bedrock_explanation(
    payload: ClaimLookupRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_assert_dev_endpoints_enabled),
) -> BedrockExplanationTestResponse:
    claim, member, provider = _load_claim_context(db, payload.claim_id)
    evidence_used = _collect_selected_evidence(claim=claim, member=member, provider=provider)

    rule_results = {
        "required_fields": {"passed": True},
        "eligibility": {
            "passed": True,
            "member_exists": True,
            "member_active": True,
            "coverage_valid_on_service_date": True,
        },
        "provider": {
            "passed": True,
            "provider_exists": True,
            "is_in_network": str(provider.get("network_status") or "").upper() == "IN_NETWORK",
        },
        "fee_schedule": {
            "allowed_amount": float(claim.get("billed_amount") or 0),
            "billed_amount": float(claim.get("billed_amount") or 0),
            "within_allowed_amount": True,
            "excess_amount": 0.0,
        },
        "prior_authorization": {
            "passed": not bool(claim.get("prior_auth_required", False)),
        },
        "duplicate_check": {
            "is_duplicate": False,
        },
        "risk_flags": [],
        "failed_rules": [],
    }
    readiness_score = {
        "total_score": 92,
        "decision_confidence": 0.92,
        "risk_level": "LOW",
        "requires_human_review": False,
        "routing_reasons": [],
        "breakdown": [],
    }
    adjudication_decision = {
        "recommendation": "APPROVE",
        "approved_amount": float(claim.get("billed_amount") or 0),
        "denied_amount": 0.0,
        "reason_code": "DEV_EXPLANATION_TEST",
        "confidence": 0.92,
        "human_review_recommended": False,
    }

    result = generate_adjudication_explanation_with_bedrock(
        claim=claim,
        rule_results=rule_results,
        readiness_score=readiness_score,
        adjudication_decision=adjudication_decision,
        evidence_used=evidence_used,
    )
    return BedrockExplanationTestResponse(
        success=True,
        explanation=result["explanation"],
        fallback_used=bool(result["fallback_used"]),
        model_id=result.get("model_id"),
        limitations=list(result.get("limitations") or []),
        used_evidence_ids=list(result.get("used_evidence_ids") or []),
        llm_used=bool(result.get("llm_used", False)),
    )


def _load_claim_context(
    db: Session,
    claim_id: str,
) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    claim_model = db.query(Claim).filter(Claim.claim_id == claim_id).first()
    if claim_model is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} was not found.")

    member_model = db.query(Member).filter(Member.member_id == claim_model.member_id).first()
    provider_model = db.query(Provider).filter(Provider.provider_id == claim_model.provider_id).first()

    claim = {
        "claim_id": claim_model.claim_id,
        "member_id": claim_model.member_id,
        "provider_id": claim_model.provider_id,
        "procedure_code": claim_model.procedure_code,
        "diagnosis_code": claim_model.diagnosis_code,
        "billed_amount": float(claim_model.billed_amount),
        "date_of_service": claim_model.date_of_service.isoformat(),
        "place_of_service": claim_model.place_of_service,
        "prior_auth_required": claim_model.prior_auth_required,
        "status": claim_model.status.value,
    }
    member = None
    if member_model is not None:
        member = {
            "member_id": member_model.member_id,
            "plan_id": member_model.plan_id,
            "is_active": member_model.is_active,
            "coverage_start": member_model.coverage_start.isoformat(),
            "coverage_end": member_model.coverage_end.isoformat(),
        }
    provider = None
    if provider_model is not None:
        provider = {
            "provider_id": provider_model.provider_id,
            "name": provider_model.name,
            "network_status": provider_model.network_status.value,
        }
    return claim, member, provider


def _collect_selected_evidence(
    *,
    claim: dict[str, Any],
    member: dict[str, Any] | None,
    provider: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if not bedrock_settings.retrieval_enabled:
        return []

    retrieval_result = retrieve_policy_evidence_from_bedrock(
        claim=claim,
        member=member,
        provider=provider,
        top_k=bedrock_settings.bedrock_retrieval_top_k,
    )
    candidates = list(retrieval_result.get("evidence_candidates") or [])
    scoring_result = score_evidence_candidates(
        candidates=candidates,
        claim=claim,
        member=member,
        provider=provider,
    )
    return list(scoring_result.get("selected_evidence") or [])
