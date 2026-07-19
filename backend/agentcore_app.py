from __future__ import annotations

from collections import Counter
from time import perf_counter
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from app.db import SessionLocal, init_db
from app.langgraph.checkpointer import build_thread_id
from app.langgraph.graph import run_claim_adjudication_graph
from app.services.observability_service import (
    base_observability_metadata,
    default_generation_model_id,
    default_knowledge_base_id,
    emit_observability_event,
)
from app.services.langgraph_adjudication_service import (
    _derive_run_status,
    _get_claim_or_404,
    _normalize_support_packet_state,
    _persist_graph_outputs,
    _sanitize_state,
)

try:  # pragma: no cover - optional dependency
    from bedrock_agentcore.runtime import BedrockAgentCoreApp as _RuntimeApp
except Exception:  # pragma: no cover - optional dependency
    try:
        from bedrock_agentcore import BedrockAgentCoreApp as _RuntimeApp
    except Exception:  # pragma: no cover - optional dependency
        _RuntimeApp = None


class LocalBedrockAgentCoreApp:
    """Local fallback so invoke() remains testable without AgentCore libraries."""

    def __init__(self) -> None:
        self.name = "claimwise-agentcore-local"
        self.handler = None

    def register_handler(self, func):
        self.handler = func
        return func

    def __call__(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.handler is None:
            raise RuntimeError("No AgentCore handler is registered.")
        return self.handler(payload)


def _create_agentcore_app():
    if _RuntimeApp is not None:  # pragma: no cover - depends on optional package
        try:
            return _RuntimeApp()
        except Exception:
            pass
    return LocalBedrockAgentCoreApp()


app = _create_agentcore_app()


def invoke(payload: dict[str, Any]) -> dict[str, Any]:
    run_started_at = perf_counter()
    safe_payload = payload if isinstance(payload, dict) else {}
    claim_id = str(safe_payload.get("claim_id") or "").strip()
    mode = str(safe_payload.get("mode") or "adjudicate").strip().lower()
    debug = bool(safe_payload.get("debug", False))
    invocation_id = str(safe_payload.get("invocation_id") or "").strip() or None

    if not claim_id:
        return _failure_response(
            claim_id=None,
            run_id=None,
            thread_id=None,
            error="claim_id is required.",
        )
    if mode != "adjudicate":
        return _failure_response(
            claim_id=claim_id,
            run_id=None,
            thread_id=None,
            error=f"Unsupported mode '{mode}'. Only 'adjudicate' is supported.",
        )

    run_id = str(safe_payload.get("run_id") or uuid4())
    thread_id = build_thread_id(claim_id, run_id)
    emit_observability_event(
        "RUN_STARTED",
        base_observability_metadata(
            claim_id=claim_id,
            run_id=run_id,
            thread_id=thread_id,
            invocation_id=invocation_id,
            model_id=default_generation_model_id(),
            knowledge_base_id=default_knowledge_base_id(),
            extra={"mode": mode},
        ),
    )

    init_db()
    db = SessionLocal()
    try:
        claim = _get_claim_or_404(db, claim_id)
        graph_state = run_claim_adjudication_graph(
            claim_id,
            run_id=run_id,
            thread_id=thread_id,
            invocation_id=invocation_id,
        )
        graph_state = _normalize_support_packet_state(graph_state)
        status = _derive_run_status(graph_state)

        _persist_graph_outputs(
            db=db,
            claim=claim,
            run_id=run_id,
            thread_id=thread_id,
            graph_state=graph_state,
            status=status,
        )

        response = _build_success_response(
            claim_id=claim_id,
            run_id=run_id,
            thread_id=thread_id,
            status=status,
            graph_state=graph_state,
            debug=debug,
        )
        emit_observability_event(
            "RUN_COMPLETED",
            base_observability_metadata(
                claim_id=claim_id,
                run_id=run_id,
                thread_id=thread_id,
                invocation_id=invocation_id,
                model_id=default_generation_model_id(),
                knowledge_base_id=default_knowledge_base_id(),
                total_latency_ms=int(round((perf_counter() - run_started_at) * 1000)),
                fallback_used=bool(
                    (graph_state.get("judge_evaluation") or {}).get("fallback_used")
                    or (graph_state.get("retrieval_trace") or [{}])[-1].get("fallback_used")
                    if graph_state.get("retrieval_trace")
                    else False
                ),
                human_review_required=bool(graph_state.get("requires_human_review", False)),
                extra={
                    "status": status,
                    "recommendation": response.get("recommendation"),
                },
            ),
        )
        return response
    except HTTPException as exc:
        emit_observability_event(
            "RUN_FAILED",
            base_observability_metadata(
                claim_id=claim_id,
                run_id=run_id,
                thread_id=thread_id,
                invocation_id=invocation_id,
                model_id=default_generation_model_id(),
                knowledge_base_id=default_knowledge_base_id(),
                total_latency_ms=int(round((perf_counter() - run_started_at) * 1000)),
                error_count=1,
                human_review_required=True,
                extra={"error": str(exc.detail)},
            ),
        )
        return _failure_response(
            claim_id=claim_id,
            run_id=run_id,
            thread_id=thread_id,
            error=str(exc.detail),
        )
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        emit_observability_event(
            "RUN_FAILED",
            base_observability_metadata(
                claim_id=claim_id,
                run_id=run_id,
                thread_id=thread_id,
                invocation_id=invocation_id,
                model_id=default_generation_model_id(),
                knowledge_base_id=default_knowledge_base_id(),
                total_latency_ms=int(round((perf_counter() - run_started_at) * 1000)),
                error_count=1,
                human_review_required=True,
                extra={"error": f"LangGraph adjudication failed: {exc}"},
            ),
        )
        return _failure_response(
            claim_id=claim_id,
            run_id=run_id,
            thread_id=thread_id,
            error=f"LangGraph adjudication failed: {exc}",
        )
    finally:
        db.close()


def _build_success_response(
    *,
    claim_id: str,
    run_id: str,
    thread_id: str,
    status: str,
    graph_state: dict[str, Any],
    debug: bool,
) -> dict[str, Any]:
    decision = graph_state.get("adjudication_decision") or {}
    readiness_score = graph_state.get("readiness_score") or {}
    judge_evaluation = graph_state.get("judge_evaluation") or {}
    routing_decision = graph_state.get("routing_decision") or {}

    response = {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "status": status,
        "recommendation": decision.get("recommendation"),
        "readiness_score": readiness_score,
        "judge_evaluation": judge_evaluation,
        "routing_decision": routing_decision,
        "requires_human_review": bool(graph_state.get("requires_human_review", False)),
        "top_evidence": _summarize_top_evidence(graph_state),
        "workflow_trace_summary": _summarize_trace(graph_state),
        "audit_summary": _summarize_audit(graph_state),
    }
    if debug:
        response["debug_state"] = _sanitize_state(graph_state)
    return response


def _failure_response(
    *,
    claim_id: str | None,
    run_id: str | None,
    thread_id: str | None,
    error: str,
) -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "status": "FAILED",
        "recommendation": None,
        "readiness_score": {},
        "judge_evaluation": {},
        "routing_decision": {},
        "requires_human_review": True,
        "top_evidence": [],
        "workflow_trace_summary": [],
        "audit_summary": {
            "total_events": 0,
            "event_type_counts": {},
            "error": error,
        },
        "error": error,
    }


def _summarize_top_evidence(graph_state: dict[str, Any]) -> list[dict[str, Any]]:
    evidence = list(graph_state.get("policy_evidence", []))
    top_evidence: list[dict[str, Any]] = []
    for item in evidence[:5]:
        excerpt = str(item.get("excerpt") or "")
        top_evidence.append(
            {
                "source_title": item.get("source_title"),
                "source_section": item.get("source_section"),
                "excerpt_preview": excerpt[:220] + ("..." if len(excerpt) > 220 else ""),
                "supports_field": item.get("supports_field"),
                "final_relevance_score": item.get("final_relevance_score"),
                "evidence_strength": item.get("evidence_strength"),
            }
        )
    return top_evidence


def _summarize_trace(graph_state: dict[str, Any]) -> list[dict[str, Any]]:
    trace = list(graph_state.get("workflow_trace", []))
    return [
        {
            "node": item.get("node"),
            "status": item.get("status"),
            "summary": item.get("summary"),
            "timestamp": item.get("timestamp"),
        }
        for item in trace
    ]


def _summarize_audit(graph_state: dict[str, Any]) -> dict[str, Any]:
    audit_events = list(graph_state.get("audit_events", []))
    counts = Counter(
        str(item.get("event_type") or "UNKNOWN")
        for item in audit_events
    )
    return {
        "total_events": len(audit_events),
        "event_type_counts": dict(counts),
        "latest_event_types": list(counts.keys())[:5],
    }


if isinstance(app, LocalBedrockAgentCoreApp):
    app.register_handler(invoke)
else:  # pragma: no cover - best-effort runtime integration for optional package
    for attr in ("register_handler", "handler", "set_handler"):
        target = getattr(app, attr, None)
        if callable(target):
            try:
                target(invoke)
                break
            except TypeError:
                continue
    else:
        try:
            setattr(app, "invoke", invoke)
        except Exception:
            pass
