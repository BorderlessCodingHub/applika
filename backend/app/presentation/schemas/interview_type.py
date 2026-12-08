"""Managed interview types and report stage types on the wire (ADR-0029).

Rows are addressed by ``key``, never by id. Names and topic labels are
trimmed, 1 to 40 characters (the board's limit; the columns hold 60 and
40). A new row's key is made from ``name_en``, so that name needs a letter
or a digit.
"""

from typing import Annotated

from pydantic import Field, StringConstraints, field_validator

from app.application.use_cases.interview_types.rules import MAX_KEY, type_key
from app.presentation.schemas import BaseSchema

MAX_NAME = 40
MAX_TOPIC_LABEL = 40

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME),
]
TopicLabel = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=MAX_TOPIC_LABEL
    ),
]
TypeKey = Annotated[str, StringConstraints(min_length=1, max_length=MAX_KEY)]

NAME_WITHOUT_KEY = 'name_en needs at least one letter or digit'


def _keyable(name_en: str) -> str:
    if not type_key(name_en):
        raise ValueError(NAME_WITHOUT_KEY)
    return name_en


class InterviewTypeOut(BaseSchema):
    """An interview type as every signed-in user reads it."""

    key: str
    name_en: str
    name_pt_br: str
    sort_order: int
    is_system: bool
    archived: bool
    report_stage_type: str


class AdminInterviewTypeOut(InterviewTypeOut):
    """An admin row: ``events`` naming the key, every user's, and whether
    a Delete would be accepted."""

    events: int
    deletable: bool


class InterviewTypeCreate(BaseSchema):
    name_en: Name
    name_pt_br: Name
    report_stage_type: TypeKey

    @field_validator('name_en')
    @classmethod
    def _name_en_keyable(cls, name_en: str) -> str:
        return _keyable(name_en)


class InterviewTypeUpdate(BaseSchema):
    """Only the fields sent change; the key never does."""

    name_en: Name | None = None
    name_pt_br: Name | None = None
    report_stage_type: TypeKey | None = None


class TypeOrder(BaseSchema):
    """The new order: these keys first, in this order."""

    keys: list[TypeKey] = Field(min_length=1, max_length=500)

    @field_validator('keys')
    @classmethod
    def _unique(cls, keys: list[str]) -> list[str]:
        if len(set(keys)) != len(keys):
            raise ValueError('each key once')
        return keys


class StageTopic(BaseSchema):
    label_en: TopicLabel
    label_pt_br: TopicLabel


class AdminReportStageTypeOut(BaseSchema):
    """An admin row: the suggested topics in order, the interview types
    that pre-fill it, the reports filed under it, and whether a Delete
    would be accepted."""

    key: str
    name_en: str
    name_pt_br: str
    sort_order: int
    is_system: bool
    archived: bool
    topics: list[StageTopic]
    pre_filled_by: list[str]
    reports: int
    deletable: bool


class ReportStageTypeCreate(BaseSchema):
    """``topics``: at most 12 (ADM-1023)."""

    name_en: Name
    name_pt_br: Name
    topics: list[StageTopic] = []

    @field_validator('name_en')
    @classmethod
    def _name_en_keyable(cls, name_en: str) -> str:
        return _keyable(name_en)


class ReportStageTypeUpdate(BaseSchema):
    """Only the fields sent change; ``topics`` replace the list."""

    name_en: Name | None = None
    name_pt_br: Name | None = None
    topics: list[StageTopic] | None = None
