from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.schemas.common import ORMBaseModel


class PolicyDocumentBase(ORMBaseModel):
    title: str = Field(..., examples=["Plan Gold Coverage Rules"])
    document_type: str = Field(..., examples=["benefit_policy"])
    content: str
    version: str = Field(..., examples=["2026.1"])


class PolicyDocumentCreate(PolicyDocumentBase):
    pass


class PolicyDocumentUpdate(ORMBaseModel):
    title: Optional[str] = None
    document_type: Optional[str] = None
    content: Optional[str] = None
    version: Optional[str] = None


class PolicyDocumentResponse(PolicyDocumentBase):
    id: int
