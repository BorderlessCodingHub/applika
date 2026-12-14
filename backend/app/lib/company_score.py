"""The Applika score (ADR-0032): how often a company closes a process with
an answer, 0 to 100.

A process is concluded by an offer or by a denial that is not "ghosted".
An application still waiting and younger than ``WAITING_DAYS`` does not
count yet. ``PRIOR`` applications at the platform's average are added, so a
company with little data stays near the average.
"""

WAITING_DAYS = 30
PRIOR = 10


def company_score(concluded: int, counted: int, average: float) -> int:
    """``average`` is the share concluded across every company (0..1)."""
    return round(100 * (concluded + PRIOR * average) / (counted + PRIOR))
