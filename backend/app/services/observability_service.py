from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Optional

from app.core.bedrock_config import bedrock_settings
from app.core.config import settings

LOGGER = logging.getLogger("claimwise.observability")


def start_timer() -> float:
    return perf_counter()


def elapsed_ms(start_time: float) -> int:
    return int(round((perf_counter() - start_time) * 1000))


def base_observability_metadata(
    *,
    claim_id: Optional[str] = None,
    run_id: Optional[str] = None,
    thread_id: Optional[str] = None,
    invocation_id: Optional[str] = None,
    model_id: Optional[str] = None,
    knowledge_base_id: Optional[str] = None,
    retrieval_latency_ms: Optional[int] = None,
    model_latency_ms: Optional[int] = None,
    tool_latency_ms: Optional[int] = None,
    total_latency_ms: Optional[int] = None,
    error_count: int = 0,
    fallback_used: Optional[bool] = None,
    human_review_required: Optional[bool] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "runtime_environment": settings.app_env,
        "claim_id": claim_id,
        "run_id": run_id,
        "thread_id": thread_id,
        "invocation_id": invocation_id,
        "model_id": model_id,
        "knowledge_base_id": knowledge_base_id,
        "retrieval_latency_ms": retrieval_latency_ms,
        "model_latency_ms": model_latency_ms,
        "tool_latency_ms": tool_latency_ms,
        "total_latency_ms": total_latency_ms,
        "error_count": error_count,
        "fallback_used": fallback_used,
        "human_review_required": human_review_required,
    }
    if extra:
        payload.update(_sanitize_mapping(extra))
    return payload


def metadata_from_state(
    state: dict[str, Any],
    *,
    model_id: Optional[str] = None,
    knowledge_base_id: Optional[str] = None,
    retrieval_latency_ms: Optional[int] = None,
    model_latency_ms: Optional[int] = None,
    tool_latency_ms: Optional[int] = None,
    total_latency_ms: Optional[int] = None,
    error_count: int = 0,
    fallback_used: Optional[bool] = None,
    human_review_required: Optional[bool] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return base_observability_metadata(
        claim_id=state.get("claim_id"),
        run_id=state.get("run_id"),
        thread_id=state.get("thread_id"),
        invocation_id=state.get("invocation_id"),
        model_id=model_id,
        knowledge_base_id=knowledge_base_id,
        retrieval_latency_ms=retrieval_latency_ms,
        model_latency_ms=model_latency_ms,
        tool_latency_ms=tool_latency_ms,
        total_latency_ms=total_latency_ms,
        error_count=error_count,
        fallback_used=fallback_used,
        human_review_required=human_review_required,
        extra=extra,
    )


def emit_observability_event(
    event_type: str,
    metadata: dict[str, Any],
    *,
    level: int = logging.INFO,
) -> None:
    payload = {"event_type": event_type, **_sanitize_mapping(metadata)}
    LOGGER.log(level, json.dumps(payload, default=str, separators=(",", ":")))


def default_knowledge_base_id() -> Optional[str]:
    return bedrock_settings.bedrock_knowledge_base_id


def default_generation_model_id() -> Optional[str]:
    return bedrock_settings.bedrock_generation_model_id


def _sanitize_mapping(value: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, item in value.items():
        lowered = key.lower()
        if any(token in lowered for token in ("secret", "password", "token", "api_key", "access_key")):
            continue
        sanitized[key] = _sanitize_value(item)
    return sanitized


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return _sanitize_mapping(value)
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value[:25]]
    if isinstance(value, tuple):
        return [_sanitize_value(item) for item in value[:25]]
    if isinstance(value, str):
        return value[:500]
    return value
