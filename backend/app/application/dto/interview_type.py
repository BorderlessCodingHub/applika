"""Managed interview types and report stage types (ADR-0029).

The read models carry the ``key`` (fixed at creation), both names, the
order, ``is_system`` and ``archived``; never the snowflake id, which the
API does not use for these rows. The admin rows add what the admin screen
needs to choose between Archive and Delete.
"""

from pydantic import BaseModel

from app.domain.models import (
    InterviewTypeModel,
    ReportStageTopicModel,
    ReportStageTypeModel,
)


class InterviewTypeDTO(BaseModel):
    key: str
    name_en: str
    name_pt_br: str
    sort_order: int
    is_system: bool
    archived: bool
    report_stage_type: str

    @classmethod
    def of(cls, row: InterviewTypeModel) -> 'InterviewTypeDTO':
        return cls(
            key=row.key,
            name_en=row.name_en,
            name_pt_br=row.name_pt_br,
            sort_order=row.sort_order,
            is_system=row.is_system,
            archived=row.archived_at is not None,
            report_stage_type=row.report_stage_type.key,
        )


class AdminInterviewTypeDTO(InterviewTypeDTO):
    """An admin row: ``events`` naming the key (every user's), and whether
    a Delete would be accepted."""

    events: int
    deletable: bool


class ReportStageTopicDTO(BaseModel):
    label_en: str
    label_pt_br: str

    @classmethod
    def of(cls, row: ReportStageTopicModel) -> 'ReportStageTopicDTO':
        return cls(label_en=row.label_en, label_pt_br=row.label_pt_br)


class AdminReportStageTypeDTO(BaseModel):
    """An admin row: the topics, the interview types that pre-fill it,
    ``reports`` filed under it, and whether a Delete would be accepted."""

    key: str
    name_en: str
    name_pt_br: str
    sort_order: int
    is_system: bool
    archived: bool
    topics: list[ReportStageTopicDTO]
    pre_filled_by: list[str]
    reports: int
    deletable: bool

    @classmethod
    def of(
        cls,
        row: ReportStageTypeModel,
        *,
        pre_filled_by: list[str],
        reports: int,
        deletable: bool,
    ) -> 'AdminReportStageTypeDTO':
        return cls(
            key=row.key,
            name_en=row.name_en,
            name_pt_br=row.name_pt_br,
            sort_order=row.sort_order,
            is_system=row.is_system,
            archived=row.archived_at is not None,
            topics=[ReportStageTopicDTO.of(topic) for topic in row.topics],
            pre_filled_by=pre_filled_by,
            reports=reports,
            deletable=deletable,
        )


class InterviewTypeCreateDTO(BaseModel):
    name_en: str
    name_pt_br: str
    report_stage_type: str


class InterviewTypeUpdateDTO(BaseModel):
    """The fields sent; the key never changes."""

    name_en: str | None = None
    name_pt_br: str | None = None
    report_stage_type: str | None = None


class ReportStageTypeCreateDTO(BaseModel):
    """``topics`` as ``(English, Portuguese)`` labels, in order."""

    name_en: str
    name_pt_br: str
    topics: list[tuple[str, str]] = []


class ReportStageTypeUpdateDTO(BaseModel):
    """The fields sent; ``topics`` replace the list as a whole."""

    name_en: str | None = None
    name_pt_br: str | None = None
    topics: list[tuple[str, str]] | None = None
