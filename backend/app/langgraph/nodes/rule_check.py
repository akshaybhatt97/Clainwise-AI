from __future__ import annotations

import hashlib
import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.langgraph.state import (
    ClaimAdjudicationGraphState,
    append_audit_event,
    append_trace,
)
from app.langgraph.types import NodeStatus, NodeType, make_node_trace
from app.models.claim import Claim
from app.models.policy_document import PolicyDocument


def rule_check_node(state: ClaimAdjudicationGraphState) -> dict:
    claim = state.get("claim") or {}
    claim_id = state["claim_id"]
    member = state.get("member") or {}
    provider = state.get("provider") or {}
    intake_result = state.get("intake_result") or {}
    eligibility_result = state.get("eligibility_result") or {}
    provider_result = state.get("provider_result") or {}

    billed_amount = Decimal(str(claim.get("billed_amount") or "0"))
    procedure_code = str(claim.get("procedure_code") or "")
    member_id = str(claim.get("member_id") or "")
    provider_id = str(claim.get("provider_id") or "")
    date_of_service = claim.get("date_of_service")
    network_status = str(provider.get("network_status") or provider_result.get("network_status") or "UNKNOWN")

    with SessionLocal() as db:
        prior_authorization_result = _evaluate_prior_authorization(claim_id, claim)
        fee_schedule_result = _evaluate_fee_schedule(
            db=db,
            procedure_code=procedure_code,
            billed_amount=billed_amount,
            network_status=network_status,
        )
        duplicate_result = _evaluate_duplicate_claim(
            db=db,
            claim_id=claim_id,
            member_id=member_id,
            provider_id=provider_id,
            procedure_code=procedure_code,
            date_of_service=date_of_service,
        )

    required_fields_result = {
        "passed": bool(intake_result.get("is_valid", False)),
        "missing_fields": intake_result.get("missing_fields", []),
        "can_continue": bool(intake_result.get("can_continue", False)),
    }

    eligibility_rule_result = {
        "passed": (
            bool(eligibility_result.get("member_exists", False))
            and bool(eligibility_result.get("member_active", False))
            and bool(eligibility_result.get("coverage_valid_on_service_date", False))
        ),
        "details": eligibility_result,
    }
    provider_rule_result = {
        "passed": (
            bool(provider_result.get("provider_exists", False))
            and bool(provider_result.get("is_in_network", False))
        ),
        "details": provider_result,
    }

    failed_rules = []
    risk_flags = []

    if not required_fields_result["passed"]:
        failed_rules.append("required_fields")
        risk_flags.append("MISSING_REQUIRED_FIELDS")
    if not prior_authorization_result["passed"]:
        failed_rules.append("prior_authorization")
        risk_flags.append(prior_authorization_result["risk_flag"])
    if not fee_schedule_result["within_allowed_amount"]:
        failed_rules.append("fee_schedule")
        risk_flags.append("ABOVE_ALLOWABLE")
    if duplicate_result["is_duplicate"]:
        failed_rules.append("duplicate_check")
        risk_flags.append("POTENTIAL_DUPLICATE")
    if not eligibility_rule_result["passed"]:
        failed_rules.append("eligibility")
        if eligibility_result.get("risk_flag"):
            risk_flags.append(str(eligibility_result["risk_flag"]))
    if not provider_rule_result["passed"]:
        failed_rules.append("provider")
        if provider_result.get("risk_flag"):
            risk_flags.append(str(provider_result["risk_flag"]))

    evidence_reference_ids = list(state.get("evidence_reference_ids", []))
    evidence_reference_ids.extend(
        [
            _make_reference_id("FEE_SCHEDULE", f"{procedure_code}:{network_status}"),
            _make_reference_id("PRIOR_AUTH_RULE", claim_id),
            _make_reference_id(
                "DUPLICATE_CHECK",
                f"{member_id}:{provider_id}:{procedure_code}:{date_of_service}",
            ),
            _make_reference_id("CLAIM_DATA", claim_id),
            _make_reference_id("MEMBER_DATA", str(member.get("member_id") or member_id)),
            _make_reference_id("PROVIDER_DATA", str(provider.get("provider_id") or provider_id)),
        ]
    )
    evidence_reference_ids = list(dict.fromkeys(evidence_reference_ids))

    rule_results = {
        "required_fields": required_fields_result,
        "prior_authorization": prior_authorization_result,
        "fee_schedule": fee_schedule_result,
        "duplicate_check": duplicate_result,
        "eligibility": eligibility_rule_result,
        "provider": provider_rule_result,
        "failed_rules": failed_rules,
        "risk_flags": list(dict.fromkeys(risk_flags)),
    }

    summary = (
        "Deterministic rule checks completed without blocking issues."
        if not failed_rules
        else f"Deterministic rule checks found {len(failed_rules)} flagged area(s)."
    )

    trace_item = make_node_trace(
        node_name="Rule Check Agent",
        node_type=NodeType.RULE_CHECK.value,
        status=NodeStatus.COMPLETED.value,
        summary=summary,
        input_snapshot={
            "claim_id": claim_id,
            "procedure_code": procedure_code,
            "billed_amount": str(billed_amount),
            "network_status": network_status,
        },
        output_snapshot=rule_results,
        evidence_used=evidence_reference_ids,
        rule_results=rule_results,
        score=float(max(0.0, 1 - (0.12 * len(failed_rules)))),
        score_breakdown={
            "failed_rule_count": len(failed_rules),
            "risk_flag_count": len(rule_results["risk_flags"]),
        },
        scoring_method="DETERMINISTIC_RULES",
    )
    trace_state = append_trace(
        {"workflow_trace": [], "current_node": None},
        node_name="Rule Check Agent",
        status=trace_item["status"],
        summary=summary,
        details=trace_item,
    )
    audit_state = append_audit_event(
        {"audit_events": []},
        event_type="RULE_CHECK_COMPLETED",
        payload={
            "claim_id": claim_id,
            "failed_rules": failed_rules,
            "risk_flags": rule_results["risk_flags"],
            "evidence_reference_ids": evidence_reference_ids,
        },
    )

    requires_human_review = (
        state.get("requires_human_review", False)
        or bool(rule_results["risk_flags"])
    )
    next_action = state.get("next_action")
    if requires_human_review and next_action is None:
        next_action = "HUMAN_REVIEW_REQUIRED"

    return {
        "rule_results": rule_results,
        "evidence_reference_ids": evidence_reference_ids,
        "current_node": "Rule Check Agent",
        "requires_human_review": requires_human_review,
        "next_action": next_action,
        "workflow_trace": trace_state["workflow_trace"],
        "audit_events": audit_state["audit_events"],
    }


def _evaluate_prior_authorization(claim_id: str, claim: dict) -> dict:
    prior_auth_required = bool(claim.get("prior_auth_required", False))
    if not prior_auth_required:
        return {
            "required": False,
            "authorization_record_exists": True,
            "passed": True,
            "failed_reasons": [],
            "risk_flag": "NONE",
        }

    return {
        "required": True,
        "authorization_record_exists": False,
        "passed": False,
        "failed_reasons": [
            "prior_authorization_required_but_no_authorization_record_found"
        ],
        "risk_flag": "PRIOR_AUTH_MISSING",
        "claim_id": claim_id,
    }


def _evaluate_fee_schedule(
    *,
    db: Session,
    procedure_code: str,
    billed_amount: Decimal,
    network_status: str,
) -> dict:
    allowed_amount = _lookup_allowed_amount(db, procedure_code)
    if allowed_amount is None:
        return {
            "allowed_amount": 0.0,
            "billed_amount": float(billed_amount),
            "within_allowed_amount": False,
            "excess_amount": float(billed_amount),
            "network_status": network_status,
            "fee_schedule_found": False,
        }

    within_allowed_amount = billed_amount <= allowed_amount
    excess_amount = billed_amount - allowed_amount if billed_amount > allowed_amount else Decimal("0.00")
    return {
        "allowed_amount": float(allowed_amount),
        "billed_amount": float(billed_amount),
        "within_allowed_amount": within_allowed_amount,
        "excess_amount": float(excess_amount),
        "network_status": network_status,
        "fee_schedule_found": True,
    }


def _evaluate_duplicate_claim(
    *,
    db: Session,
    claim_id: str,
    member_id: str,
    provider_id: str,
    procedure_code: str,
    date_of_service,
) -> dict:
    duplicate_claim = (
        db.query(Claim)
        .filter(
            Claim.claim_id != claim_id,
            Claim.member_id == member_id,
            Claim.provider_id == provider_id,
            Claim.procedure_code == procedure_code,
            Claim.date_of_service == date_of_service,
        )
        .first()
    )

    return {
        "is_duplicate": duplicate_claim is not None,
        "matched_claim_id": duplicate_claim.claim_id if duplicate_claim is not None else None,
        "failed_reasons": (
            ["matching_member_provider_procedure_service_date_found"]
            if duplicate_claim is not None
            else []
        ),
    }


def _lookup_allowed_amount(db: Session, procedure_code: str) -> Decimal | None:
    fee_schedule = (
        db.query(PolicyDocument)
        .filter(PolicyDocument.document_type == "fee_schedule")
        .order_by(PolicyDocument.version.desc())
        .first()
    )
    if fee_schedule is None:
        return None

    match = re.search(rf"{re.escape(procedure_code)}=\$(\d+(?:\.\d{{2}})?)", fee_schedule.content)
    if match is None:
        return None
    return Decimal(match.group(1))


def _make_reference_id(reference_type: str, raw_value: str) -> str:
    digest = hashlib.sha1(f"{reference_type}:{raw_value}".encode("utf-8")).hexdigest()[:12]
    return f"EVR-{digest.upper()}"
