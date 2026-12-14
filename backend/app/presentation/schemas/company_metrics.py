"""Company metrics schemas (ADR-0032). No field carries or counts a
user, or points at an application."""

from pydantic import Field

from app.lib.types import SnowflakeID
from app.presentation.schemas import BaseSchema


class StageRateOut(BaseSchema):
    stage_type: str
    name_en: str
    name_pt_br: str
    rate: float = Field(ge=0, le=1)


class RoleCountOut(BaseSchema):
    name: str
    applications: int


class TopCompanyOut(BaseSchema):
    id: SnowflakeID
    name: str
    applications: int
    score: int = Field(ge=0, le=100)
    average_score: int = Field(ge=0, le=100)


class CompanyMetricsBelowFloor(BaseSchema):
    enough_data: bool = False
    min_users: int


class CompanyMetricsOut(BaseSchema):
    enough_data: bool = True
    min_users: int
    response_rate: float = Field(ge=0, le=1)
    median_days_to_reply: float | None = Field(
        description='null when fewer than min_users users got a reply.'
    )
    stages: list[StageRateOut]
    offer_rate: float = Field(ge=0, le=1)
    applications: int
    score: int = Field(
        ge=0, le=100, description='The Applika score (lib/company_score).'
    )
    average_score: int = Field(ge=0, le=100)
    top_roles: list[RoleCountOut] = Field(
        description='The three titles with most applications.'
    )
