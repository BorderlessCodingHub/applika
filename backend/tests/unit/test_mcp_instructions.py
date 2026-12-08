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
    # Numbered as they stand: no gap where the reports part was.
    assert '## 6. Closing and reopening' in text
    assert '## 7. Common workflows' in text
    assert '## 8.' not in text


def test_the_sections_run_without_a_gap_for_every_caller():
    for has_reports in (False, True):
        for has_cvs in (False, True):
            caller = replace(_caller(has_reports), has_cvs=has_cvs)
            text = build_instructions(caller)
            numbers = [
                int(line.split('.')[0].removeprefix('## '))
                for line in text.splitlines()
                if line.startswith('## ') and line[3].isdigit()
            ]
            assert numbers == list(range(1, len(numbers) + 1)), numbers
            assert numbers[-1] == 5 + has_reports + 2 + has_cvs


def test_the_reports_part_always_ask_never_force():
    text = build_instructions(_caller(True))
    assert '## 6. Interview reports — always ask, never force' in text
    assert '## 7. Closing and reopening' in text
    assert 'ask for it every time' in text
    # Skipping is offered with every ask, not only an interview's (R-029).
    opening = text.split('## 6. Interview reports')[1].split('\n- ')[0]
    assert 'offer to skip it in the same question' in opening
    assert 'never invent report content' in text
    # A report later works on a closed or archived application (D2).
    assert 'never reopen one\n  just to report a stage' in text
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


def test_admin_typed_names_stay_one_table_cell():
    odd = replace(
        _caller(True),
        interview_types=(
            McpInterviewType(
                'panel', 'Panel | live\ncoding', 'Painel', 'other'
            ),
        ),
    )
    text = build_instructions(odd)
    assert (
        '| `panel` | Panel \\| live coding | Painel | `other` (stage_name '
        'required) |' in text
    )


def test_without_a_caller_the_table_points_to_the_guide():
    text = build_instructions(None)
    assert 'interview-types' not in text
    assert 'Call `guide` to see the interview types.' in text
