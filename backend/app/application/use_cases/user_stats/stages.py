"""The statistics stages (R-023, ADR-0029).

A stage is each interview type in the admins' order, then offer, then
denied, whether or not the user has events in them. An archived interview
type is a stage only while the user has events of it: it leaves the picker,
never the events that use it. A former note or feedback is an interview of
type unknown (ADR-0020), so it counts in the ``unknown`` stage. The owner:
"with this type we can migrate current steps definitions and still have the
statistics per steps".
"""

from collections.abc import Collection, Sequence

from app.core.enums import EventType
from app.domain.repositories.user_statistic_repository import (
    InterviewTypeStage,
    Stage,
)


def stages(
    interview_types: Sequence[InterviewTypeStage], present: Collection[Stage]
) -> tuple[Stage, ...]:
    """The stages of one answer: ``interview_types`` in order (an archived
    one only when ``present`` holds it), then offer, then denied."""
    return (
        *(
            (EventType.INTERVIEW, row['key'])
            for row in interview_types
            if not row['archived']
            or (EventType.INTERVIEW, row['key']) in present
        ),
        (EventType.OFFER, None),
        (EventType.DENIED, None),
    )
