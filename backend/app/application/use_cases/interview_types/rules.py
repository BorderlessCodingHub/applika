"""The rules both managed lists keep (ADR-0029), and their error texts.

* A key is made from the English name when the row is created and never
  changes (:func:`type_key`).
* A system row (``unknown``, ``other``) is never archived or deleted
  (ADM-1021); ``unknown`` always pre-fills ``other``.
* A used row is archived, never deleted (ADM-1020).
* An unknown or archived type is refused where a new value is chosen
  (EVT-1014).
"""

import re
import unicodedata

from app.core.error_codes import ErrorCode
from app.core.exceptions import (
    BusinessRuleViolation,
    ResourceConflict,
    ResourceNotFound,
)
from app.core.features import NOT_FOUND_DETAIL

MAX_KEY = 40

KEY_TAKEN = 'A type with this key already exists: {key}'
IN_USE = 'This type is in use: archive it instead'
SYSTEM_LOCKED = 'A system type cannot be archived, deleted or remapped'
STAGE_PRE_FILLED = 'An interview type pre-fills this stage type: remap it first'
TOO_MANY_TOPICS = 'A stage type holds at most {max} suggested topics'
UNKNOWN_TYPE = 'Unknown or archived interview or stage type: {key}'

_NOT_KEY = re.compile(r'[^a-z0-9]+')


def type_key(name_en: str) -> str:
    """The key of a new row: its English name lower-cased, accents
    dropped, every run of other characters one ``_``, at most 40
    characters (the board's rule, ``AdminTypeEdit``)."""
    decomposed = unicodedata.normalize('NFD', name_en.lower())
    plain = ''.join(c for c in decomposed if not unicodedata.combining(c))
    return _NOT_KEY.sub('_', plain).strip('_')[:MAX_KEY].strip('_')


def not_found() -> ResourceNotFound:
    return ResourceNotFound(NOT_FOUND_DETAIL, ErrorCode.GEN_NOT_FOUND)


def key_taken(key: str) -> ResourceConflict:
    return ResourceConflict(
        KEY_TAKEN.format(key=key),
        ErrorCode.ADM_TYPE_KEY_TAKEN,
        params={'key': key},
    )


def in_use() -> ResourceConflict:
    return ResourceConflict(IN_USE, ErrorCode.ADM_TYPE_IN_USE)


def system_locked() -> ResourceConflict:
    return ResourceConflict(SYSTEM_LOCKED, ErrorCode.ADM_SYSTEM_TYPE_LOCKED)


def stage_pre_filled() -> ResourceConflict:
    return ResourceConflict(
        STAGE_PRE_FILLED, ErrorCode.ADM_STAGE_TYPE_PRE_FILLED
    )


def too_many_topics(maximum: int) -> BusinessRuleViolation:
    return BusinessRuleViolation(
        TOO_MANY_TOPICS.format(max=maximum),
        ErrorCode.ADM_TOO_MANY_TOPICS,
        params={'max': maximum},
    )


def unknown_type(key: str) -> BusinessRuleViolation:
    return BusinessRuleViolation(
        UNKNOWN_TYPE.format(key=key),
        ErrorCode.EVT_UNKNOWN_TYPE,
        params={'key': key},
    )
