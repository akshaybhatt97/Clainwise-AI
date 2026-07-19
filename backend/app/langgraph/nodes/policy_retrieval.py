from __future__ import annotations

import hashlib
from time import perf_counter
from typing import Any

from sqlalchemy.orm import Session

from app.core.bedrock_config import bedrock_settings
from app.db import SessionLocal
from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.models.policy_document import PolicyDocument
from app.schemas.provider import ProviderResponse
from app.services.bedrock_retrieval_service import retrieve_policy_evidence_from_bedrock
from app.services.evidence_scoring_service import score_evidence_candidates
from app.services.policy_rag_service import PolicyRAGService
from app.services.observability_service import (
    default_knowledge_base_id,
    elapsed_ms,
    emit_observability_event,
    metadata_from_state,
    start_timer,
)
from app.services.retrieval_trace_service import save_evidence_candidates, save_retrieval_trace


def policy_retrieval_node(state: ClaimAdjudicationGraphState) -> dict:
    node_started_at = start_timer()
    claim = state.get("claim") or {}
    claim_id = state["claim_id"]
    run_id = state.get("run_id", "")
    procedure_code = str(claim.get("procedure_code") or "").strip()
    diagnosis_code = str(claim.get("diagnosis_code") or "").strip()
    place_of_service = str(claim.get("place_of_service") or "").strip()
    prior_auth_required = bool(claim.get("prior_auth_required", False))
    billed_amount = str(claim.get("billed_amount") or "")

    provider_payload = state.get("provider")
    provider = (
        ProviderResponse.model_validate(provider_payload)
        if provider_payload is not None
        else None
    )

    member = state.get("member")
    top_k = bedrock_settings.bedrock_retrieval_top_k or 8
    bedrock_attempted = False
    fallback_used = False
    retrieval_mode = "FALLBACK_LOCAL"
    query_text = ""
    evidence_candidates: list[dict[str, Any]] = []
    evidence_scoring_result: dict[str, Any] | None = None
    retrieval_trace: list[dict[str, Any]] = []
    selected_evidence_candidate_ids: list[str] = []
    bedrock_result: dict[str, Any] | None = None
    retrieval_latency_ms: int | None = None
    scoring_latency_ms: int | None = None

    emit_observability_event(
        "NODE_STARTED",
        metadata_from_state(
            state,
            extra={
                "node": "Policy Retrieval Agent",
                "procedure_code": procedure_code,
                "place_of_service": place_of_service,
            },
        ),
    )

    policy_evidence: list[dict[str, Any]] = []
    if bedrock_settings.retrieval_enabled:
        bedrock_attempted = True
        emit_observability_event(
            "BEDROCK_RETRIEVAL_STARTED",
            metadata_from_state(
                state,
                knowledge_base_id=default_knowledge_base_id(),
                extra={
                    "top_k": top_k,
                    "node": "Policy Retrieval Agent",
                },
            ),
        )
        retrieval_started_at = start_timer()
        bedrock_claim = {**claim, "run_id": run_id}
        bedrock_result = retrieve_policy_evidence_from_bedrock(
            claim=bedrock_claim,
            member=member,
            provider=provider_payload,
            top_k=top_k,
        )
        retrieval_latency_ms = elapsed_ms(retrieval_started_at)
        query_text = str(bedrock_result.get("query") or "")
        evidence_candidates = list(bedrock_result.get("evidence_candidates") or [])
        emit_observability_event(
            "BEDROCK_RETRIEVAL_COMPLETED",
            metadata_from_state(
                state,
                knowledge_base_id=default_knowledge_base_id(),
                retrieval_latency_ms=retrieval_latency_ms,
                error_count=1 if bedrock_result.get("error") else 0,
                fallback_used=bool(bedrock_result.get("error")),
                extra={
                    "node": "Policy Retrieval Agent",
                    "retrieved_count": len(evidence_candidates),
                    "retrieval_method": bedrock_result.get("retrieval_method"),
                },
            ),
        )
        scoring_started_at = start_timer()
        evidence_scoring_result = score_evidence_candidates(
            candidates=evidence_candidates,
            claim=claim,
            member=member,
            provider=provider_payload,
        )
        scoring_latency_ms = elapsed_ms(scoring_started_at)
        selected_evidence = evidence_scoring_result.get("selected_evidence", [])
        if selected_evidence:
            retrieval_mode = "BEDROCK_KB_VECTOR"
            policy_evidence = [
                _normalize_bedrock_selected_evidence(item)
                for item in selected_evidence
            ]
        else:
            fallback_used = True

        retrieval_trace.append(
            {
                "attempt": "bedrock",
                "query_text": query_text,
                "retrieval_method": str(bedrock_result.get("retrieval_method") or "FALLBACK"),
                "top_k": top_k,
                "retrieved_count": len(evidence_candidates),
                "selected_count": int((evidence_scoring_result or {}).get("selected_count", 0)),
                "error": bedrock_result.get("error"),
                "fallback_used": fallback_used,
            }
        )
        if bedrock_result.get("audit_event"):
            retrieval_trace[-1]["audit_event_type"] = bedrock_result["audit_event"].get("event_type")

    if not policy_evidence:
        local_result = _run_local_retrieval(
            procedure_code=procedure_code,
            diagnosis_code=diagnosis_code,
            place_of_service=place_of_service,
            prior_auth_required=prior_auth_required,
            provider=provider,
        )
        local_mode = local_result["retrieval_mode"]
        retrieval_mode = _resolve_local_retrieval_method(local_mode, bedrock_attempted)
        policy_evidence = local_result["policy_evidence"]
        fallback_used = bedrock_attempted or local_mode == "keyword_fallback"
        local_candidates = [
            _policy_evidence_to_candidate(item, retrieval_mode)
            for item in policy_evidence
        ]
        evidence_candidates = local_candidates
        scoring_started_at = start_timer()
        evidence_scoring_result = score_evidence_candidates(
            candidates=local_candidates,
            claim=claim,
            member=member,
            provider=provider_payload,
        )
        scoring_latency_ms = elapsed_ms(scoring_started_at)
        retrieval_trace.append(
            {
                "attempt": "local",
                "query_text": query_text,
                "retrieval_method": retrieval_mode,
                "top_k": 5,
                "retrieved_count": len(policy_evidence),
                "selected_count": int((evidence_scoring_result or {}).get("selected_count", 0)),
                "fallback_used": fallback_used,
            }
        )

    emit_observability_event(
        "EVIDENCE_SCORING_COMPLETED",
        metadata_from_state(
            state,
            knowledge_base_id=default_knowledge_base_id() if bedrock_attempted else None,
            retrieval_latency_ms=retrieval_latency_ms,
            tool_latency_ms=scoring_latency_ms,
            fallback_used=fallback_used,
            extra={
                "node": "Policy Retrieval Agent",
                "selected_count": int((evidence_scoring_result or {}).get("selected_count", 0)),
                "strong_count": int((evidence_scoring_result or {}).get("strong_count", 0)),
                "moderate_count": int((evidence_scoring_result or {}).get("moderate_count", 0)),
                "weak_count": int((evidence_scoring_result or {}).get("weak_count", 0)),
                "rejected_count": int((evidence_scoring_result or {}).get("rejected_count", 0)),
            },
        ),
    )

    weak_evidence = len(policy_evidence) == 0
    trace_id, candidate_ids = _persist_retrieval_artifacts(
        claim_id=claim_id,
        run_id=run_id,
        claim=claim,
        member=member,
        provider=provider_payload,
        procedure_code=procedure_code,
        diagnosis_code=diagnosis_code,
        place_of_service=place_of_service,
        prior_auth_required=prior_auth_required,
        billed_amount=billed_amount,
        retrieval_mode=retrieval_mode,
        query_text=query_text,
        top_k=top_k if bedrock_attempted else 5,
        evidence_candidates=evidence_candidates,
        evidence_scoring_result=evidence_scoring_result,
        fallback_used=fallback_used,
        error_message=(bedrock_result or {}).get("error"),
    )
    selected_evidence_candidate_ids = [
        candidate_ids[index]
        for index, candidate in enumerate(evidence_candidates)
        if index < len(candidate_ids) and candidate.get("selected_for_decision")
    ]

    evidence_reference_ids = [_build_evidence_reference_id(item) for item in policy_evidence]
    selected_titles = [str(item.get("source_title") or "Unknown source") for item in policy_evidence]
    scoring_counts = evidence_scoring_result or {}

    summary = (
        f"Retrieved {len(policy_evidence)} policy evidence snippet(s) using {retrieval_mode}."
        if policy_evidence
        else "No policy evidence was found. Retrieval completed with weak supporting evidence."
    )

    trace_item = make_node_trace(
        node_name="Policy Retrieval Agent",
        node_type=NodeType.POLICY_RETRIEVAL.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "procedure_code": procedure_code,
            "diagnosis_code": diagnosis_code,
            "place_of_service": place_of_service,
            "prior_auth_required": prior_auth_required,
            "billed_amount": billed_amount,
        },
        output_snapshot={
            "evidence_count": len(policy_evidence),
            "retrieval_mode": retrieval_mode,
            "weak_evidence": weak_evidence,
            "bedrock_attempted": bedrock_attempted,
            "fallback_used": fallback_used,
        },
        evidence_used=policy_evidence,
        scoring_method=(
            scoring_counts.get("scoring_method")
            if evidence_scoring_result is not None
            else retrieval_mode.upper()
        ),
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Policy Retrieval Agent",
        status=trace_item["status"],
        summary=summary,
        details={
            **trace_item,
            "query_text": query_text,
            "retrieval_method": retrieval_mode,
            "top_k": top_k if bedrock_attempted else 5,
            "retrieved_count": len(evidence_candidates) if bedrock_attempted else len(policy_evidence),
            "selected_count": len(policy_evidence),
            "strong_count": int(scoring_counts.get("strong_count", 0)),
            "moderate_count": int(scoring_counts.get("moderate_count", 0)),
            "weak_count": int(scoring_counts.get("weak_count", 0)),
            "rejected_count": int(scoring_counts.get("rejected_count", 0)),
            "selected_evidence_titles": selected_titles,
            "retrieval_trace_id": trace_id,
            "selected_evidence_candidate_ids": selected_evidence_candidate_ids,
            "fallback_used": fallback_used,
            "retrieval_trace": retrieval_trace,
        },
    )
    audit_events: list[dict[str, Any]] = []
    if bedrock_attempted:
        bedrock_audit_event = (bedrock_result or {}).get("audit_event")
        if isinstance(bedrock_audit_event, dict):
            audit_events = append_audit_event(
                {"audit_events": audit_events},
                event_type="BEDROCK_RETRIEVAL_USED",
                payload=bedrock_audit_event,
            )["audit_events"]
    audit_state = append_audit_event(
        {"audit_events": audit_events},
        event_type="POLICY_RETRIEVAL_COMPLETED",
        payload={
            "claim_id": claim_id,
            "retrieval_mode": retrieval_mode,
            "query_text": query_text,
            "top_k": top_k if bedrock_attempted else 5,
            "retrieved_count": len(evidence_candidates) if bedrock_attempted else len(policy_evidence),
            "selected_count": len(policy_evidence),
            "weak_evidence": weak_evidence,
            "fallback_used": fallback_used,
            "evidence_reference_ids": evidence_reference_ids,
        },
    )

    emit_observability_event(
        "NODE_COMPLETED",
        metadata_from_state(
            state,
            knowledge_base_id=default_knowledge_base_id() if bedrock_attempted else None,
            retrieval_latency_ms=retrieval_latency_ms,
            tool_latency_ms=scoring_latency_ms,
            total_latency_ms=elapsed_ms(node_started_at),
            fallback_used=fallback_used,
            human_review_required=weak_evidence,
            extra={
                "node": "Policy Retrieval Agent",
                "retrieval_method": retrieval_mode,
                "evidence_count": len(policy_evidence),
            },
        ),
    )

    return {
        "policy_evidence": policy_evidence,
        "evidence_candidates": evidence_candidates,
        "selected_evidence_candidate_ids": selected_evidence_candidate_ids,
        "evidence_reference_ids": evidence_reference_ids,
        "retrieval_trace": retrieval_trace,
        "evidence_scoring_result": evidence_scoring_result,
        "current_node": "Policy Retrieval Agent",
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }


def _run_local_retrieval(
    *,
    procedure_code: str,
    diagnosis_code: str,
    place_of_service: str,
    prior_auth_required: bool,
    provider: ProviderResponse | None,
) -> dict[str, Any]:
    rag_service = PolicyRAGService()
    rag_evidence = rag_service.query_policy_evidence(
        procedure_code=procedure_code,
        diagnosis_code=diagnosis_code,
        place_of_service=place_of_service,
        prior_auth_required=prior_auth_required,
        provider=provider,
        top_k=5,
    )

    if rag_evidence:
        return {
            "retrieval_mode": "chromadb",
            "policy_evidence": [
                {
                    "source_type": "POLICY_DOCUMENT",
                    "source_title": item.document_title,
                    "source_section": item.section,
                    "excerpt": item.snippet,
                    "relevance_score": item.relevance_score,
                    "supports_field": _infer_supports_field(item.matched_on),
                    "source_file": item.source_file,
                    "document_type": item.document_type,
                    "version": item.version,
                    "matched_on": item.matched_on,
                }
                for item in rag_evidence
            ],
        }

    with SessionLocal() as db:
        policy_evidence = _keyword_search_evidence(
            db=db,
            procedure_code=procedure_code,
            diagnosis_code=diagnosis_code,
            place_of_service=place_of_service,
            prior_auth_required=prior_auth_required,
            provider=provider,
        )
    return {
        "retrieval_mode": "keyword_fallback",
        "policy_evidence": policy_evidence,
    }


def _normalize_bedrock_selected_evidence(item: dict[str, Any]) -> dict[str, Any]:
    metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    matched_on = _infer_matched_terms(item, metadata)
    location = item.get("location") if isinstance(item.get("location"), dict) else {}
    source_file = (
        str(metadata.get("source_file") or "")
        or str(((location.get("s3Location") or {}).get("uri")) or "")
        or f"bedrock::{item.get('source_title', 'unknown')}"
    )
    return {
        "source_type": str(item.get("source_type") or "POLICY_DOCUMENT"),
        "source_title": str(item.get("source_title") or "Bedrock Knowledge Base Document"),
        "source_section": str(item.get("source_section") or "General"),
        "excerpt": str(item.get("excerpt") or ""),
        "relevance_score": round(float(item.get("final_relevance_score", 0)) / 100, 4),
        "supports_field": _infer_supports_field(matched_on),
        "source_file": source_file,
        "document_type": str(metadata.get("document_type") or "policy"),
        "version": str(metadata.get("version") or metadata.get("effective_year") or "unknown"),
        "matched_on": matched_on,
        "bedrock_score": item.get("bedrock_score"),
        "final_relevance_score": item.get("final_relevance_score"),
        "evidence_strength": item.get("evidence_strength"),
        "score_breakdown": item.get("score_breakdown") or {},
        "retrieval_method": str(item.get("retrieval_method") or "BEDROCK_KB_VECTOR"),
        "metadata": metadata,
        "location": location,
    }


def _persist_retrieval_artifacts(
    *,
    claim_id: str,
    run_id: str,
    claim: dict[str, Any],
    member: dict[str, Any] | None,
    provider: dict[str, Any] | None,
    procedure_code: str,
    diagnosis_code: str,
    place_of_service: str,
    prior_auth_required: bool,
    billed_amount: str,
    retrieval_mode: str,
    query_text: str,
    top_k: int,
    evidence_candidates: list[dict[str, Any]],
    evidence_scoring_result: dict[str, Any] | None,
    fallback_used: bool,
    error_message: str | None,
) -> tuple[int, list[str]]:
    retrieval_result = {
        "query_text": query_text,
        "structured_query_json": {
            "claim_id": claim_id,
            "procedure_code": procedure_code,
            "diagnosis_code": diagnosis_code,
            "place_of_service": place_of_service,
            "prior_auth_required": prior_auth_required,
            "billed_amount": billed_amount,
            "plan_id": (member or {}).get("plan_id"),
            "provider_network_status": (provider or {}).get("network_status"),
            "claim_type": claim.get("claim_type"),
        },
        "retrieval_method": retrieval_mode,
        "knowledge_base_id": (
            bedrock_settings.bedrock_knowledge_base_id if "BEDROCK" in retrieval_mode else None
        ),
        "embedding_model": (
            bedrock_settings.bedrock_embedding_model_id if "BEDROCK" in retrieval_mode else None
        ),
        "top_k": top_k,
        "retrieved_count": len(evidence_candidates),
        "fallback_used": fallback_used,
        "error_message": error_message,
    }
    with SessionLocal() as db:
        trace_id = save_retrieval_trace(
            db=db,
            claim_id=claim_id,
            run_id=run_id,
            retrieval_result=retrieval_result,
            scoring_result=evidence_scoring_result,
        )
        candidate_ids = save_evidence_candidates(
            db=db,
            claim_id=claim_id,
            run_id=run_id,
            trace_id=trace_id,
            candidates=evidence_candidates,
        )
        db.commit()
    return trace_id, candidate_ids


def _resolve_local_retrieval_method(local_mode: str, bedrock_attempted: bool) -> str:
    if bedrock_attempted:
        return "FALLBACK_LOCAL"
    if local_mode == "keyword_fallback":
        return "LOCAL_KEYWORD"
    return "HYBRID"


def _policy_evidence_to_candidate(
    evidence: dict[str, Any],
    retrieval_method: str,
) -> dict[str, Any]:
    matched_on = evidence.get("matched_on")
    match_count = len(matched_on) if isinstance(matched_on, list) else 0
    return {
        "source_type": str(evidence.get("source_type") or "POLICY_DOCUMENT"),
        "source_title": str(evidence.get("source_title") or ""),
        "source_section": str(evidence.get("source_section") or "General"),
        "excerpt": str(evidence.get("excerpt") or ""),
        "bedrock_score": _local_relevance_proxy(
            retrieval_method=retrieval_method,
            raw_relevance_score=evidence.get("relevance_score"),
            match_count=match_count,
        ),
        "metadata": {
            "document_type": evidence.get("document_type"),
            "version": evidence.get("version"),
            "matched_on": evidence.get("matched_on"),
        },
        "location": {
            "source_file": evidence.get("source_file"),
        },
        "retrieval_method": retrieval_method,
    }


def _local_relevance_proxy(
    *,
    retrieval_method: str,
    raw_relevance_score: Any,
    match_count: int,
) -> float:
    try:
        base_score = float(raw_relevance_score)
    except (TypeError, ValueError):
        base_score = 0.5

    if retrieval_method == "HYBRID":
        proxy_score = max(base_score, 0.76)
    else:
        proxy_score = max(base_score, 0.72)

    proxy_score += min(0.12, max(0, match_count - 1) * 0.03)
    return round(min(proxy_score, 0.9), 4)


def _infer_matched_terms(candidate: dict[str, Any], metadata: dict[str, Any]) -> list[str]:
    known_matches = metadata.get("matched_on")
    if isinstance(known_matches, list) and known_matches:
        return [str(item) for item in known_matches]

    search_values = [
        str(candidate.get("source_title") or ""),
        str(candidate.get("source_section") or ""),
        str(candidate.get("excerpt") or ""),
        " ".join(f"{key} {value}" for key, value in metadata.items() if value is not None),
    ]
    search_text = " ".join(search_values).lower()
    inferred_terms: list[str] = []
    for term in [
        "prior authorization",
        "prior auth",
        "in network",
        "out of network",
        "dental",
        "vision",
    ]:
        if term in search_text:
            inferred_terms.append(term)
    return inferred_terms or ["policy"]


def _keyword_search_evidence(
    *,
    db: Session,
    procedure_code: str,
    diagnosis_code: str,
    place_of_service: str,
    prior_auth_required: bool,
    provider: ProviderResponse | None,
) -> list[dict]:
    documents = db.query(PolicyDocument).order_by(PolicyDocument.document_type, PolicyDocument.title).all()
    search_terms = {
        procedure_code.lower(),
        diagnosis_code.lower(),
        place_of_service.lower(),
    }
    if prior_auth_required:
        search_terms.update({"prior authorization", "prior auth", "elective"})
    if provider is not None:
        search_terms.add(provider.network_status.replace("_", " ").lower())

    evidence: list[dict] = []
    for document in documents:
        haystack = f"{document.title} {document.document_type} {document.content}".lower()
        matched_terms = [term for term in search_terms if term and term in haystack]
        if not matched_terms:
            continue

        excerpt = _build_excerpt(document.content, matched_terms[0])
        evidence.append(
            {
                "source_type": "POLICY_DOCUMENT",
                "source_title": document.title,
                "source_section": "General",
                "excerpt": excerpt,
                "relevance_score": min(1.0, round(0.35 + 0.15 * len(matched_terms), 4)),
                "supports_field": _infer_supports_field(matched_terms),
                "source_file": f"database::{document.title}",
                "document_type": document.document_type,
                "version": document.version,
                "matched_on": matched_terms,
            }
        )

    return evidence[:5]


def _build_excerpt(content: str, term: str) -> str:
    content_lower = content.lower()
    index = content_lower.find(term.lower())
    if index == -1:
        return content[:220].strip()
    start = max(0, index - 60)
    end = min(len(content), index + 160)
    return content[start:end].strip()


def _infer_supports_field(matched_terms: list[str]) -> str:
    normalized_terms = " ".join(matched_terms).lower()
    if "prior auth" in normalized_terms or "prior authorization" in normalized_terms:
        return "prior_auth_requirement"
    if "out of network" in normalized_terms or "in network" in normalized_terms:
        return "provider_network"
    if "vision" in normalized_terms or "dental" in normalized_terms:
        return "place_of_service_coverage"
    if any(char.isdigit() for char in normalized_terms):
        return "procedure_code_coverage"
    return "general_policy_support"


def _build_evidence_reference_id(evidence: dict) -> str:
    raw_reference = "::".join(
        [
            str(evidence.get("source_type", "POLICY_DOCUMENT")),
            str(evidence.get("source_title", "unknown")),
            str(evidence.get("source_section", "General")),
            str(evidence.get("supports_field", "general_policy_support")),
        ]
    )
    digest = hashlib.sha1(raw_reference.encode("utf-8")).hexdigest()[:12]
    return f"EVR-{digest.upper()}"
