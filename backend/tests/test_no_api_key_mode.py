import unittest
from decimal import Decimal
import sys
import types

try:
    import pydantic_settings  # noqa: F401
except ImportError:
    stub = types.ModuleType("pydantic_settings")

    class BaseSettings:  # type: ignore[override]
        def __init__(self, **_: object) -> None:
            pass

    def SettingsConfigDict(**_: object) -> dict:
        return {}

    stub.BaseSettings = BaseSettings
    stub.SettingsConfigDict = SettingsConfigDict
    sys.modules["pydantic_settings"] = stub

from app.agents.adjudication_agent import AdjudicationAgent
from app.agents.llm_judge_agent import LLMJudgeAgent
from app.agents.state import ClaimAdjudicationState
from app.schemas.claim import ClaimResponse
from app.schemas.workflow import PolicyEvidenceSnippet, RuleResult
from app.services.llm_service import LLMService


def build_state() -> ClaimAdjudicationState:
    claim = ClaimResponse(
        id=1,
        claim_id="CLM-APPROVE-1001",
        member_id="MBR-1001",
        provider_id="PRV-2001",
        procedure_code="99213",
        diagnosis_code="J20.9",
        billed_amount=Decimal("125.00"),
        date_of_service="2026-07-01",
        place_of_service="Office",
        prior_auth_required=False,
        status="PENDING",
        created_at="2026-07-01T10:00:00Z",
        updated_at="2026-07-01T10:00:00Z",
    )
    state = ClaimAdjudicationState(claim=claim)
    state.retrieved_policy_evidence = [
        PolicyEvidenceSnippet(
            document_title="PPO Gold Preventive and Primary Care Coverage",
            document_type="policy",
            matched_on=["99213"],
            snippet="Routine office visits are covered when medically necessary.",
            relevance_score=0.92,
        )
    ]
    state.rule_results = [
        RuleResult(
            rule_name="required_fields",
            passed=True,
            severity="info",
            message="All required claim fields are present.",
            details={},
        ),
        RuleResult(
            rule_name="member_active",
            passed=True,
            severity="info",
            message="Member is active.",
            details={},
        ),
        RuleResult(
            rule_name="date_of_service_covered",
            passed=True,
            severity="info",
            message="Date of service is within coverage.",
            details={},
        ),
        RuleResult(
            rule_name="provider_network_status",
            passed=True,
            severity="info",
            message="Provider is in network.",
            details={},
        ),
        RuleResult(
            rule_name="fee_schedule_check",
            passed=True,
            severity="info",
            message="Billed amount is within the mock fee schedule.",
            details={"allowed_amount": "125.00"},
        ),
    ]
    return state


class NoApiKeyModeTests(unittest.TestCase):
    def test_llm_service_disabled_without_api_key(self) -> None:
        service = LLMService(api_key="")
        self.assertFalse(service.enabled)

    def test_adjudication_uses_deterministic_mode_without_api_key(self) -> None:
        state = build_state()
        agent = AdjudicationAgent(llm_service=LLMService(api_key=""))

        node_result = agent.run(state)

        self.assertEqual(state.adjudication_decision.recommendation.value, "APPROVE")
        self.assertFalse(node_result.details["llm_enabled"])

    def test_judge_uses_deterministic_mode_without_api_key(self) -> None:
        state = build_state()
        adjudication_agent = AdjudicationAgent(llm_service=LLMService(api_key=""))
        adjudication_agent.run(state)

        judge_agent = LLMJudgeAgent(llm_service=LLMService(api_key=""))
        node_result = judge_agent.run(state)

        self.assertEqual(state.judge_evaluation.verdict.value, "PASS_WITH_WARNING")
        self.assertFalse(node_result.details["llm_enabled"])


if __name__ == "__main__":
    unittest.main()
