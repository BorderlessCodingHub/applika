"""The event rules every timeline write goes through (R-002..R-005, R-030).

The web routes validate the same rules in their request schema (so a bad
body is a 422 before any I/O); the rules live here as well so a path that
builds events itself (the outcome finalize) cannot write an
event the web could not. The database CHECKs
``ck_timeline_events_interview_type_key`` and
``ck_timeline_events_offer_salary`` are the last line.

The interview type is a managed key since ADR-0029: a new value must name
an active row of ``interview_types`` (:func:`ensure_interview_type`,
EVT-1014), the FK ``fk_timeline_events_interview_type_key`` behind it.
"""

from app.application.dto.timeline_event import TimelineEventWriteDTO
from app.application.use_cases.interview_types.rules import unknown_type
from app.core.enums import DeniedReason, EventType, InterviewType, SalaryPeriod
from app.core.error_codes import ErrorCode
from app.core.exceptions import BusinessRuleViolation, ResourceConflict
from app.domain.repositories.timeline_event_repository import (
    ONE_INITIAL_SCREENING_MESSAGE,
    TimelineEventRepository,
)

INTERVIEW_TYPE_ONLY_ON_INTERVIEW = (
    'interview_type is only allowed on interview events'
)
OFFER_NEEDS_SALARY = (
    'offer events require salary_amount, salary_currency and salary_period'
)
SALARY_ONLY_ON_OFFER = (
    'salary_amount, salary_currency and salary_period are only allowed on '
    'offer events'
)
DENIED_REASON_ONLY_ON_DENIED = 'denied_reason is only allowed on denied events'
TIMES_TOGETHER = 'start_time and end_time must be provided together'
END_AFTER_START = 'end_time must be after start_time'
SCHEDULE_ONLY_ON_INTERVIEW = (
    'start_time, end_time and timezone are only allowed on interview events'
)

# The offer salary_period invariant (R-005/R-031): an offer accepts only
# monthly or annually (``annual`` from an installed CLI maps to annually
# before this runs). This is the single source both the timeline write
# schema (``presentation/schemas/timeline_event.py``) and the new R-032
# outcome-finalize body (``presentation/schemas/application.py:
# FinalizeWithOutcome``, ``FinalizeApplicationWithOutcomeUseCase``) read,
# so the same offer is never valid through one route and refused through
# the other. It is called explicitly, on top of ``normalize_event``, by
# each path that writes an offer.
OFFER_PERIODS = frozenset({SalaryPeriod.MONTHLY, SalaryPeriod.ANNUALLY})
OFFER_PERIOD_INVALID = 'offer salary_period must be monthly or annually'


def normalize_event[T: TimelineEventWriteDTO](data: T) -> T:
    """Check an event's cross-field rules and fill the interview/denied
    defaults.

    * An interview without a type is ``unknown`` (R-002).
    * An interview type on any other event is refused (R-003).
    * An offer needs amount, currency and period; every other type refuses
      all three (R-005). Changing an offer to another type therefore has to
      drop the salary in the same request.
    * A denied event without a reason is ``unknown``
      (R-033..R-036 — the same pattern as ``interview_type``). A reason on
      any other event type is refused; changing an event away from denied
      therefore drops the reason in the same request.
    * ``start_time`` and ``end_time`` come together, the end after the start
      (R-004). There is no rule on the date against the application date or
      the previous event (PRD 0008 "Assumptions").
    * ``start_time``, ``end_time`` and ``timezone`` are only allowed on an
      interview event (R-038/R-039, the same pattern as
      ``interview_type``). Owner, verbatim: "if event type is different
      from interview, these attributes must be blocked". Explicit nulls or
      absent keys are fine on any event type; only a non-null value on a
      non-interview event is refused.

    Raises ``BusinessRuleViolation`` (422). Returns a normalized copy.
    """
    interview_type = data.interview_type
    if data.event_type is EventType.INTERVIEW:
        if interview_type is None:
            interview_type = InterviewType.UNKNOWN.value
    elif interview_type is not None:
        raise BusinessRuleViolation(
            INTERVIEW_TYPE_ONLY_ON_INTERVIEW,
            ErrorCode.EVT_INTERVIEW_TYPE_ONLY_ON_INTERVIEW,
        )

    denied_reason = data.denied_reason
    if data.event_type is EventType.DENIED:
        denied_reason = denied_reason or DeniedReason.UNKNOWN
    elif denied_reason is not None:
        raise BusinessRuleViolation(
            DENIED_REASON_ONLY_ON_DENIED,
            ErrorCode.EVT_DENIED_REASON_ONLY_ON_DENIED,
        )

    salary = (data.salary_amount, data.salary_currency, data.salary_period)
    if data.event_type is EventType.OFFER:
        if any(field is None for field in salary):
            raise BusinessRuleViolation(
                OFFER_NEEDS_SALARY, ErrorCode.EVT_OFFER_NEEDS_SALARY
            )
    elif any(field is not None for field in salary):
        raise BusinessRuleViolation(
            SALARY_ONLY_ON_OFFER, ErrorCode.EVT_SALARY_ONLY_ON_OFFER
        )

    if (data.start_time is None) != (data.end_time is None):
        raise BusinessRuleViolation(
            TIMES_TOGETHER, ErrorCode.EVT_TIMES_TOGETHER
        )
    if (
        data.start_time is not None
        and data.end_time is not None
        and data.end_time <= data.start_time
    ):
        raise BusinessRuleViolation(
            END_AFTER_START, ErrorCode.EVT_END_AFTER_START
        )
    if data.event_type is not EventType.INTERVIEW and (
        data.start_time is not None
        or data.end_time is not None
        or data.timezone is not None
    ):
        raise BusinessRuleViolation(
            SCHEDULE_ONLY_ON_INTERVIEW, ErrorCode.EVT_SCHEDULE_ONLY_ON_INTERVIEW
        )

    return data.model_copy(
        update={
            'interview_type': interview_type,
            'denied_reason': denied_reason,
        }
    )


def ensure_offer_period_allowed[T: TimelineEventWriteDTO](data: T) -> None:
    """Refuse ``hourly`` on an offer event (R-005/R-031).

    Call explicitly, on top of :func:`normalize_event`, from any path that
    must match the timeline write schema's offer-period restriction.
    """
    if (
        data.event_type is EventType.OFFER
        and data.salary_period not in OFFER_PERIODS
    ):
        raise BusinessRuleViolation(
            OFFER_PERIOD_INVALID, ErrorCode.EVT_OFFER_PERIOD_INVALID
        )


async def ensure_interview_type(
    timeline_repo: TimelineEventRepository,
    data: TimelineEventWriteDTO,
    current: str | None = None,
) -> None:
    """Refuse an interview type that is not an active managed key (ADR-0029,
    422 EVT-1014).

    ``current`` is the key the event holds before an edit: keeping it is
    always accepted, archived or not ("editing such an event keeps it"); a
    newly chosen key must name an active row. Call after
    :func:`normalize_event`, so an interview already carries its default.
    """
    key = data.interview_type
    if key is None or key == current:
        return
    if not await timeline_repo.is_active_interview_type(key):
        raise unknown_type(key)


async def ensure_one_initial_screening(
    timeline_repo: TimelineEventRepository,
    application_id: int,
    data: TimelineEventWriteDTO,
    replacing_id: int | None = None,
) -> None:
    """Refuse a second ``initial_screening`` interview (R-030, 409).

    The owner, decision (a): "one application can only have one interview of
    type innitial screening". Replacing the existing one is not a second one
    (``replacing_id``). The partial unique index behind it turns a
    concurrent race into the same 409 in the repository.
    """
    if data.interview_type != InterviewType.INITIAL_SCREENING:
        return
    if await timeline_repo.has_initial_screening(
        application_id, exclude_id=replacing_id
    ):
        raise ResourceConflict(
            ONE_INITIAL_SCREENING_MESSAGE, ErrorCode.EVT_ONE_INITIAL_SCREENING
        )
