from __future__ import annotations

from pydantic import Field

from app.schemas.common import DateTimeType, JSONValue, ORMBaseModel


class AuditLogBase(ORMBaseModel):
    claim_id: str
    event_type: str = Field(..., examples=["agent_decision_created"])
    event_payload: JSONValue = Field(default_factory=dict)


class AuditLogCreate(AuditLogBase):
    pass


class AuditLogResponse(AuditLogBase):
    id: int
    created_at: DateTimeType
