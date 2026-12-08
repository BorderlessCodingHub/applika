from enum import StrEnum


class Currency(StrEnum):
    """The 20 salary currencies: applika's original 9 plus 11 added (R-031).

    Owner decision (c), 2026-09-17: "(c) is combine from both projects".
    Revision ``afd4074c70c2`` added the 11 labels to the ``currency`` PG type;
    the order matches that revision (the 9 known, then the 11 added).
    """

    USD = 'USD'
    BRL = 'BRL'
    EUR = 'EUR'
    GBP = 'GBP'
    CAD = 'CAD'
    AUD = 'AUD'
    JPY = 'JPY'
    CHF = 'CHF'
    INR = 'INR'
    CNY = 'CNY'
    SEK = 'SEK'
    NOK = 'NOK'
    DKK = 'DKK'
    PLN = 'PLN'
    SGD = 'SGD'
    HKD = 'HKD'
    NZD = 'NZD'
    MXN = 'MXN'
    ZAR = 'ZAR'
    AED = 'AED'


LEGACY_ANNUAL = 'annual'
"""The salary period ``applika-cli`` 0.1.4 sends. Accepted forever (R-031)."""


class SalaryPeriod(StrEnum):
    """Salary period. ``annual`` was renamed ``annually`` (R-031).

    Owner decision (c): "rename to annually". The API only ever *returns*
    ``annually``; it keeps *accepting* ``annual`` because installed
    ``applika-cli`` 0.1.4 sends it. ``_missing_`` is the single place that
    translation lives: Pydantic and ``SalaryPeriod('annual')`` both go through
    it, so every request model that takes a ``SalaryPeriod`` accepts the old
    value without advertising it in OpenAPI. The database side (a legacy
    ``ANNUAL`` label read back as ``ANNUALLY``) is ``SalaryPeriodType`` in
    ``app/domain/models.py``.
    """

    HOURLY = 'hourly'
    MONTHLY = 'monthly'
    ANNUALLY = 'annually'

    @classmethod
    def _missing_(cls, value: object) -> 'SalaryPeriod | None':
        if isinstance(value, str) and value.lower() == LEGACY_ANNUAL:
            return cls.ANNUALLY
        return None


class ExperienceLevel(StrEnum):
    INTERN = 'intern'
    JUNIOR = 'junior'
    MID_LEVEL = 'mid_level'
    SENIOR = 'senior'
    STAFF = 'staff'
    LEAD = 'lead'
    PRINCIPAL = 'principal'
    SPECIALIST = 'specialist'


class WorkMode(StrEnum):
    REMOTE = 'remote'
    HYBRID = 'hybrid'
    ON_SITE = 'on_site'


class Availability(StrEnum):
    OPEN_TO_WORK = 'open_to_work'
    CASUALLY_LOOKING = 'casually_looking'
    NOT_LOOKING = 'not_looking'


class EventType(StrEnum):
    """Timeline event type: interview, offer or denied."""

    # The three timeline event types (ADR-0020), fixed in code, no catalog.
    # The docstring above is the public OpenAPI description; internals stay
    # here. ``note`` and ``feedback`` were retired: the stored ones became
    # interviews of type ``unknown``, and the API refuses both as an invalid
    # value. The PG type ``event_type`` keeps all five labels;
    # ``ck_timeline_events_event_type`` allows these three only.

    INTERVIEW = 'interview'
    OFFER = 'offer'
    DENIED = 'denied'


class InterviewType(StrEnum):
    """The seven seeded interview type keys: seed and system constants only.

    Interview types are an admin table since ADR-0029 (``interview_types``,
    amending ADR-0012 Delta 1): every reader takes the key as a ``str``, and
    the order is the table's ``sort_order``. These members are the keys
    revision ``8064c71d218a`` seeded, the labels of the PG type
    ``interview_type`` (still used by ``steps_definition``), the system
    default ``unknown`` and the one-per-application ``initial_screening``.
    Until Release C the image before ADR-0029 still writes these values
    through the transitional sync trigger, so none of them is ever deleted.
    """

    UNKNOWN = 'unknown'
    INITIAL_SCREENING = 'initial_screening'
    TECHNICAL = 'technical'
    CULTURAL = 'cultural'
    HIRING_MANAGER = 'hiring_manager'
    TAKE_HOME = 'take_home'
    FINAL = 'final'


SYSTEM_REPORT_STAGE_TYPE = 'other'
"""The system report stage type (ADR-0029): always last, never archived,
never deleted; ``unknown`` pre-fills it."""

MAX_STAGE_TOPICS = 12
"""Suggested topics a report stage type holds at most (ADR-0029)."""


class BorderlessAccountStatus(StrEnum):
    """A Borderless binding's stored state (ADR-0024, ADR-0026, CHECK
    ``ck_borderless_accounts_status``).

    ``active``: a grant Borderless has not refused. ``needs_reconnect``:
    Borderless answered ``invalid_grant`` to a refresh, or the stored
    refresh token no longer decrypts; member features wait for the next
    sign-in. There is no expiry.
    """

    ACTIVE = 'active'
    NEEDS_RECONNECT = 'needs_reconnect'


class BadgeKey(StrEnum):
    """A membership badge (CHECK ``ck_user_badges_badge``)."""

    BORDERLESS_BASE = 'borderless_base'
    BORDERLESS_PSP = 'borderless_psp'


class BadgeSource(StrEnum):
    """Where a badge comes from (CHECK ``ck_user_badges_source``)."""

    BORDERLESS = 'borderless'


class DeniedReason(StrEnum):
    """The reason on a ``denied`` event only (R-033..R-036).

    The owner: "to event type denied, add a select input to select a reason
    with unknown pre-filled (add some options by yourself or based in the
    oldes feedback definition values)" — "Catalog-based list (Recommended)".
    Fixed in code, no catalog, exactly like ``InterviewType``. Migration R3
    (``c8b3e9f4a1d6``) backfills every existing ``denied`` event from the
    application's legacy feedback name, matched by name (the migration's
    own ``FEEDBACK_TO_DENIED_REASON``).
    """

    UNKNOWN = 'unknown'
    NOT_GOOD_ENOUGH = 'not_good_enough'
    SKILLS_MISMATCH = 'skills_mismatch'
    ASSESSMENT_FAILED = 'assessment_failed'
    TOO_MANY_CANDIDATES = 'too_many_candidates'
    POSITION_FILLED = 'position_filled'
    ROLE_CLOSED = 'role_closed'
    GHOSTED = 'ghosted'
    SALARY_MISMATCH = 'salary_mismatch'
    OTHER = 'other'


class ReportStatus(StrEnum):
    """Where a timeline event stands on its stage report (ADR-0029).

    ``reported`` and ``skipped`` are answers; ``not_yet`` is an interview
    logged as not happened with nothing after it; ``pending`` is a stage
    that happened (or was overtaken by a later event) with no answer. An
    event whose ``occurred`` is NULL was never asked and has no status.
    """

    REPORTED = 'reported'
    SKIPPED = 'skipped'
    NOT_YET = 'not_yet'
    PENDING = 'pending'


class ReportKind(StrEnum):
    """A stage report's shape: the event type it reports on."""

    INTERVIEW = 'interview'
    OFFER = 'offer'
    DENIED = 'denied'


class OfferHow(StrEnum):
    """How an offer came (an offer report, R-011)."""

    CALL = 'call'
    EMAIL = 'email'
    MEETING = 'meeting'
    PLATFORM_MESSAGE = 'platform_message'


class Negotiation(StrEnum):
    """The room to negotiate an offer (an offer report, R-011)."""

    YES = 'yes'
    SOME = 'some'
    NO = 'no'
    DIDNT_TRY = 'didnt_try'


class DeniedHow(StrEnum):
    """How a denial was told (a denied report, R-010)."""

    EMAIL = 'email'
    CALL = 'call'
    PLATFORM_MESSAGE = 'platform_message'
    IN_INTERVIEW = 'in_interview'
    NO_ANSWER = 'no_answer'


class DeniedFeedback(StrEnum):
    """Whether a denial came with feedback (a denied report, R-010)."""

    SPECIFIC = 'specific'
    GENERIC = 'generic'
    NONE = 'none'


class FlagReason(StrEnum):
    """Why a user flags a stage report (R-018)."""

    IDENTIFIES = 'identifies'
    ABUSIVE = 'abusive'
    FALSE = 'false'
    OTHER_COMPANY = 'other_company'
    OTHER = 'other'


class FlagResolution(StrEnum):
    """An admin's ruling on a flagged report (R-020): ``restore`` shows
    it again and its flags stop counting; ``remove`` hides it for good
    and keeps it stored."""

    RESTORE = 'restore'
    REMOVE = 'remove'
