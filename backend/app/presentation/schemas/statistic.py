from datetime import date

from pydantic import BaseModel, Field

from app.core.enums import EventType
from app.lib.types import SnowflakeID
from app.presentation.schemas import BaseSchema


class ApplicationsStatistics(BaseSchema):
    total_applications: int
    success_rate: float = Field(
        deprecated=True,
        description='Offers over all applications, as a percentage. '
        'Replaced by conversion_rate.',
    )
    conversion_rate: float = Field(
        description='Applications with an initial screening interview over '
        'all applications, as a percentage, one decimal.',
    )
    offers: int
    denials: int
    active: int


class StepConversionRate(BaseModel):
    """One stage (R-023): an interview type (its managed key, in the
    admins' order, ADR-0029), offer or denied."""

    event_type: EventType
    interview_type: str | None = None
    total_applications: int
    conversion_rate: float


class AvarageDaysSteps(BaseModel):
    """One stage (R-023): an interview type (its managed key, in the
    admins' order, ADR-0029), offer or denied."""

    event_type: EventType
    interview_type: str | None = None
    average_days: float


class PlarformApplications(BaseModel):
    id: SnowflakeID
    name: str
    total_applications: int


class ModeApplications(BaseModel):
    passive: int
    active: int


class ApplicationsTrend(BaseModel):
    application_date: date
    total_applications: int
