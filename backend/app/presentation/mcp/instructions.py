"""The server's instructions (ADR-0028): applika-cli's skill rewritten for
tools, in ``instructions.md``. The ``initialize`` answer carries them
(``server.py``), and so does the ``guide`` tool, for AI apps that do not
show a server's instructions to the model.

Built per request for its caller: the CV part only with ``cvs``; the
interview reports parts (every block between ``<!-- reports:start -->``
and ``<!-- reports:end -->``) only with ``interview_reports``; the
interview type table (section 5.1) and the report stage type keys from the
managed lists the guard read for this request (ADR-0029), so an admin's
new type shows at once. The ``## N.`` sections are numbered once the parts
are cut, so they run without a gap for every caller.
"""

import itertools
import re
from pathlib import Path

from app.core.enums import SYSTEM_REPORT_STAGE_TYPE
from app.core.mcp_scopes import McpScope
from app.presentation.mcp.auth import McpCaller

_INSTRUCTIONS = (Path(__file__).parent / 'instructions.md').read_text()
_CVS_START = '<!-- cvs:start -->'
_CVS_END = '<!-- cvs:end -->'
_REPORTS_START = '<!-- reports:start -->'
_REPORTS_END = '<!-- reports:end -->'
_REPORTS_PART = re.compile(
    re.escape(_REPORTS_START) + r'\n.*?' + re.escape(_REPORTS_END) + r'\n',
    re.S,
)
_SECTION = re.compile(r'^## \d+\. ', re.M)
_TYPES_TABLE = '<!-- interview-types -->'
_STAGE_TYPES = '<!-- report-stage-types -->'
# Without a caller (the server's own default) there is no list to show.
_NO_TABLE = 'Call `guide` to see the interview types.'

_SCOPE_WORDS = {
    McpScope.READ: 'read your applications, timelines, platforms and companies',
    McpScope.WRITE: 'create, edit, close and reopen',
    McpScope.DELETE: 'delete timeline events, master CVs and application CVs',
}


def _without_cvs_part(text: str) -> str:
    start = text.index(_CVS_START)
    end = text.index(_CVS_END) + len(_CVS_END)
    return text[:start] + text[end:].lstrip('\n')


def _without_reports_part(text: str) -> str:
    return _REPORTS_PART.sub('', text)


def _numbered(text: str) -> str:
    """The ``## N.`` sections numbered 1, 2, … as they stand now."""
    count = itertools.count(1)
    return _SECTION.sub(lambda _: f'## {next(count)}. ', text)


def _cell(text: str) -> str:
    """An admin-typed name as one Markdown table cell: one line, no
    column break."""
    return ' '.join(text.split()).replace('|', '\\|')


def _types_table(caller: McpCaller | None) -> str:
    """Section 5.1: one row per active interview type, in the admins'
    order; with reports, the stage each one pre-fills."""
    if caller is None or not caller.interview_types:
        return _NO_TABLE
    if caller.has_reports:
        lines = [
            '| key | name | Portuguese name | pre-fills stage |',
            '|---|---|---|---|',
        ]
        for row in caller.interview_types:
            stage = f'`{row.stage}`'
            if row.stage == SYSTEM_REPORT_STAGE_TYPE:
                stage += ' (stage_name required)'
            lines.append(
                f'| `{row.key}` | {_cell(row.name_en)} | '
                f'{_cell(row.name_pt_br)} | {stage} |'
            )
        return '\n'.join(lines)
    lines = ['| key | name | Portuguese name |', '|---|---|---|']
    lines += [
        f'| `{row.key}` | {_cell(row.name_en)} | {_cell(row.name_pt_br)} |'
        for row in caller.interview_types
    ]
    return '\n'.join(lines)


def _stage_keys(caller: McpCaller | None) -> str:
    keys = caller.stage_types if caller is not None else ()
    if not keys:
        return f'`{SYSTEM_REPORT_STAGE_TYPE}`'
    return ', '.join(f'`{key}`' for key in keys)


def build_instructions(caller: McpCaller | None) -> str:
    """The CLI skill rewritten for tools: the CV part only for a user with
    ``cvs``, the reports part only for a user with ``interview_reports``,
    the managed types as Applika has them now, and a closing note on what
    this token's scope allows. No personal data."""
    has_cvs = caller is not None and caller.has_cvs
    has_reports = caller is not None and caller.has_reports
    text = _INSTRUCTIONS if has_cvs else _without_cvs_part(_INSTRUCTIONS)
    text = text.replace(_CVS_START + '\n', '').replace(_CVS_END + '\n', '')
    if not has_reports:
        text = _without_reports_part(text)
    text = text.replace(_REPORTS_START + '\n', '').replace(
        _REPORTS_END + '\n', ''
    )
    text = _numbered(text)
    text = text.replace(_TYPES_TABLE, _types_table(caller))
    text = text.replace(_STAGE_TYPES, _stage_keys(caller))
    if caller is None:
        return text
    held = [scope for scope in McpScope if scope in caller.scopes]
    lines = [
        '',
        '## This connection',
        '',
        'Scope: ' + ', '.join(f'`{scope.value}`' for scope in held) + '.',
    ]
    lines += [f'- `{scope.value}`: {_SCOPE_WORDS[scope]}.' for scope in held]
    missing = [scope for scope in McpScope if scope not in caller.scopes]
    if missing:
        lines.append(
            'Tools that need '
            + ', '.join(f'`{scope.value}`' for scope in missing)
            + ' are not offered. The user can create a token with more '
            'access in Applika (Profile > MCP).'
        )
    return text.rstrip('\n') + '\n' + '\n'.join(lines) + '\n'
