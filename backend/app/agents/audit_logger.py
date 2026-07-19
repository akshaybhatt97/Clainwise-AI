from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.agents.state import ClaimAdjudicationState
from app.models.audit_log import AuditLog
from app.schemas.workflow import AuditEvent, WorkflowTraceEntry, WorkflowNodeResult


class AuditLogger:
    def log(
        self,
        state: ClaimAdjudicationState,
        db: Session,
        node_result: WorkflowNodeResult,
        payload: dict | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            node_name=node_result.name,
            status=node_result.status,
            message=node_result.summary,
            payload=payload or {},
            created_at=datetime.now(timezone.utc),
        )
        state.audit_events.append(event)
        db.add(
            AuditLog(
                claim_id=state.claim.claim_id,
                event_type=node_result.name,
                event_payload=event.model_dump(mode="json"),
            )
        )
        return event

    def append_trace(
        self,
        state: ClaimAdjudicationState,
        node_result: WorkflowNodeResult,
        event: AuditEvent,
    ) -> None:
        state.workflow_trace.append(
            WorkflowTraceEntry(
                node=node_result.name,
                status=node_result.status,
                summary=node_result.summary,
                details=node_result.details,
                timestamp=event.created_at,
            )
        )

    def append_audit_logger_trace(self, state: ClaimAdjudicationState) -> None:
        state.workflow_trace.append(
            WorkflowTraceEntry(
                node="Audit Logger",
                status="completed",
                summary="Persisted node-level audit events for the adjudication workflow.",
                details={
                    "events_recorded": len(state.audit_events),
                    "audited_nodes": [event.node_name for event in state.audit_events],
                },
                timestamp=datetime.now(timezone.utc),
            )
        )
