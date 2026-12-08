"""Stage-report request/response schemas (ADR-0029, R-009..R-011).

``StageReportIn`` is one answer: ``{"skipped": true}``, or the report of
the event it is sent for. The event decides the kind, so the body carries
no ``kind``: an interview report takes ``stage_type``, ``stage_name``,
``topics``, ``difficulty`` and ``notes``; an offer report ``how``,
``negotiation``, ``difficulty`` and ``notes``; a denied report ``how``,
``feedback``, ``difficulty`` and ``notes``. The fields are typed but not
bounded here: the use case checks them per kind (``validate_report``), so
every content error is a numbered code (EVT-1013, EVT-1014, EVT-1016)
whether it came from the web or the MCP server.
"""

from pydantic import Field

from app.core.enums import ReportKind
from app.lib.types import SnowflakeID
from app.presentation.schemas import BaseSchema


class StageReportIn(BaseSchema):
    skipped: bool = Field(
        default=False,
        description='true: the user chose not to share this stage. Send '
        'nothing else. The stage counts as answered and is never asked '
        'again.',
    )
    stage_type: str | None = Field(
        default=None,
        description='Interview reports: a report stage type key. Left out: '
        "the stage the event's interview type pre-fills.",
    )
    stage_name: str | None = Field(
        default=None,
        description="Interview reports: the stage's name, 1-40 characters; "
        'required when stage_type is "other".',
    )
    topics: list[str] | None = Field(
        default=None,
        description='Interview reports: 1-8 topics, 40 characters each.',
    )
    difficulty: int | None = Field(
        default=None, description='1 (very easy) to 5 (very hard).'
    )
    notes: str | None = Field(
        default=None,
        description='What the next candidate should know, 1-1000 characters.',
    )
    how: str | None = Field(
        default=None,
        description='Offer: call | email | meeting | platform_message. '
        'Denied: email | call | platform_message | in_interview | '
        'no_answer.',
    )
    feedback: str | None = Field(
        default=None, description='Denied: specific | generic | none.'
    )
    negotiation: str | None = Field(
        default=None, description='Offer: yes | some | no | didnt_try.'
    )


class PendingReportIn(StageReportIn):
    """An earlier stage's answer, sent with the next event or the close."""

    event_id: SnowflakeID = Field(
        description='The stage due: an event whose report_status is '
        'pending or not_yet.'
    )


class OwnReport(BaseSchema):
    """The author's own report. Never shown to anyone else as is.
    ``stage_type_name_en`` and ``stage_type_name_pt_br`` name its stage
    type, an archived one too (``GET /report-stage-types`` lists the active
    ones only); ``stage_name`` is the name an Other stage was given."""

    public_id: str
    kind: ReportKind
    skipped: bool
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


class ReportStageTopicOut(BaseSchema):
    label_en: str
    label_pt_br: str


class ReportStageTypeOut(BaseSchema):
    key: str
    name_en: str
    name_pt_br: str
    is_system: bool
    topics: list[ReportStageTopicOut]
