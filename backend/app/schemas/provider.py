from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.models.enums import NetworkStatus
from app.schemas.common import ORMBaseModel


class ProviderBase(ORMBaseModel):
    provider_id: str = Field(..., examples=["PRV-4455"])
    name: str = Field(..., examples=["North Ridge Clinic"])
    network_status: NetworkStatus


class ProviderCreate(ProviderBase):
    pass


class ProviderUpdate(ORMBaseModel):
    name: Optional[str] = None
    network_status: Optional[NetworkStatus] = None


class ProviderResponse(ProviderBase):
    id: int
