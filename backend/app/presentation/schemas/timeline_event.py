"""Timeline-event request/response schemas (R-001..R-006).

``event_type`` is ``interview``, ``offer`` or ``denied`` (ADR-0020): a
``note`` or a ``feedback`` is refused as an invalid enum value (422), on
create and on edit.

The write body is validated in cross-field passes (``model_validator``, mode
``after``) so every violation is a 422 before any I/O:

* **Scheduling**: ``start_time`` and ``end_time`` come together and the end
  is strictly after the start.
* **Offer salary**: on an ``offer`` the three salary fields are all
  required; on every other type they must be absent. The offer period is
  ``monthly`` or ``annually`` (``hourly`` is refused for an offer; the
  shared ``salaryperiod`` enum keeps it for the application's expected
  salary). ``annual`` from an installed CLI is accepted as ``annually``.
* **Interview type** (applika, R-002/R-003): only on an ``interview``, where
  it defaults to ``unknown``; on any other type it is refused. It is the
  managed key of an ``interview_types`` row (ADR-0029), a string of 1 to
  40 characters with no OpenAPI enum (a longer or empty one is 422
  GEN-1003): the use case refuses an unknown or archived key with 422
  EVT-1014, and keeps the archived key an edited event already holds.
* **Denied reason** (R-033..R-036, the same pattern): only on a
  ``denied`` event, where it defaults to ``unknown``; on any other type it
  is refused.
* **Schedule** (R-038/R-039, the same pattern): ``start_time``,
  ``end_time`` and ``timezone`` are only allowed on an ``interview`` event;
  a non-null value on any other type is refused (422). Explicit nulls or
  absent keys are always fine. ``TimelineEventOut`` omits the three keys
  entirely (not just nulls them) when ``event_type`` is not ``interview``.

* **Occurred** (ADR-0029): "Has it happened?", for a user with the
  interview reports feature. The use case refuses it without the feature
  (422 GEN-1003) and off an interview (422 EVT-1011). The answer carries
  ``occurred``, ``report_status`` and the user's own ``report`` (null
  without the feature).

Create and update carry the **full** event (a PUT replaces, it does not
patch) because every rule is cross-field on ``event_type``. The same rules
run again in the use case (``timeline_events/rules.py``) and in the database
CHECKs. Snowflake ids are strings on the wire (ADR 0003) and
``salary_amount`` is a fixed 2-decimal string.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from pydantic import Field, field_serializer, model_serializer, model_validator
from pydantic.functional_serializers import SerializerFunctionWrapHandler

from app.application.use_cases.timeline_events.rules import (
    DENIED_REASON_ONLY_ON_DENIED,
    OFFER_PERIOD_INVALID,
    OFFER_PERIODS,
    SCHEDULE_ONLY_ON_INTERVIEW,
)
from app.core.enums import (
    Currency,
    DeniedReason,
    EventType,
    InterviewType,
    ReportStatus,
    SalaryPeriod,
)
from app.lib.types import SnowflakeID
from app.presentation.schemas import BaseSchema
from app.presentation.schemas.interview_type import TypeKey
from app.presentation.schemas.stage_report import OwnReport

MAX_TIMEZONE = 100
MAX_OBSERVATION = 5000


class _TimelineEventWrite(BaseSchema):
    """The full write body of a timeline event (create and replace)."""

    event_type: EventType
    interview_type: TypeKey | None = None
    denied_reason: DeniedReason | None = None
    event_date: date
    start_time: time | None = None
    end_time: time | None = None
    timezone: str | None = Field(default=None, max_length=MAX_TIMEZONE)
    observation: str | None = Field(default=None, max_length=MAX_OBSERVATION)
    salary_period: SalaryPeriod | None = None
    salary_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )
    salary_currency: Currency | None = None
    # Each body describes ``occurred`` its own way (left out differs).
    occurred: bool | None = None

    @model_validator(mode='after')
    def _validate_schedule(self) -> '_TimelineEventWrite':
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError(
                'start_time and end_time must be provided together'
            )
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            raise ValueError('end_time must be after start_time')
        return self

    @model_validator(mode='after')
    def _validate_offer_fields(self) -> '_TimelineEventWrite':
        salary_fields = (
            self.salary_period,
            self.salary_amount,
            self.salary_currency,
        )
        if self.event_type is EventType.OFFER:
            if any(field is None for field in salary_fields):
                raise ValueError(
                    'offer events require salary_period, salary_amount and '
                    'salary_currency'
                )
            if self.salary_period not in OFFER_PERIODS:
                raise ValueError(OFFER_PERIOD_INVALID)
        elif any(field is not None for field in salary_fields):
            raise ValueError(
                'salary_period, salary_amount and salary_currency are only '
                'allowed on offer events'
            )
        return self

    @model_validator(mode='after')
    def _validate_interview_type(self) -> '_TimelineEventWrite':
        if self.event_type is EventType.INTERVIEW:
            if self.interview_type is None:
                self.interview_type = InterviewType.UNKNOWN.value
        elif self.interview_type is not None:
            raise ValueError(
                'interview_type is only allowed on interview events'
            )
        return self

    @model_validator(mode='after')
    def _validate_denied_reason(self) -> '_TimelineEventWrite':
        if self.event_type is EventType.DENIED:
            if self.denied_reason is None:
                self.denied_reason = DeniedReason.UNKNOWN
        elif self.denied_reason is not None:
            raise ValueError(DENIED_REASON_ONLY_ON_DENIED)
        return self

    @model_validator(mode='after')
    def _validate_schedule_event_type(self) -> '_TimelineEventWrite':
        """R-038/R-039: the schedule is only allowed on an
        interview event, same pattern as interview_type/denied_reason.
        Explicit nulls or absent keys are always fine."""
        if self.event_type is not EventType.INTERVIEW and (
            self.start_time is not None
            or self.end_time is not None
            or self.timezone is not None
        ):
            raise ValueError(SCHEDULE_ONLY_ON_INTERVIEW)
        return self


class TimelineEventCreate(_TimelineEventWrite):
    """Create body. ``user_id`` and ``application_id`` are server-stamped
    from the acting user and the route."""

    occurred: bool | None = Field(
        default=None,
        description='Interview events, with the interview reports feature: '
        'has it happened? Left out: not yet.',
    )


class TimelineEventUpdate(_TimelineEventWrite):
    """Replace body: the full event."""

    occurred: bool | None = Field(
        default=None,
        description='Interview events, with the interview reports feature: '
        'has it happened? Left out: the stored answer is kept.',
    )


class TimelineEventFields(BaseSchema):
    """The answer's fields and its interview-only schedule rule, shared by
    the REST body (:class:`TimelineEventOut`) and the MCP answer, which
    differ only in how ``salary_amount`` is written."""

    id: SnowflakeID
    application_id: SnowflakeID
    user_id: SnowflakeID
    event_type: EventType
    interview_type: str | None = None
    denied_reason: DeniedReason | None = None
    event_date: date
    start_time: time | None = None
    end_time: time | None = None
    timezone: str | None = None
    observation: str | None = None
    salary_period: SalaryPeriod | None = None
    salary_amount: Decimal | None = None
    salary_currency: Currency | None = None
    created_at: datetime
    updated_at: datetime | None = None
    # ADR-0029: null for a user without the interview reports feature.
    occurred: bool | None = None
    report_status: ReportStatus | None = None
    report: OwnReport | None = None

    @model_serializer(mode='wrap')
    def _omit_schedule_on_non_interview(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        """R-038/R-039. Owner: "the api must omit the extra
        attributed to non intervierw type". A non-interview event drops
        ``start_time``, ``end_time`` and ``timezone`` from the response
        body entirely - not just nulled, absent - everywhere this schema is
        serialized (GET list, POST, PUT). ``interview_type``, salary and
        ``denied_reason`` are unaffected (PRD 0008 non-goal): they stay
        null, as before."""
        data = handler(self)
        if self.event_type is not EventType.INTERVIEW:
            for key in ('start_time', 'end_time', 'timezone'):
                data.pop(key, None)
        return data

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema_: Any, handler: Any
    ) -> dict[str, Any]:
        # A ``@model_serializer`` makes Pydantic emit an opaque
        # ``{"type": "object", "additionalProperties": true}`` for the
        # *serialization*-mode schema (the one FastAPI uses for
        # ``response_model``) - losing every field's type and the
        # ``required`` list the pinned contract cares about, because it can
        # no longer statically infer the wrap serializer's output shape.
        # ``core_schema_`` here is the *model* core schema, carrying a
        # ``serialization`` key that is exactly what triggers that opaque
        # fallback; dropping it (and the unrelated ``metadata`` key, which
        # can carry stale references from the wrapped schema) before
        # handing the schema to ``handler`` restores the normal,
        # field-derived schema - title, ``additionalProperties: false`` and
        # all - in both modes, byte-for-byte what this class would produce
        # without the serializer. The wrap serializer only ever *removes*
        # the three optional keys at the response-body level - it never
        # changes a type or adds a field - so this stays accurate; it just
        # cannot express the interview-only omission itself, which OpenAPI
        # has no way to do on a flat object schema anyway (the pinned
        # contract only requires the three not be `required`, which they
        # already are not - they carry defaults).
        return handler({
            key: value
            for key, value in core_schema_.items()
            if key not in ('serialization', 'metadata')
        })


class TimelineEventOut(TimelineEventFields):
    @field_serializer('salary_amount')
    def _serialize_salary(self, value: Decimal | None) -> str | None:
        # NUMERIC(12, 2) as a fixed 2-decimal string, never a float.
        if value is None:
            return None
        return f'{Decimal(value):.2f}'
