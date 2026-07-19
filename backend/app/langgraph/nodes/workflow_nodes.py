from __future__ import annotations

from typing import Callable

from sqlalchemy.orm import Session

from app.agents.adjudication_agent import AdjudicationAgent
from app.agents.audit_logger import AuditLogger
from app.agents.eligibility_agent import EligibilityAgent
from app.agents.human_review_router import HumanReviewRouter
from app.agents.intake_agent import ClaimIntakeAgent
from app.agents.llm_judge_agent import LLMJudgeAgent
from app.agents.policy_retrieval_agent import PolicyRetrievalAgent
from app.agents.provider_network_agent import ProviderNetworkAgent
from app.agents.rule_check_agent import RuleCheckAgent
from app.agents.state import ClaimAdjudicationState
from app.langgraph.state import ClaimWorkflowState, deserialize_graph_state, serialize_runtime_state
from app.schemas.workflow import WorkflowNodeResult


class WorkflowNodeExecutor:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit_logger = AuditLogger()
        self.intake_agent = ClaimIntakeAgent()
        self.eligibility_agent = EligibilityAgent()
        self.provider_network_agent = ProviderNetworkAgent()
        self.policy_retrieval_agent = PolicyRetrievalAgent()
        self.rule_check_agent = RuleCheckAgent()
        self.adjudication_agent = AdjudicationAgent()
        self.judge_agent = LLMJudgeAgent()
        self.review_router = HumanReviewRouter()

    def claim_intake(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(graph_state, lambda state: self.intake_agent.run(state))

    def eligibility(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(graph_state, lambda state: self.eligibility_agent.run(state))

    def provider_network(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(
            graph_state,
            lambda state: self.provider_network_agent.run(state),
        )

    def policy_retrieval(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(
            graph_state,
            lambda state: self.policy_retrieval_agent.run(state, self.db),
        )

    def rule_check(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(
            graph_state,
            lambda state: self.rule_check_agent.run(state, self.db),
        )

    def adjudication(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(graph_state, lambda state: self.adjudication_agent.run(state))

    def judge(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(graph_state, lambda state: self.judge_agent.run(state))

    def human_router(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        return self._run_audited_node(graph_state, lambda state: self.review_router.run(state))

    def audit_logger_node(self, graph_state: ClaimWorkflowState) -> ClaimWorkflowState:
        runtime_state = deserialize_graph_state(graph_state)
        self.audit_logger.append_audit_logger_trace(runtime_state)
        return serialize_runtime_state(runtime_state)

    def _run_audited_node(
        self,
        graph_state: ClaimWorkflowState,
        node_runner: Callable[[ClaimAdjudicationState], WorkflowNodeResult],
    ) -> ClaimWorkflowState:
        runtime_state = deserialize_graph_state(graph_state)
        node_result = node_runner(runtime_state)
        runtime_state.node_results.append(node_result)
        audit_event = self.audit_logger.log(
            runtime_state,
            self.db,
            node_result,
            payload={
                "claim_id": runtime_state.claim.claim_id,
                "next_action": runtime_state.next_action,
                "rule_results_count": len(runtime_state.rule_results),
                "evidence_count": len(runtime_state.retrieved_policy_evidence),
                "details": node_result.details,
            },
        )
        self.audit_logger.append_trace(runtime_state, node_result, audit_event)
        return serialize_runtime_state(runtime_state)
