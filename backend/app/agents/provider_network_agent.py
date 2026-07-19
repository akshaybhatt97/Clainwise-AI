from app.models.enums import NetworkStatus
from app.agents.state import ClaimAdjudicationState
from app.schemas.workflow import RuleResult, WorkflowNodeResult


class ProviderNetworkAgent:
    def run(self, state: ClaimAdjudicationState) -> WorkflowNodeResult:
        if state.provider is None:
            state.rule_results.append(
                RuleResult(
                    rule_name="provider_exists",
                    passed=False,
                    severity="error",
                    message="Provider record was not found for the claim.",
                    details={"provider_id": state.claim.provider_id},
                )
            )
            state.next_action = "REQUEST_INFO"
            return WorkflowNodeResult(
                name="Provider Network Agent",
                status="failed",
                summary="Provider record was not found.",
                details={"provider_id": state.claim.provider_id},
            )

        out_of_network = state.provider.network_status == NetworkStatus.OUT_OF_NETWORK
        state.rule_results.append(
            RuleResult(
                rule_name="provider_network_status",
                passed=not out_of_network,
                severity="warning" if out_of_network else "info",
                message=(
                    "Provider is in network."
                    if not out_of_network
                    else "Provider is out of network and may require manual reimbursement review."
                ),
                details={
                    "provider_id": state.provider.provider_id,
                    "network_status": state.provider.network_status.value,
                },
            )
        )
        return WorkflowNodeResult(
            name="Provider Network Agent",
            status="completed",
            summary=(
                "Provider network check passed."
                if not out_of_network
                else "Provider is out of network and the claim was flagged."
            ),
            details={
                "provider_id": state.provider.provider_id,
                "network_status": state.provider.network_status.value,
                "flagged_out_of_network": out_of_network,
            },
        )
