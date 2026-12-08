"""The server's instructions per caller (ADR-0029, R-029, R-030): the
reports part only with ``interview_reports``, the interview type table
from the managed list on every request."""

from dataclasses import replace
from datetime import UTC, datetime

from app.application.dto.user import UserDTO
from app.application.use_cases.mcp_tokens.authenticate import McpPrincipal
from app.core.mcp_scopes import McpScope
from app.presentation.mcp.auth import McpCaller, McpInterviewType
from app.presentation.mcp.instructions import build_instructions

TYPES = (
    McpInterviewType('unknown', 'Unknown', 'Desconhecido', 'other'),
    McpInterviewType('technical', 'Technical', 'Técnica', 'technical'),
    McpInterviewType(
        'pair_programming', 'Pair programming', 'Par', 'technical'
    ),
)


def _caller(has_reports: bool) -> McpCaller:
    user = UserDTO(
        id=1, username='u', email='u@u.com', created_at=datetime.now(UTC)
    )
    return McpCaller(
        McpPrincipal(user, 9, frozenset(McpScope)),
        has_cvs=False,
        has_reports=has_reports,
        interview_types=TYPES,
        stage_types=('technical', 'final', 'other') if has_reports else (),
    )


def test_the_reports_part_is_cut_without_the_feature():
    text = build_instructions(_caller(False))
    assert '## 6. Interview reports' not in text
    assert 'pending_report' not in text
    assert 'occurred' not in text
    assert 'EVT-1017' not in text
    assert 'reports:start' not in text
    assert 'reports:end' not in text
    assert '## 7. Closing and reopening' in text
    assert '## 8. Common workflows' in text


def test_the_reports_part_always_ask_never_force():
    text = build_instructions(_caller(True))
    assert '## 6. Interview reports — always ask, never force' in text
    assert 'ask for it every time' in text
    assert 'Offer to skip in the same sentence' in text
    assert 'never invent report content' in text
    # The refusal covers any unanswered last stage, not only not_yet.
    assert '`pending`: it happened' in text
    assert 'REFUSE' in text
    assert 'stage_type` is one of `technical`, `final`, `other`.' in text
    assert 'reports:start' not in text


def test_the_type_table_comes_from_the_caller_on_every_request():
    with_reports = build_instructions(_caller(True))
    assert (
        '| `pair_programming` | Pair programming | Par | `technical` |'
        in with_reports
    )
    assert (
        '| `unknown` | Unknown | Desconhecido | `other` (stage_name required) |'
        in (with_reports)
    )
    without = build_instructions(_caller(False))
    assert '| `technical` | Technical | Técnica |' in without
    assert 'pre-fills stage' not in without
    # An admin's new type shows at once: the table is the caller's.
    added = replace(
        _caller(False),
        interview_types=(
            *TYPES,
            McpInterviewType('panel', 'Panel', 'Painel', 'other'),
        ),
    )
    assert '| `panel` | Panel | Painel |' in build_instructions(added)


def test_without_a_caller_the_table_points_to_the_guide():
    text = build_instructions(None)
    assert 'interview-types' not in text
    assert 'Call `guide` to see the interview types.' in text
