from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.agents.state import ClaimAdjudicationState
from app.models.claim import Claim
from app.models.policy_document import PolicyDocument
from app.schemas.workflow import RuleResult, WorkflowNodeResult


class RuleCheckAgent:
    def run(self, state: ClaimAdjudicationState, db: Session) -> WorkflowNodeResult:
        results: list[RuleResult] = []

        if state.claim.prior_auth_required:
            results.append(
                RuleResult(
                    rule_name="prior_authorization",
                    passed=False,
                    severity="warning",
                    message="Claim requires prior authorization and should be reviewed for authorization evidence.",
                    details={"claim_id": state.claim.claim_id},
                )
            )
        else:
            results.append(
                RuleResult(
                    rule_name="prior_authorization",
                    passed=True,
                    severity="info",
                    message="Claim does not require prior authorization.",
                    details={"claim_id": state.claim.claim_id},
                )
            )

        allowed_amount = self._lookup_allowed_amount(db, state.claim.procedure_code)
        if allowed_amount is not None:
            within_allowable = state.claim.billed_amount <= allowed_amount
            results.append(
                RuleResult(
                    rule_name="fee_schedule_check",
                    passed=within_allowable,
                    severity="warning" if not within_allowable else "info",
                    message=(
                        "Billed amount is within the mock fee schedule."
                        if within_allowable
                        else "Billed amount exceeds the mock fee schedule allowable amount."
                    ),
                    details={
                        "billed_amount": str(state.claim.billed_amount),
                        "allowed_amount": str(allowed_amount),
                    },
                )
            )
        else:
            results.append(
                RuleResult(
                    rule_name="fee_schedule_check",
                    passed=False,
                    severity="warning",
                    message="No fee schedule entry was found for this procedure code.",
                    details={"procedure_code": state.claim.procedure_code},
                )
            )

        duplicate_claim = (
            db.query(Claim)
            .filter(
                Claim.claim_id != state.claim.claim_id,
                Claim.member_id == state.claim.member_id,
                Claim.provider_id == state.claim.provider_id,
                Claim.procedure_code == state.claim.procedure_code,
                Claim.date_of_service == state.claim.date_of_service,
            )
            .first()
        )
        results.append(
            RuleResult(
                rule_name="duplicate_claim_check",
                passed=duplicate_claim is None,
                severity="warning" if duplicate_claim else "info",
                message=(
                    "No duplicate-like claim was found."
                    if duplicate_claim is None
                    else "A duplicate-like claim with the same member, provider, procedure, and service date was found."
                ),
                details={"matched_claim_id": duplicate_claim.claim_id if duplicate_claim else None},
            )
        )

        state.rule_results.extend(results)
        return WorkflowNodeResult(
            name="Rule Check Agent",
            status="completed",
            summary="Prior auth, fee schedule, and duplicate-claim checks were evaluated.",
            details={
                "evaluated_rules": [result.rule_name for result in results],
                "failed_rules": [result.rule_name for result in results if not result.passed],
                "warning_rules": [
                    result.rule_name for result in results if result.severity == "warning"
                ],
            },
        )

    @staticmethod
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
