"""Company metrics DTOs (ADR-0032)."""

from pydantic import BaseModel


class StageRateDTO(BaseModel):
    stage_type: str
    name_en: str
    name_pt_br: str
    rate: float


class RoleCountDTO(BaseModel):
    name: str
    applications: int


class TopCompanyDTO(BaseModel):
    id: int
    name: str
    applications: int
    score: int
    average_score: int


class CompanyMetricsDTO(BaseModel):
    """Below the floor only ``enough_data`` and ``min_users`` are set.
    Rates are 0..1. Applications are counted; users never are."""

    enough_data: bool
    min_users: int
    response_rate: float | None = None
    median_days_to_reply: float | None = None
    stages: list[StageRateDTO] = []
    offer_rate: float | None = None
    applications: int | None = None
    score: int | None = None
    average_score: int | None = None
    top_roles: list[RoleCountDTO] = []
