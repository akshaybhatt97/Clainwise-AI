from __future__ import annotations

import json
from hashlib import sha1
from typing import Any, Optional

from app.core.bedrock_config import bedrock_settings
from app.services.bedrock_client import BedrockClient

SYSTEM_INSTRUCTION = (
    "You are not the claim decision maker. The recommendation, scores, approved amount, "
    "denied amount, and routing decision are already computed by deterministic services. "
    "Write a concise reviewer-facing explanation grounded only in the provided evidence "
    "and rule results."
)


def generate_adjudication_explanation_with_bedrock(
    claim: dict,
    rule_results: dict,
    readiness_score: dict,
    adjudication_decision: dict,
    evidence_used: list[dict],
) -> dict[str, Any]:
    purpose = "ADJUDICATION_EXPLANATION"
    fallback = _fallback_response(
        purpose=purpose,
        explanation=_build_adjudication_fallback(adjudication_decision, rule_results, evidence_used),
        evidence_used=evidence_used,
    )
    if not bedrock_settings.enable_bedrock_explanations:
        return fallback

    client = BedrockClient()
    if not client.explanation_enabled:
        return fallback

    payload = {
        "task": purpose,
        "claim": _sanitize_claim(claim),
        "rule_results": _sanitize_rule_results(rule_results),
        "readiness_score": _sanitize_readiness_score(readiness_score),
        "adjudication_decision": _sanitize_adjudication_decision(adjudication_decision),
        "evidence_used": _sanitize_evidence(evidence_used),
        "response_schema": {
            "explanation": "string",
            "limitations": ["string"],
            "used_evidence_ids": ["string"],
        },
    }
    result = client.converse(
        system_prompt=SYSTEM_INSTRUCTION,
        user_message=json.dumps(payload),
        model_id=bedrock_settings.bedrock_generation_model_id,
        inference_config={"temperature": 0.1, "maxTokens": 500},
    )
    return _build_response_from_bedrock_result(
        result=result,
        purpose=purpose,
        fallback=fallback,
        allowed_evidence_ids=_evidence_ids(evidence_used),
    )


def generate_judge_summary_with_bedrock(
    judge_evaluation: dict,
    rule_results: dict,
    readiness_score: dict,
    evidence_used: list[dict],
) -> dict[str, Any]:
    purpose = "JUDGE_SUMMARY"
    fallback = _fallback_response(
        purpose=purpose,
        explanation=_build_judge_fallback(judge_evaluation, rule_results, evidence_used),
        evidence_used=evidence_used,
    )
    if not bedrock_settings.enable_bedrock_judge_summary:
        return fallback

    client = BedrockClient()
    if not client.judge_summary_enabled:
        return fallback

    payload = {
        "task": purpose,
        "judge_evaluation": _sanitize_judge_evaluation(judge_evaluation),
        "rule_results": _sanitize_rule_results(rule_results),
        "readiness_score": _sanitize_readiness_score(readiness_score),
        "evidence_used": _sanitize_evidence(evidence_used),
        "response_schema": {
            "explanation": "string",
            "limitations": ["string"],
            "used_evidence_ids": ["string"],
        },
    }
    result = client.converse(
        system_prompt=SYSTEM_INSTRUCTION,
        user_message=json.dumps(payload),
        model_id=bedrock_settings.bedrock_generation_model_id,
        inference_config={"temperature": 0.1, "maxTokens": 400},
    )
    return _build_response_from_bedrock_result(
        result=result,
        purpose=purpose,
        fallback=fallback,
        allowed_evidence_ids=_evidence_ids(evidence_used),
    )


def _build_response_from_bedrock_result(
    *,
    result,
    purpose: str,
    fallback: dict[str, Any],
    allowed_evidence_ids: list[str],
) -> dict[str, Any]:
    if not result.enabled or not result.used or not result.success or not result.payload:
        return fallback

    parsed = _extract_json_payload(result.payload)
    if not isinstance(parsed, dict):
        return fallback

    explanation = str(parsed.get("explanation") or "").strip()
    limitations = parsed.get("limitations")
    used_evidence_ids = parsed.get("used_evidence_ids")

    if not explanation:
        return fallback
    if not isinstance(limitations, list) or not all(isinstance(item, str) for item in limitations):
        return fallback
    if not isinstance(used_evidence_ids, list) or not all(isinstance(item, str) for item in used_evidence_ids):
        return fallback

    filtered_evidence_ids = [
        item for item in used_evidence_ids
        if item in allowed_evidence_ids
    ]
    model_id = bedrock_settings.bedrock_generation_model_id
    return {
        "explanation": explanation,
        "limitations": limitations or ["Generated summary should be validated against the deterministic review packet."],
        "used_evidence_ids": filtered_evidence_ids,
        "llm_used": True,
        "fallback_used": False,
        "model_id": model_id,
        "audit_event": {
            "event_type": "BEDROCK_LLM_USED",
            "purpose": purpose,
            "model_id": model_id,
            "guardrail_used": bool(bedrock_settings.guardrail_config),
            "fallback_used": False,
        },
    }


def _fallback_response(
    *,
    purpose: str,
    explanation: str,
    evidence_used: list[dict],
) -> dict[str, Any]:
    model_id = bedrock_settings.bedrock_generation_model_id
    return {
        "explanation": explanation,
        "limitations": [
            "Narrative summary used deterministic fallback text because Bedrock generation was unavailable or disabled.",
        ],
        "used_evidence_ids": _evidence_ids(evidence_used),
        "llm_used": False,
        "fallback_used": True,
        "model_id": model_id,
        "audit_event": {
            "event_type": "BEDROCK_LLM_USED",
            "purpose": purpose,
            "model_id": model_id,
            "guardrail_used": bool(bedrock_settings.guardrail_config),
            "fallback_used": True,
        },
    }


def _sanitize_claim(claim: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = {
        "claim_id",
        "procedure_code",
        "diagnosis_code",
        "billed_amount",
        "date_of_service",
        "place_of_service",
        "prior_auth_required",
        "status",
    }
    return {key: claim.get(key) for key in allowed_keys if key in claim}


def _sanitize_rule_results(rule_results: dict[str, Any]) -> dict[str, Any]:
    return _safe_json(rule_results)


def _sanitize_readiness_score(readiness_score: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = {
        "total_score",
        "decision_confidence",
        "risk_level",
        "requires_human_review",
        "routing_reasons",
        "breakdown",
    }
    return {key: readiness_score.get(key) for key in allowed_keys if key in readiness_score}


def _sanitize_adjudication_decision(adjudication_decision: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = {
        "recommendation",
        "approved_amount",
        "denied_amount",
        "reason_code",
        "confidence",
        "human_review_recommended",
    }
    return {key: adjudication_decision.get(key) for key in allowed_keys if key in adjudication_decision}


def _sanitize_judge_evaluation(judge_evaluation: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = {
        "judge_score",
        "verdict",
        "requires_human_review",
        "hallucination_detected",
        "policy_evidence_used_correctly",
        "issues",
        "breakdown",
    }
    return {key: judge_evaluation.get(key) for key in allowed_keys if key in judge_evaluation}


def _sanitize_evidence(evidence_used: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for item in evidence_used:
        sanitized.append(
            {
                "evidence_id": _derive_evidence_id(item),
                "source_title": item.get("source_title"),
                "source_section": item.get("source_section"),
                "excerpt": str(item.get("excerpt") or "")[:280],
                "supports_field": item.get("supports_field"),
                "final_relevance_score": item.get("final_relevance_score"),
                "evidence_strength": item.get("evidence_strength"),
            }
        )
    return sanitized


def _extract_json_payload(payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    output = payload.get("output") or {}
    message = output.get("message") or {}
    contents = message.get("content") or []
    texts: list[str] = []
    for item in contents:
        if isinstance(item, dict) and isinstance(item.get("text"), str):
            texts.append(item["text"])
    raw_text = "\n".join(texts).strip()
    if not raw_text:
        return None
    try:
        return json.loads(raw_text)
    except Exception:
        start = raw_text.find("{")
        end = raw_text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        try:
            return json.loads(raw_text[start : end + 1])
        except Exception:
            return None


def _evidence_ids(evidence_used: list[dict[str, Any]]) -> list[str]:
    return [_derive_evidence_id(item) for item in evidence_used]


def _derive_evidence_id(item: dict[str, Any]) -> str:
    explicit = item.get("evidence_id") or item.get("candidate_id") or item.get("source_file")
    if explicit:
        return str(explicit)
    raw = "::".join(
        [
            str(item.get("source_title") or "unknown"),
            str(item.get("source_section") or "general"),
            str(item.get("supports_field") or "policy"),
        ]
    )
    return f"EVID-{sha1(raw.encode('utf-8')).hexdigest()[:12].upper()}"


def _build_adjudication_fallback(
    adjudication_decision: dict[str, Any],
    rule_results: dict[str, Any],
    evidence_used: list[dict[str, Any]],
) -> str:
    recommendation = adjudication_decision.get("recommendation", "UNSPECIFIED")
    reason_code = adjudication_decision.get("reason_code", "NO_REASON_CODE")
    failed_rules = ", ".join(rule_results.get("failed_rules", [])[:4]) or "no failed rules were recorded"
    evidence_titles = ", ".join(
        str(item.get("source_title") or "Untitled evidence") for item in evidence_used[:3]
    ) or "no policy evidence was selected"
    return (
        f"Deterministic review recommends {recommendation} under reason code {reason_code}. "
        f"Key rule findings: {failed_rules}. Supporting evidence considered: {evidence_titles}."
    )


def _build_judge_fallback(
    judge_evaluation: dict[str, Any],
    rule_results: dict[str, Any],
    evidence_used: list[dict[str, Any]],
) -> str:
    verdict = judge_evaluation.get("verdict", "UNSPECIFIED")
    judge_score = judge_evaluation.get("judge_score", "N/A")
    issues = ", ".join(judge_evaluation.get("issues", [])[:4]) or "no judge issues were recorded"
    failed_rules = ", ".join(rule_results.get("failed_rules", [])[:3]) or "no failed rules were recorded"
    evidence_titles = ", ".join(
        str(item.get("source_title") or "Untitled evidence") for item in evidence_used[:3]
    ) or "no policy evidence was selected"
    return (
        f"Deterministic judge review returned {verdict} with score {judge_score}. "
        f"Observed issues: {issues}. Relevant rule findings: {failed_rules}. "
        f"Evidence reviewed: {evidence_titles}."
    )


def _safe_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _safe_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe_json(item) for item in value]
    return value
