"""A stage report checked against its kind and the managed lists
(ADR-0029, R-009..R-011). Pure: the catalog comes in as data.

* ``{"skipped": true}`` answers any stage and carries nothing else.
* An interview report names a stage type: the one sent, else the one the
  event's interview type pre-fills. It must be active (EVT-1014); the
  stage a report already holds stays accepted when the report is replaced.
  ``other`` needs a ``stage_name`` (EVT-1013) of 1 to 40 characters; any
  other stage drops it. Topics: 1 to 8 after trimming and dropping
  case-insensitive repeats, each 1 to 40 characters, matched to the
  stage's suggestions by their English or Portuguese label.
* An offer report holds ``how`` and ``negotiation``; a denied report
  ``how`` and ``feedback``; neither names a stage or topics.
* Every report holds a difficulty from 1 to 5 and notes of 1 to 1000
  characters. A report never holds a salary.

Anything missing, out of range or foreign to the kind is EVT-1016, naming
the first field at fault.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.application.dto.stage_report import ReportInputDTO
from app.application.use_cases.interview_types.rules import unknown_type
from app.core.enums import (
    SYSTEM_REPORT_STAGE_TYPE,
    DeniedFeedback,
    DeniedHow,
    Negotiation,
    OfferHow,
    ReportKind,
)
from app.core.error_codes import ErrorCode
from app.core.exceptions import BusinessRuleViolation
from app.domain.repositories.stage_report_repository import ReportContent

MAX_TOPICS = 8
MAX_LABEL = 40
MAX_STAGE_NAME = 40
MAX_NOTES = 1000
DIFFICULTY_RANGE = range(1, 6)

INCOMPLETE = 'Incomplete or invalid report: {field}'
STAGE_NAME_REQUIRED = 'stage_name is required when stage_type is other'

_INTERVIEW_FIELDS = ('stage_type', 'stage_name', 'topics')
_OUTCOME_FIELDS = ('how', 'feedback', 'negotiation')
_ALLOWED = {
    ReportKind.OFFER: {'how': OfferHow, 'negotiation': Negotiation},
    ReportKind.DENIED: {'how': DeniedHow, 'feedback': DeniedFeedback},
}


@dataclass(frozen=True)
class CatalogTopic:
    id: int
    label_en: str
    label_pt_br: str


@dataclass(frozen=True)
class CatalogStage:
    id: int
    key: str
    topics: tuple[CatalogTopic, ...] = ()


def incomplete(field: str) -> BusinessRuleViolation:
    return BusinessRuleViolation(
        INCOMPLETE.format(field=field),
        ErrorCode.EVT_REPORT_INCOMPLETE,
        params={'field': field},
    )


def _sent(data: ReportInputDTO, field: str) -> bool:
    value = getattr(data, field)
    return value is not None and value != []


def _text(value: str | None, field: str, limit: int) -> str:
    text = (value or '').strip()
    if not text or len(text) > limit:
        raise incomplete(field)
    return text


def _common(data: ReportInputDTO) -> tuple[int, str]:
    difficulty = data.difficulty
    if difficulty is None or difficulty not in DIFFICULTY_RANGE:
        raise incomplete('difficulty')
    return difficulty, _text(data.notes, 'notes', MAX_NOTES)


def _topics(
    sent: list[str] | None, stage: CatalogStage
) -> tuple[tuple[str, int | None], ...]:
    by_label: dict[str, int] = {}
    for topic in stage.topics:
        by_label.setdefault(topic.label_en.strip().casefold(), topic.id)
        by_label.setdefault(topic.label_pt_br.strip().casefold(), topic.id)
    seen: set[str] = set()
    topics: list[tuple[str, int | None]] = []
    for raw in sent or []:
        label = raw.strip()
        if not label:
            continue
        if len(label) > MAX_LABEL:
            raise incomplete('topics')
        folded = label.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        topics.append((label, by_label.get(folded)))
    if not 1 <= len(topics) <= MAX_TOPICS:
        raise incomplete('topics')
    return tuple(topics)


def _interview(
    data: ReportInputDTO,
    stages: Mapping[str, CatalogStage],
    default_stage: str,
) -> ReportContent:
    for field in _OUTCOME_FIELDS:
        if _sent(data, field):
            raise incomplete(field)
    key = data.stage_type or default_stage
    stage = stages.get(key)
    if stage is None:
        raise unknown_type(key)
    stage_name = None
    if stage.key == SYSTEM_REPORT_STAGE_TYPE:
        if not (data.stage_name or '').strip():
            raise BusinessRuleViolation(
                STAGE_NAME_REQUIRED, ErrorCode.EVT_STAGE_NAME_REQUIRED
            )
        stage_name = _text(data.stage_name, 'stage_name', MAX_STAGE_NAME)
    topics = _topics(data.topics, stage)
    difficulty, notes = _common(data)
    return ReportContent(
        kind=ReportKind.INTERVIEW.value,
        skipped=False,
        report_stage_type_id=stage.id,
        stage_name=stage_name,
        topics=topics,
        difficulty=difficulty,
        notes=notes,
        how=None,
        feedback=None,
        negotiation=None,
    )


def _outcome(kind: ReportKind, data: ReportInputDTO) -> ReportContent:
    for field in _INTERVIEW_FIELDS:
        if _sent(data, field):
            raise incomplete(field)
    allowed = _ALLOWED[kind]
    values: dict[str, str | None] = dict.fromkeys(_OUTCOME_FIELDS)
    for field in _OUTCOME_FIELDS:
        choices = allowed.get(field)
        value = getattr(data, field)
        if choices is None:
            if value is not None:
                raise incomplete(field)
            continue
        if value not in {choice.value for choice in choices}:
            raise incomplete(field)
        values[field] = value
    difficulty, notes = _common(data)
    return ReportContent(
        kind=kind.value,
        skipped=False,
        report_stage_type_id=None,
        stage_name=None,
        topics=(),
        difficulty=difficulty,
        notes=notes,
        **values,
    )


def validate_report(
    kind: ReportKind,
    data: ReportInputDTO,
    stages: Mapping[str, CatalogStage],
    default_stage: str = SYSTEM_REPORT_STAGE_TYPE,
) -> ReportContent:
    """The report row ``data`` makes for an event of ``kind``.

    ``stages``: the stage types a report may name now (the active ones,
    plus the one a replaced report already holds), by key.
    ``default_stage``: the stage the event's interview type pre-fills.
    """
    if data.skipped:
        for field in (*_INTERVIEW_FIELDS, 'difficulty', 'notes'):
            if _sent(data, field):
                raise incomplete(field)
        for field in _OUTCOME_FIELDS:
            if _sent(data, field):
                raise incomplete(field)
        return ReportContent(
            kind=kind.value,
            skipped=True,
            report_stage_type_id=None,
            stage_name=None,
            topics=(),
            difficulty=None,
            notes=None,
            how=None,
            feedback=None,
            negotiation=None,
        )
    if kind is ReportKind.INTERVIEW:
        return _interview(data, stages, default_stage)
    return _outcome(kind, data)
