from app.agents.state import ClaimAdjudicationState
from app.schemas.workflow import RuleResult, WorkflowNodeResult


class ClaimIntakeAgent:
    REQUIRED_FIELDS = (
        "claim_id",
        "member_id",
        "provider_id",
        "procedure_code",
        "diagnosis_code",
        "billed_amount",
        "date_of_service",
        "place_of_service",
    )

    def run(self, state: ClaimAdjudicationState) -> WorkflowNodeResult:
        missing_fields = [
            field_name
            for field_name in self.REQUIRED_FIELDS
            if not getattr(state.claim, field_name)
        ]

        if missing_fields:
            state.rule_results.append(
                RuleResult(
                    rule_name="required_fields",
                    passed=False,
                    severity="error",
                    message="Claim is missing one or more required fields.",
                    details={"missing_fields": missing_fields},
                )
            )
            state.next_action = "REQUEST_INFO"
            return WorkflowNodeResult(
                name="Claim Intake Agent",
                status="failed",
                summary=f"Missing required fields: {', '.join(missing_fields)}.",
                details={"missing_fields": missing_fields},
            )

        state.rule_results.append(
            RuleResult(
                rule_name="required_fields",
                passed=True,
                severity="info",
                message="All required claim fields are present.",
                details={"checked_fields": list(self.REQUIRED_FIELDS)},
            )
        )
        return WorkflowNodeResult(
            name="Claim Intake Agent",
            status="completed",
            summary="Claim contains the fields required to continue adjudication.",
            details={"checked_fields": list(self.REQUIRED_FIELDS)},
        )
