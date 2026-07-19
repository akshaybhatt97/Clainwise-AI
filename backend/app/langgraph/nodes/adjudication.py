from __future__ import annotations

from decimal import Decimal
from time import perf_counter
from typing import Any

from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.services.llm_service import LLMAdjudicationOutput, LLMService
from app.services.observability_service import (
    elapsed_ms,
    emit_observability_event,
    metadata_from_state,
    start_timer,
)


def adjudication_node(state: ClaimAdjudicationGraphState) -> dict:
    node_started_at = start_timer()
    claim = state.get("claim") or {}
    claim_id = state["claim_id"]
    intake_result = state.get("intake_result") or {}
    eligibility_result = state.get("eligibility_result") or {}
    provider_result = state.get("provider_result") or {}
    policy_evidence = list(state.get("policy_evidence", []))
    evidence_reference_ids = list(state.get("evidence_reference_ids", []))
    rule_results = state.get("rule_results") or {}

    emit_observability_event(
        "NODE_STARTED",
        metadata_from_state(
            state,
            extra={
                "node": "Adjudication Agent",
                "policy_evidence_count": len(policy_evidence),
            },
        ),
    )

    deterministic_decision = _build_deterministic_decision(
        claim=claim,
        intake_result=intake_result,
        eligibility_result=eligibility_result,
        provider_result=provider_result,
        policy_evidence=policy_evidence,
        evidence_reference_ids=evidence_reference_ids,
        rule_results=rule_results,
    )
    explanation_started_at = start_timer()
    emit_observability_event(
        "MODEL_EXPLANATION_STARTED",
        metadata_from_state(
            state,
            model_id=LLMService().model,
            extra={
                "node": "Adjudication Agent",
                "purpose": "ADJUDICATION_EXPLANATION",
            },
        ),
    )
    decision = _maybe_enhance_with_llm(
        claim=claim,
        policy_evidence=policy_evidence,
        intake_result=intake_result,
        eligibility_result=eligibility_result,
        provider_result=provider_result,
        rule_results=rule_results,
        deterministic_decision=deterministic_decision,
    )
    explanation_latency_ms = elapsed_ms(explanation_started_at)
    llm_used = decision.get("explanation") != deterministic_decision.get("explanation")
    emit_observability_event(
        "MODEL_EXPLANATION_COMPLETED",
        metadata_from_state(
            state,
            model_id=LLMService().model,
            model_latency_ms=explanation_latency_ms,
            fallback_used=not llm_used,
            extra={
                "node": "Adjudication Agent",
                "purpose": "ADJUDICATION_EXPLANATION",
                "llm_used": llm_used,
                "recommendation": decision.get("recommendation"),
            },
        ),
    )

    summary = (
        f"Generated a deterministic {decision['recommendation']} recommendation"
        f"{' with LLM-enhanced explanation.' if decision['explanation'] != deterministic_decision['explanation'] else '.'}"
    )

    trace_item = make_node_trace(
        node_name="Adjudication Agent",
        node_type=NodeType.ADJUDICATION.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "intake_result": intake_result,
            "eligibility_result": eligibility_result,
            "provider_result": provider_result,
            "rule_results": rule_results,
            "policy_evidence_count": len(policy_evidence),
        },
        output_snapshot=decision,
        evidence_used=decision["evidence_used"],
        rule_results=rule_results,
        score=None,
        score_breakdown={},
        scoring_method="DETERMINISTIC_ADJUDICATION",
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Adjudication Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="ADJUDICATION_COMPLETED",
        payload={
            "claim_id": claim_id,
            "recommendation": decision["recommendation"],
            "reason_code": decision["reason_code"],
            "human_review_recommended": decision["human_review_recommended"],
            "evidence_reference_ids": decision["evidence_reference_ids"],
        },
    )

    requires_human_review = (
        state.get("requires_human_review", False)
        or decision["human_review_recommended"]
    )
    next_action = state.get("next_action")
    if decision["recommendation"] == "REQUEST_INFO":
        next_action = "REQUEST_INFO"
    elif requires_human_review:
        next_action = "HUMAN_REVIEW_REQUIRED"

    emit_observability_event(
        "NODE_COMPLETED",
        metadata_from_state(
            state,
            model_id=LLMService().model,
            model_latency_ms=explanation_latency_ms,
            total_latency_ms=elapsed_ms(node_started_at),
            fallback_used=not llm_used,
            human_review_required=requires_human_review,
            extra={
                "node": "Adjudication Agent",
                "recommendation": decision.get("recommendation"),
                "reason_code": decision.get("reason_code"),
            },
        ),
    )

    return {
        "adjudication_decision": decision,
        "current_node": "Adjudication Agent",
        "requires_human_review": requires_human_review,
        "next_action": next_action,
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }


def _build_deterministic_decision(
    *,
    claim: dict[str, Any],
    intake_result: dict[str, Any],
    eligibility_result: dict[str, Any],
    provider_result: dict[str, Any],
    policy_evidence: list[dict[str, Any]],
    evidence_reference_ids: list[str],
    rule_results: dict[str, Any],
) -> dict[str, Any]:
    billed_amount = _decimal_or_none(claim.get("billed_amount"))
    failed_rules = set(rule_results.get("failed_rules", []))
    fee_schedule = rule_results.get("fee_schedule") or {}
    duplicate_check = rule_results.get("duplicate_check") or {}
    prior_authorization = rule_results.get("prior_authorization") or {}

    evidence_used = policy_evidence[:5]
    weak_policy_evidence = len(policy_evidence) == 0

    if not intake_result.get("is_valid", False):
        return {
            "recommendation": "REQUEST_INFO",
            "approved_amount": None,
            "denied_amount": None,
            "reason_code": "MISSING_REQUIRED_FIELDS",
            "explanation": (
                "Required claim intake fields are missing, so the claim cannot continue until additional information is provided."
            ),
            "evidence_used": evidence_used,
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    member_exists = bool(eligibility_result.get("member_exists", False))
    member_active = bool(eligibility_result.get("member_active", False))
    coverage_valid = bool(eligibility_result.get("coverage_valid_on_service_date", False))
    if not member_exists or not member_active or not coverage_valid:
        return {
            "recommendation": "MANUAL_REVIEW",
            "approved_amount": None,
            "denied_amount": float(billed_amount) if billed_amount is not None else None,
            "reason_code": "ELIGIBILITY_FAILURE",
            "explanation": (
                "Member eligibility checks found missing or inactive coverage details, so the claim should be reviewed by a human adjudicator before any binding decision."
            ),
            "evidence_used": evidence_used,
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    if not prior_authorization.get("passed", True):
        return {
            "recommendation": "MANUAL_REVIEW",
            "approved_amount": None,
            "denied_amount": None,
            "reason_code": "PRIOR_AUTH_REVIEW",
            "explanation": (
                "The claim requires prior authorization and no authorization record was found, so a human reviewer should confirm authorization evidence."
            ),
            "evidence_used": evidence_used,
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    if duplicate_check.get("is_duplicate", False):
        return {
            "recommendation": "MANUAL_REVIEW",
            "approved_amount": None,
            "denied_amount": None,
            "reason_code": "POTENTIAL_DUPLICATE",
            "explanation": (
                "A duplicate-like claim pattern was detected for the same member, provider, procedure, and service date, so the claim should be reviewed manually."
            ),
            "evidence_used": evidence_used,
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    if weak_policy_evidence:
        return {
            "recommendation": "MANUAL_REVIEW",
            "approved_amount": None,
            "denied_amount": None,
            "reason_code": "WEAK_POLICY_EVIDENCE",
            "explanation": (
                "Policy retrieval did not return strong supporting evidence, so the claim should be routed to human review rather than rely on weak automated support."
            ),
            "evidence_used": [],
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    if "fee_schedule" in failed_rules and fee_schedule.get("fee_schedule_found"):
        allowed_amount = _decimal_or_none(fee_schedule.get("allowed_amount"))
        excess_amount = _decimal_or_none(fee_schedule.get("excess_amount")) or Decimal("0")
        approved_amount = allowed_amount if allowed_amount is not None else None
        denied_amount = excess_amount if excess_amount > 0 else None
        return {
            "recommendation": "APPROVE_PARTIAL",
            "approved_amount": float(approved_amount) if approved_amount is not None else None,
            "denied_amount": float(denied_amount) if denied_amount is not None else None,
            "reason_code": "ABOVE_ALLOWABLE",
            "explanation": (
                "The billed amount exceeds the deterministic allowable amount in the fee schedule, so only the allowable portion is recommended for payment."
            ),
            "evidence_used": evidence_used,
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    if not provider_result.get("provider_exists", False) or not provider_result.get("is_in_network", False):
        return {
            "recommendation": "MANUAL_REVIEW",
            "approved_amount": None,
            "denied_amount": None,
            "reason_code": "PROVIDER_REVIEW",
            "explanation": (
                "Provider validation found an unknown or out-of-network provider, so reimbursement handling should be reviewed manually."
            ),
            "evidence_used": evidence_used,
            "evidence_reference_ids": evidence_reference_ids,
            "human_review_recommended": True,
        }

    return {
        "recommendation": "APPROVE",
        "approved_amount": float(billed_amount) if billed_amount is not None else None,
        "denied_amount": 0.0 if billed_amount is not None else None,
        "reason_code": "CLEAN_CLAIM",
        "explanation": (
            "Required claim fields are present, eligibility checks passed, provider validation passed, policy evidence was retrieved, and deterministic rule checks support approval."
        ),
        "evidence_used": evidence_used,
        "evidence_reference_ids": evidence_reference_ids,
        "human_review_recommended": False,
    }


def _maybe_enhance_with_llm(
    *,
    claim: dict[str, Any],
    policy_evidence: list[dict[str, Any]],
    intake_result: dict[str, Any],
    eligibility_result: dict[str, Any],
    provider_result: dict[str, Any],
    rule_results: dict[str, Any],
    deterministic_decision: dict[str, Any],
) -> dict[str, Any]:
    llm_service = LLMService()
    if not llm_service.enabled:
        return deterministic_decision

    deterministic_payload = {
        "claim_id": claim.get("claim_id", claim.get("id", "unknown")),
        "recommendation": deterministic_decision["recommendation"],
        "approved_amount": Decimal(str(deterministic_decision["approved_amount"] or 0)),
        "denied_amount": Decimal(str(deterministic_decision["denied_amount"] or 0)),
        "confidence": 0.84 if deterministic_decision["human_review_recommended"] else 0.94,
        "reason_code": deterministic_decision["reason_code"],
        "explanation": deterministic_decision["explanation"],
        "evidence": deterministic_decision["evidence_used"],
    }

    llm_result = llm_service.generate_adjudication_reasoning(
        claim=claim,
        member_eligibility_result=[eligibility_result],
        provider_result=[provider_result],
        policy_evidence=[],
        rule_results=[
            {"rule_name": key, "details": value}
            for key, value in rule_results.items()
            if key not in {"failed_rules", "risk_flags"}
        ],
        deterministic_decision=type(
            "DeterministicDecisionProxy",
            (),
            {"model_dump": lambda self, mode="json": deterministic_payload},
        )(),
    )

    if not llm_result.enabled or llm_result.content is None or llm_result.invalid_output:
        return deterministic_decision

    llm_output = llm_result.content
    if not isinstance(llm_output, LLMAdjudicationOutput):
        return deterministic_decision

    if llm_output.recommendation.value != deterministic_decision["recommendation"]:
        return deterministic_decision

    updated_decision = dict(deterministic_decision)
    explanation = llm_output.explanation.strip()
    if explanation:
        updated_decision["explanation"] = explanation
    return updated_decision


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None
