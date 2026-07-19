from app.agents.state import ClaimAdjudicationState
from app.schemas.workflow import RuleResult, WorkflowNodeResult


class EligibilityAgent:
    def run(self, state: ClaimAdjudicationState) -> WorkflowNodeResult:
        if state.member is None:
            state.rule_results.append(
                RuleResult(
                    rule_name="member_exists",
                    passed=False,
                    severity="error",
                    message="Member record was not found for the claim.",
                    details={"member_id": state.claim.member_id},
                )
            )
            state.next_action = "REQUEST_INFO"
            return WorkflowNodeResult(
                name="Eligibility Agent",
                status="failed",
                summary="Member record was not found.",
                details={"member_id": state.claim.member_id},
            )

        active_for_date = (
            state.member.coverage_start <= state.claim.date_of_service <= state.member.coverage_end
        )
        state.rule_results.extend(
            [
                RuleResult(
                    rule_name="member_active",
                    passed=state.member.is_active,
                    severity="error" if not state.member.is_active else "info",
                    message=(
                        "Member is active."
                        if state.member.is_active
                        else "Member is inactive and not eligible for coverage."
                    ),
                    details={"member_id": state.member.member_id},
                ),
                RuleResult(
                    rule_name="date_of_service_covered",
                    passed=active_for_date,
                    severity="error" if not active_for_date else "info",
                    message=(
                        "Date of service is within the member coverage period."
                        if active_for_date
                        else "Date of service falls outside the member coverage period."
                    ),
                    details={
                        "coverage_start": state.member.coverage_start.isoformat(),
                        "coverage_end": state.member.coverage_end.isoformat(),
                    },
                ),
            ]
        )

        if not state.member.is_active or not active_for_date:
            return WorkflowNodeResult(
                name="Eligibility Agent",
                status="completed",
                summary="Eligibility checks found coverage issues that may lead to denial.",
                details={
                    "member_active": state.member.is_active,
                    "coverage_window_valid": active_for_date,
                    "coverage_start": state.member.coverage_start.isoformat(),
                    "coverage_end": state.member.coverage_end.isoformat(),
                },
            )

        return WorkflowNodeResult(
            name="Eligibility Agent",
            status="completed",
            summary="Member eligibility checks passed.",
            details={
                "member_active": state.member.is_active,
                "coverage_window_valid": active_for_date,
            },
        )
