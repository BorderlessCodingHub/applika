"""Stage-report DTOs (application layer, ADR-0029).

``ReportInputDTO`` is one answer as sent: ``{"skipped": true}``, or a
report whose shape the event decides (an interview's stage, topics,
difficulty and notes; an offer's or a denial's how, negotiation or feedback,
difficulty and notes). The fields are loose on purpose:
``validate_report`` checks them per kind, so the REST route and the MCP
tools refuse the same report with the same code. ``OwnReportDTO`` is the
author's own view of a report.
"""

from datetime import datetime

from pydantic import BaseModel

from app.core.enums import FlagReason, FlagResolution, ReportKind


class ReportInputDTO(BaseModel):
    skipped: bool = False
    stage_type: str | None = None
    stage_name: str | None = None
    topics: list[str] | None = None
    difficulty: int | None = None
    notes: str | None = None
    how: str | None = None
    feedback: str | None = None
    negotiation: str | None = None


class PendingAnswerDTO(BaseModel):
    """An earlier stage's answer, carried by the write that adds the next
    event or closes the application."""

    event_id: int
    report: ReportInputDTO


class ReportRequestDTO(BaseModel):
    """What one timeline write carries for the reports feature.

    ``enabled``: the acting user has ``interview_reports`` now (read per
    write). ``report`` answers the event written; ``pending`` an earlier
    stage still due.
    """

    enabled: bool = False
    report: ReportInputDTO | None = None
    pending: PendingAnswerDTO | None = None


class OwnReportDTO(BaseModel):
    public_id: str
    kind: ReportKind
    skipped: bool
    stage_type: str | None = None
    # The stage type's names, so an archived one still shows by its name.
    stage_type_name_en: str | None = None
    stage_type_name_pt_br: str | None = None
    stage_name: str | None = None
    topics: list[str] = []
    difficulty: int | None = None
    notes: str | None = None
    how: str | None = None
    feedback: str | None = None
    negotiation: str | None = None


# --- the company page and moderation (ADR-0029) ------------------------------


class StageSummaryDTO(BaseModel):
    stage_type: str
    name_en: str
    name_pt_br: str
    avg_difficulty: float
    reports: int


class TopicCountDTO(BaseModel):
    """``label`` as a user wrote it; ``label_en`` and ``label_pt_br`` when
    the topic matched a suggestion."""

    label: str
    label_en: str | None = None
    label_pt_br: str | None = None
    count: int


class OutcomesDTO(BaseModel):
    """Counts by value: how denials were told, the feedback they came
    with, how offers came."""

    denied_how: dict[str, int]
    feedback: dict[str, int]
    offer_how: dict[str, int]


class CompanySummaryDTO(BaseModel):
    stages: list[StageSummaryDTO]
    top_topics: list[TopicCountDTO]
    outcomes: OutcomesDTO


class CompanyProfileDTO(BaseModel):
    """``report_count`` and ``summary`` are ``None`` below the floor.
    ``min_authors``: the floor itself, the rule the page states."""

    id: int
    name: str
    url: str
    enough_reports: bool
    min_authors: int
    report_count: int | None = None
    summary: CompanySummaryDTO | None = None


class PublishedReportDTO(BaseModel):
    """A report as the company page shows it: no author, no event or
    application, no role, no date but the month."""

    public_id: str
    kind: ReportKind
    stage_type: str | None = None
    stage_type_name_en: str | None = None
    stage_type_name_pt_br: str | None = None
    stage_name: str | None = None
    topics: list[str] = []
    difficulty: int | None = None
    notes: str | None = None
    how: str | None = None
    feedback: str | None = None
    negotiation: str | None = None
    month: str


class CompanyReportsDTO(BaseModel):
    """``total`` is ``None`` below the floor, with no items."""

    enough_reports: bool
    items: list[PublishedReportDTO]
    total: int | None = None


class FlagInputDTO(BaseModel):
    reason: FlagReason
    details: str | None = None


class ReviewFlagDTO(BaseModel):
    """A flag as an admin reviews it: never who sent it."""

    reason: FlagReason
    details: str | None = None
    created_at: datetime
    resolution: FlagResolution | None = None


class FlaggedCompanyDTO(BaseModel):
    id: int
    name: str


class FlaggedReportDTO(PublishedReportDTO):
    company: FlaggedCompanyDTO | None = None
    hidden: bool
    removed: bool
    flags: list[ReviewFlagDTO]
