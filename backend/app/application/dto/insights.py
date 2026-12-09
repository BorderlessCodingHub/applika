"""Platform insights DTOs (ADR-0029, R-031..R-035)."""

from pydantic import BaseModel


class ReplyRateDTO(BaseModel):
    """Applications, how many got a reply, and ``replied / applications``
    (0..1). ``users`` is set on everyone's rate only."""

    applications: int
    replied: int
    rate: float
    users: int | None = None


class PlatformInsightDTO(BaseModel):
    """``everyone`` is ``None`` below the floor; ``you`` when the user
    never applied there."""

    platform_id: int
    name: str
    is_public: bool
    everyone: ReplyRateDTO | None = None
    you: ReplyRateDTO | None = None


class PlatformInsightsDTO(BaseModel):
    """The floors everyone's rate needs (the rule, not a count) and one
    row per platform."""

    min_applications: int
    min_users: int
    items: list[PlatformInsightDTO]
