"""Platform insights schemas (ADR-0029, R-031..R-035)."""

from pydantic import Field

from app.lib.types import SnowflakeID
from app.presentation.schemas import BaseSchema


class ReplyRateOut(BaseSchema):
    applications: int
    replied: int
    rate: float = Field(ge=0, le=1, description='replied / applications.')
    users: int | None = Field(
        default=None, description="Everyone's rate: the users behind it."
    )


class PlatformInsightOut(BaseSchema):
    platform_id: SnowflakeID
    name: str
    is_public: bool
    everyone: ReplyRateOut | None = Field(
        description='null below 20 applications from 5 different users.'
    )
    you: ReplyRateOut | None = Field(
        description='null when the user never applied there.'
    )
