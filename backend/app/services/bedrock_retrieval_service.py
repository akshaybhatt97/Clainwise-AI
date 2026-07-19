from __future__ import annotations

from typing import Any, Optional

from app.core.bedrock_config import bedrock_settings
from app.services.bedrock_client import BedrockClient
from app.services.policy_rag_service import infer_claim_type


def retrieve_policy_evidence_from_bedrock(
    claim: dict,
    member: dict | None,
    provider: dict | None,
    top_k: int = 8,
) -> dict:
    claim_id = str(claim.get("claim_id") or claim.get("id") or "unknown")
    run_id = str(claim.get("run_id") or "unknown")
    effective_top_k = top_k or bedrock_settings.bedrock_retrieval_top_k
    retrieval_query = _build_retrieval_query(claim=claim, member=member, provider=provider)

    client = BedrockClient()
    result = client.retrieve_from_knowledge_base(
        query_text=retrieval_query,
        top_k=effective_top_k,
    )

    if not result.success or not result.payload:
        return {
            "query": retrieval_query,
            "retrieval_method": "FALLBACK",
            "error": result.error
            or "Bedrock retrieval was not available. Local keyword retrieval may continue.",
            "evidence_candidates": [],
            "audit_event": _build_audit_event(
                claim_id=claim_id,
                run_id=run_id,
                top_k=effective_top_k,
                retrieved_count=0,
                retrieval_method="FALLBACK",
                error=result.error,
            ),
        }

    retrieval_results = result.payload.get("retrievalResults", []) or []
    evidence_candidates = [
        _to_evidence_candidate(item)
        for item in retrieval_results
        if isinstance(item, dict)
    ]

    return {
        "query": retrieval_query,
        "retrieval_method": "BEDROCK_KB_VECTOR",
        "error": None,
        "evidence_candidates": evidence_candidates,
        "audit_event": _build_audit_event(
            claim_id=claim_id,
            run_id=run_id,
            top_k=effective_top_k,
            retrieved_count=len(evidence_candidates),
            retrieval_method="BEDROCK_KB_VECTOR",
            error=None,
        ),
    }


def _build_retrieval_query(
    *,
    claim: dict,
    member: Optional[dict],
    provider: Optional[dict],
) -> str:
    procedure_code = str(claim.get("procedure_code") or "").strip()
    diagnosis_code = str(claim.get("diagnosis_code") or "").strip()
    place_of_service = str(claim.get("place_of_service") or "").strip()
    prior_auth_required = bool(claim.get("prior_auth_required", False))
    billed_amount = str(claim.get("billed_amount") or "").strip()
    plan_id = str((member or {}).get("plan_id") or "").strip()
    network_status = str((provider or {}).get("network_status") or "").strip()
    claim_type = infer_claim_type(procedure_code, place_of_service)

    parts = [
        _describe_claim_type(claim_type),
        f"claim CPT {procedure_code}" if procedure_code else "",
        f"diagnosis {diagnosis_code}" if diagnosis_code else "",
        f"place of service {place_of_service.lower()}" if place_of_service else "",
        f"plan {plan_id}" if plan_id else "",
        f"provider network {network_status.replace('_', ' ').lower()}" if network_status else "",
        f"billed amount {billed_amount}" if billed_amount else "",
        "prior authorization required" if prior_auth_required else "no prior authorization required",
        "coverage",
        "allowed amount",
        "fee schedule",
        "medical policy",
    ]

    return " ".join(part for part in parts if part).strip()


def _describe_claim_type(claim_type: str) -> str:
    if claim_type == "vision":
        return "Vision professional evaluation"
    if claim_type == "dental":
        return "Dental professional service"
    return "Professional outpatient medical"


def _to_evidence_candidate(item: dict[str, Any]) -> dict[str, Any]:
    content = item.get("content") or {}
    metadata = item.get("metadata") or {}
    location = item.get("location") or {}
    score = item.get("score")

    source_title = (
        metadata.get("title")
        or metadata.get("document_title")
        or metadata.get("source_title")
        or _extract_title_from_location(location)
        or "Bedrock Knowledge Base Document"
    )
    source_section = (
        metadata.get("section")
        or metadata.get("source_section")
        or metadata.get("chunk")
        or "General"
    )
    excerpt = (
        content.get("text")
        or item.get("excerpt")
        or item.get("text")
        or ""
    )

    return {
        "source_type": "POLICY_DOCUMENT",
        "source_title": str(source_title),
        "source_section": str(source_section),
        "excerpt": str(excerpt),
        "bedrock_score": round(float(score), 4) if score is not None else None,
        "location": location if isinstance(location, dict) else {},
        "metadata": metadata if isinstance(metadata, dict) else {},
        "retrieval_method": "BEDROCK_KB_VECTOR",
    }


def _extract_title_from_location(location: dict[str, Any]) -> Optional[str]:
    s3_location = location.get("s3Location") or {}
    uri = s3_location.get("uri")
    if not isinstance(uri, str) or not uri:
        return None
    filename = uri.rstrip("/").split("/")[-1]
    return filename or None


def _build_audit_event(
    *,
    claim_id: str,
    run_id: str,
    top_k: int,
    retrieved_count: int,
    retrieval_method: str,
    error: Optional[str],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "event_type": "BEDROCK_RETRIEVAL_USED",
        "claim_id": claim_id,
        "run_id": run_id,
        "knowledge_base_id": bedrock_settings.bedrock_knowledge_base_id,
        "top_k": top_k,
        "retrieved_count": retrieved_count,
        "retrieval_method": retrieval_method,
    }
    if error:
        payload["error"] = error
    return payload
