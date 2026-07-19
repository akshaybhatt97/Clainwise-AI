from __future__ import annotations

from uuid import uuid4

try:
    from langgraph.graph import END, START, StateGraph
except Exception:  # pragma: no cover - package may be unavailable on Python 3.9
    END = START = StateGraph = None

from app.langgraph.checkpointer import build_thread_id, get_checkpointer, get_graph_config
from app.langgraph.nodes.adjudication import adjudication_node
from app.langgraph.nodes.audit_logger import audit_logger_node
from app.langgraph.nodes.claim_intake import claim_intake_node
from app.langgraph.nodes.eligibility import eligibility_node
from app.langgraph.nodes.human_review_interrupt import human_review_interrupt_node
from app.langgraph.nodes.human_review_router import human_review_router_node
from app.langgraph.nodes.judge import judge_node
from app.langgraph.nodes.policy_guardrail import policy_guardrail_node
from app.langgraph.nodes.policy_retrieval import policy_retrieval_node
from app.langgraph.nodes.provider_network import provider_network_node
from app.langgraph.nodes.rule_check import rule_check_node
from app.langgraph.nodes.scoring import readiness_scoring_node
from app.langgraph.state import ClaimAdjudicationGraphState, create_initial_state
from app.langgraph.types import (
    ADJUDICATION_NODE,
    AUDIT_LOGGER_NODE,
    CLAIM_INTAKE_NODE,
    ELIGIBILITY_NODE,
    HUMAN_REVIEW_INTERRUPT_NODE,
    HUMAN_ROUTER_NODE,
    JUDGE_NODE,
    POLICY_GUARDRAIL_NODE,
    POLICY_RETRIEVAL_NODE,
    PROVIDER_NETWORK_NODE,
    RULE_CHECK_NODE,
    SCORING_NODE,
)


def route_after_intake(state: ClaimAdjudicationGraphState) -> str:
    intake_result = state.get("intake_result") or {}
    if not intake_result.get("can_continue", False):
        routing_decision = dict(state.get("routing_decision") or {})
        reasons = list(routing_decision.get("reasons", []))
        reasons.append("intake_cannot_continue")
        routing_decision.update(
            {
                "route": ADJUDICATION_NODE,
                "reasons": list(dict.fromkeys(reasons)),
            }
        )
        state["routing_decision"] = routing_decision
        return ADJUDICATION_NODE

    routing_decision = dict(state.get("routing_decision") or {})
    reasons = list(routing_decision.get("reasons", []))
    reasons.append("intake_continue_to_eligibility")
    routing_decision.update(
        {
            "route": ELIGIBILITY_NODE,
            "reasons": list(dict.fromkeys(reasons)),
        }
    )
    state["routing_decision"] = routing_decision
    return ELIGIBILITY_NODE


def route_after_human_review_router(state: ClaimAdjudicationGraphState) -> str:
    routing_decision = dict(state.get("routing_decision") or {})
    reasons = list(routing_decision.get("reasons", []))
    if state.get("requires_human_review", False):
        reasons.append("human_review_required")
        routing_decision.update(
            {
                "route": HUMAN_REVIEW_INTERRUPT_NODE,
                "reasons": list(dict.fromkeys(reasons)),
            }
        )
        state["routing_decision"] = routing_decision
        return HUMAN_REVIEW_INTERRUPT_NODE

    reasons.append("auto_ready")
    routing_decision.update(
        {
            "route": AUDIT_LOGGER_NODE,
            "reasons": list(dict.fromkeys(reasons)),
        }
    )
    state["routing_decision"] = routing_decision
    return AUDIT_LOGGER_NODE


def build_claim_adjudication_graph():
    if StateGraph is None:
        return None

    graph_builder = StateGraph(ClaimAdjudicationGraphState)
    graph_builder.add_node(CLAIM_INTAKE_NODE, claim_intake_node)
    graph_builder.add_node(ELIGIBILITY_NODE, eligibility_node)
    graph_builder.add_node(PROVIDER_NETWORK_NODE, provider_network_node)
    graph_builder.add_node(POLICY_RETRIEVAL_NODE, policy_retrieval_node)
    graph_builder.add_node(RULE_CHECK_NODE, rule_check_node)
    graph_builder.add_node(ADJUDICATION_NODE, adjudication_node)
    graph_builder.add_node(SCORING_NODE, readiness_scoring_node)
    graph_builder.add_node(JUDGE_NODE, judge_node)
    graph_builder.add_node(POLICY_GUARDRAIL_NODE, policy_guardrail_node)
    graph_builder.add_node(HUMAN_ROUTER_NODE, human_review_router_node)
    graph_builder.add_node(HUMAN_REVIEW_INTERRUPT_NODE, human_review_interrupt_node)
    graph_builder.add_node(AUDIT_LOGGER_NODE, audit_logger_node)

    graph_builder.add_edge(START, CLAIM_INTAKE_NODE)
    graph_builder.add_conditional_edges(
        CLAIM_INTAKE_NODE,
        route_after_intake,
        {
            ADJUDICATION_NODE: ADJUDICATION_NODE,
            ELIGIBILITY_NODE: ELIGIBILITY_NODE,
        },
    )
    graph_builder.add_edge(ELIGIBILITY_NODE, PROVIDER_NETWORK_NODE)
    graph_builder.add_edge(PROVIDER_NETWORK_NODE, POLICY_RETRIEVAL_NODE)
    graph_builder.add_edge(POLICY_RETRIEVAL_NODE, RULE_CHECK_NODE)
    graph_builder.add_edge(RULE_CHECK_NODE, ADJUDICATION_NODE)
    graph_builder.add_edge(ADJUDICATION_NODE, SCORING_NODE)
    graph_builder.add_edge(SCORING_NODE, JUDGE_NODE)
    graph_builder.add_edge(JUDGE_NODE, POLICY_GUARDRAIL_NODE)
    graph_builder.add_edge(POLICY_GUARDRAIL_NODE, HUMAN_ROUTER_NODE)
    graph_builder.add_conditional_edges(
        HUMAN_ROUTER_NODE,
        route_after_human_review_router,
        {
            HUMAN_REVIEW_INTERRUPT_NODE: HUMAN_REVIEW_INTERRUPT_NODE,
            AUDIT_LOGGER_NODE: AUDIT_LOGGER_NODE,
        },
    )
    graph_builder.add_edge(HUMAN_REVIEW_INTERRUPT_NODE, AUDIT_LOGGER_NODE)
    graph_builder.add_edge(AUDIT_LOGGER_NODE, END)

    checkpointer = get_checkpointer()
    if checkpointer is not None:
        return graph_builder.compile(checkpointer=checkpointer)
    return graph_builder.compile()


def run_claim_adjudication_graph(
    claim_id: str,
    *,
    run_id: str | None = None,
    thread_id: str | None = None,
    invocation_id: str | None = None,
    runtime_environment: str | None = None,
) -> ClaimAdjudicationGraphState:
    resolved_run_id = run_id or str(uuid4())
    resolved_thread_id = thread_id or build_thread_id(claim_id, resolved_run_id)
    initial_state = create_initial_state(
        claim_id=claim_id,
        run_id=resolved_run_id,
        thread_id=resolved_thread_id,
        invocation_id=invocation_id,
        runtime_environment=runtime_environment,
    )
    graph = build_claim_adjudication_graph()
    if graph is None:
        return _run_sequential_fallback(initial_state)
    return graph.invoke(initial_state, config=get_graph_config(resolved_thread_id))


def _run_sequential_fallback(
    initial_state: ClaimAdjudicationGraphState,
) -> ClaimAdjudicationGraphState:
    state = initial_state
    state = _merge_state(state, claim_intake_node(state))
    if route_after_intake(state) == ELIGIBILITY_NODE:
        state = _merge_state(state, eligibility_node(state))
        state = _merge_state(state, provider_network_node(state))
        state = _merge_state(state, policy_retrieval_node(state))
        state = _merge_state(state, rule_check_node(state))
    state = _merge_state(state, adjudication_node(state))
    state = _merge_state(state, readiness_scoring_node(state))
    state = _merge_state(state, judge_node(state))
    state = _merge_state(state, policy_guardrail_node(state))
    state = _merge_state(state, human_review_router_node(state))
    if route_after_human_review_router(state) == HUMAN_REVIEW_INTERRUPT_NODE:
        state = _merge_state(state, human_review_interrupt_node(state))
    state = _merge_state(state, audit_logger_node(state))
    return state


def _merge_state(
    current: ClaimAdjudicationGraphState,
    updates: ClaimAdjudicationGraphState | dict,
) -> ClaimAdjudicationGraphState:
    merged = dict(current)
    for key, value in updates.items():
        if key in {
            "workflow_trace",
            "audit_events",
            "errors",
            "policy_evidence",
            "evidence_candidates",
            "selected_evidence_candidate_ids",
            "evidence_reference_ids",
            "retrieval_trace",
            "node_results",
        }:
            merged.setdefault(key, [])
            merged[key] = list(merged[key]) + list(value)
        else:
            merged[key] = value
    return merged  # type: ignore[return-value]
