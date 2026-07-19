from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.schemas.common import DateType, ORMBaseModel


class MemberBase(ORMBaseModel):
    member_id: str = Field(..., examples=["MBR-1001"])
    full_name: str = Field(..., examples=["Jamie Carter"])
    plan_id: str = Field(..., examples=["PLAN-GOLD-01"])
    coverage_start: DateType
    coverage_end: DateType
    is_active: bool = True


class MemberCreate(MemberBase):
    pass


class MemberUpdate(ORMBaseModel):
    full_name: Optional[str] = None
    plan_id: Optional[str] = None
    coverage_start: Optional[DateType] = None
    coverage_end: Optional[DateType] = None
    is_active: Optional[bool] = None


class MemberResponse(MemberBase):
    id: int
