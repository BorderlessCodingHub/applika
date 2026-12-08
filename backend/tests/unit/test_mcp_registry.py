"""The MCP tool registry (ADR-0028): the 25 CLI-parity tools and ``guide``
(amendment 1), exactly one scope each, listed by scope and ``cvs``, refused outside them, with the
hints AI apps read; and the instructions built per caller."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from mcp import types
from pydantic import BaseModel

from app.application.dto.user import UserDTO
from app.application.use_cases.mcp_tokens.authenticate import McpPrincipal
from app.core.mcp_scopes import McpScope
from app.lib.types import SnowflakeID
from app.presentation.mcp.auth import McpCaller, McpInterviewType
from app.presentation.mcp.instructions import build_instructions
from app.presentation.mcp.registry import (
    REPORT_FIELDS,
    McpTool,
    ToolRegistry,
    any_of_output,
    json_result,
    list_output,
    without_report_fields,
)
from app.presentation.mcp.server import registry
from app.presentation.mcp.tools.common import NoInput, item_ids_optional
from app.presentation.mcp.tools.guide import TIP, TIP_KEY, with_guide_tip
from app.presentation.schemas.platform import PlatformOut

READ = {
    'guide',
    'whoami',
    'list_platforms',
    'search_companies',
    'list_applications',
    'get_application',
    'list_timeline',
    'list_cycles',
}
WRITE = {
    'create_platform',
    'create_application',
    'edit_application',
    'finalize_application',
    'reopen_application',
    'add_timeline_event',
    'edit_timeline_event',
}
DELETE = {'delete_timeline_event'}
CV_READ = {
    'list_cvs',
    'get_cv',
    'download_cv',
    'get_application_cv',
    'download_application_cv',
    'diff_application_cv',
}
CV_WRITE = {
    'create_cv',
    'edit_cv',
    'create_application_cv',
    'edit_application_cv',
}
CV_DELETE = {'delete_cv', 'delete_application_cv'}
ALL = READ | WRITE | DELETE | CV_READ | CV_WRITE | CV_DELETE

FULL = frozenset(McpScope)
READ_WRITE = frozenset({McpScope.READ, McpScope.WRITE})
READ_ONLY = frozenset({McpScope.READ})


def caller(scopes=FULL, has_cvs=True) -> McpCaller:
    user = UserDTO(
        id=1,
        username='user',
        email='user@user.com',
        created_at=datetime.now(UTC),
    )
    return McpCaller(McpPrincipal(user, 9, frozenset(scopes)), has_cvs)


def _names(tools) -> set[str]:
    return {tool.name for tool in tools}


def test_there_are_the_25_cli_tools_and_three_more():
    # guide, create_platform and list_cycles (ADR-0028 amendments 1-3).
    assert len(registry.tools) == 28
    assert _names(registry.tools) == ALL


def test_the_guide_is_offered_to_every_token_and_says_when_to_call_it():
    guide = registry.get('guide')
    assert guide is not None
    assert registry.tools[0] is guide
    assert guide.scope is McpScope.READ
    assert guide.needs_cvs is False
    assert guide.annotations().readOnlyHint is True
    assert guide.input_schema()['properties'] == {}
    assert 'instructions on how to use this Applika MCP server' in (
        guide.description
    )
    assert 'Whenever you are unsure which tool to call' in guide.description
    assert 'it will guide you' in guide.description
    for scopes in (READ_ONLY, READ_WRITE, FULL):
        for has_cvs in (False, True):
            assert guide in registry.visible(caller(scopes, has_cvs))


def test_every_answer_but_the_guides_carries_the_guide_tip():
    answer = json_result({'ok': True})
    tipped = with_guide_tip('whoami', answer)
    assert tipped.meta == {TIP_KEY: TIP}
    assert tipped.model_dump(by_alias=True, exclude_none=True)['_meta'] == {
        TIP_KEY: TIP
    }
    assert '`guide`' in TIP
    assert tipped.content == [
        *answer.content,
        types.TextContent(type='text', text=TIP),
    ]
    assert len(answer.content) == 1
    assert answer.meta is None
    assert with_guide_tip('guide', answer) is answer
    refused = registry.refusal(caller(READ_ONLY, False), 'create_application')
    assert refused is not None
    assert with_guide_tip('create_application', refused).meta == {TIP_KEY: TIP}
    kept = answer.model_copy(update={'meta': {'other/key': 1}})
    assert with_guide_tip('whoami', kept).meta == {'other/key': 1, TIP_KEY: TIP}


def test_each_tool_has_exactly_one_scope():
    by_scope = {
        scope: {tool.name for tool in registry.tools if tool.scope is scope}
        for scope in McpScope
    }
    assert by_scope[McpScope.READ] == READ | CV_READ
    assert by_scope[McpScope.WRITE] == WRITE | CV_WRITE
    assert by_scope[McpScope.DELETE] == DELETE | CV_DELETE
    assert sum(len(names) for names in by_scope.values()) == 28


def test_only_the_cv_tools_need_cvs():
    needs = {tool.name for tool in registry.tools if tool.needs_cvs}
    assert needs == CV_READ | CV_WRITE | CV_DELETE


@pytest.mark.parametrize(
    ('scopes', 'has_cvs', 'expected'),
    [
        (READ_ONLY, False, READ),
        (READ_WRITE, False, READ | WRITE),
        (FULL, False, READ | WRITE | DELETE),
        (READ_ONLY, True, READ | CV_READ),
        (READ_WRITE, True, READ | WRITE | CV_READ | CV_WRITE),
        (FULL, True, ALL),
        (
            frozenset({McpScope.READ, McpScope.DELETE}),
            True,
            READ | CV_READ | DELETE | CV_DELETE,
        ),
    ],
)
def test_the_list_follows_scope_and_cvs(scopes, has_cvs, expected):
    assert _names(registry.visible(caller(scopes, has_cvs))) == expected


@pytest.mark.parametrize('name', sorted(ALL))
def test_a_tool_outside_the_scope_is_refused_with_auth_1052(name):
    tool = registry.get(name)
    assert tool is not None
    held = frozenset(McpScope) - {tool.scope} | (
        {McpScope.READ} if tool.scope is not McpScope.READ else set()
    )
    refused = registry.refusal(caller(held, True), name)
    assert refused is not None
    assert refused.isError is True
    assert refused.structuredContent is not None
    assert refused.structuredContent['code'] == 'AUTH-1052'
    assert 'Profile > MCP' in refused.structuredContent['detail']


@pytest.mark.parametrize('name', sorted(CV_READ | CV_WRITE | CV_DELETE))
def test_a_cv_tool_without_cvs_is_an_unknown_tool(name):
    refused = registry.refusal(caller(FULL, False), name)
    assert refused is not None
    assert refused.structuredContent == {
        'detail': 'Not Found',
        'code': 'GEN-1001',
    }


def test_an_unknown_tool_is_not_found_whatever_the_scope():
    refused = registry.refusal(caller(FULL, True), 'drop_database')
    assert refused is not None
    assert refused.structuredContent == {
        'detail': 'Not Found',
        'code': 'GEN-1001',
    }
    assert registry.refusal(caller(FULL, True), 'whoami') is None


def test_hints_read_only_and_destructive():
    for tool in registry.tools:
        annotations = tool.as_mcp().annotations
        assert annotations is not None
        assert annotations.openWorldHint is False
        if tool.scope is McpScope.READ:
            assert annotations.readOnlyHint is True
            assert annotations.destructiveHint is None
        else:
            assert annotations.readOnlyHint is False
            assert annotations.destructiveHint is (
                tool.scope is McpScope.DELETE
            )


def test_every_schema_is_a_valid_json_schema_object():
    for tool in registry.tools:
        mcp_tool = tool.as_mcp()
        Draft202012Validator.check_schema(mcp_tool.inputSchema)
        assert mcp_tool.inputSchema['type'] == 'object', tool.name
        assert mcp_tool.inputSchema.get('additionalProperties') is False
        if mcp_tool.outputSchema is not None:
            Draft202012Validator.check_schema(mcp_tool.outputSchema)
            assert mcp_tool.outputSchema['type'] == 'object', tool.name
    # Text answers (Markdown, a PDF, a diff, the guide) have no schema.
    text_answers = {
        tool.name for tool in registry.tools if tool.output_schema is None
    }
    assert text_answers == {
        'guide',
        'download_cv',
        'download_application_cv',
        'diff_application_cv',
    }


def test_cv_item_ids_are_optional_in_the_published_schema():
    tool = registry.get('create_cv')
    assert tool is not None
    schema = tool.as_mcp().inputSchema
    assert 'id' not in schema['$defs']['ExperienceIn'].get('required', [])
    assert 'company' in schema['$defs']['ExperienceIn']['required']
    assert item_ids_optional({'type': 'object'}) == {'type': 'object'}


def test_a_list_result_is_wrapped_and_validates_its_schema():
    platforms = [
        PlatformOut(
            id=SnowflakeID(1), name='LinkedIn', url=None, is_public=True
        )
    ]
    result = json_result(platforms)
    assert result.structuredContent == {
        'result': [
            {'id': '1', 'name': 'LinkedIn', 'url': None, 'is_public': True}
        ]
    }
    block = result.content[0]
    assert isinstance(block, types.TextContent)
    assert block.text == (
        '[{"id": "1", "name": "LinkedIn", "url": null, "is_public": true}]'
    )
    Draft202012Validator(list_output(PlatformOut)).validate(
        result.structuredContent
    )


def test_any_of_output_merges_definitions():
    schema = any_of_output(PlatformOut, NoInput)
    assert schema['type'] == 'object'
    assert len(schema['anyOf']) == 2


async def _noop(ctx, args):  # pragma: no cover - never called
    return {}


def test_duplicate_tool_names_are_refused():
    tool = McpTool(
        name='twice',
        title='Twice',
        description='',
        scope=McpScope.READ,
        input_model=NoInput,
        handler=_noop,
    )
    with pytest.raises(ValueError, match='twice'):
        ToolRegistry([tool, tool])


def test_instructions_show_the_cv_part_only_to_cvs_users():
    with_cvs = build_instructions(caller(FULL, True))
    without = build_instructions(caller(FULL, False))
    assert '## 8. CVs' in with_cvs
    assert 'create_cv' in with_cvs
    assert '## 8. CVs' not in without
    assert 'create_cv' not in without
    assert 'cvs:start' not in with_cvs + without
    assert 'whoami' in without


def test_the_instructions_point_at_the_guide():
    assert '`guide`' in build_instructions(None)


def test_instructions_name_the_scope_and_what_is_missing():
    read_only = build_instructions(caller(READ_ONLY, False))
    assert 'Scope: `read`.' in read_only
    assert '`write`, `delete` are not offered' in read_only
    assert 'Profile > MCP' in read_only
    full = build_instructions(caller(FULL, False))
    assert 'Scope: `read`, `write`, `delete`.' in full
    assert 'are not offered' not in full


def test_instructions_carry_no_personal_data():
    text = build_instructions(caller(FULL, True))
    assert 'user@user.com' not in text
    assert 'username=' not in text
    assert build_instructions(None).startswith('# Applika MCP server')


class _Request:
    def __init__(self, state: object) -> None:
        self.state = state


class _Context:
    def __init__(self, request: object) -> None:
        self.request = request


class _Server:
    def __init__(self, request: object) -> None:
        self.request_context = _Context(request)


def test_a_request_without_a_caller_is_an_error():
    from types import SimpleNamespace

    from app.presentation.mcp.server import request_caller

    with pytest.raises(RuntimeError, match='without a caller'):
        request_caller(_Server(_Request(SimpleNamespace())))  # ty: ignore[invalid-argument-type]
    with pytest.raises(RuntimeError, match='without a caller'):
        request_caller(_Server(None))  # ty: ignore[invalid-argument-type]
    good = caller()
    found = request_caller(
        _Server(_Request(SimpleNamespace(mcp_principal=good)))  # ty: ignore[invalid-argument-type]
    )
    assert found is good


async def test_the_route_refuses_while_the_session_manager_is_not_running():
    from app.presentation.mcp.server import McpRuntime, mcp_server

    runtime = McpRuntime(mcp_server)

    async def _receive():  # pragma: no cover - never awaited
        return {}

    async def _send(message):  # pragma: no cover - never awaited
        return None

    with pytest.raises(RuntimeError, match='not running'):
        await runtime.handle({'type': 'http'}, _receive, _send)


# --- per-caller schemas (ADR-0029, R-030) ----------------------------------------


def _reports_caller(has_reports: bool) -> McpCaller:
    base = caller()
    return replace(
        base,
        has_reports=has_reports,
        interview_types=(
            McpInterviewType('unknown', 'Unknown', 'Desconhecido', 'other'),
            McpInterviewType('panel', 'Panel', 'Painel', 'other'),
        ),
        stage_types=('technical', 'other') if has_reports else (),
    )


def _string_branch(prop: dict) -> dict:
    return next(
        b for b in prop.get('anyOf', [prop]) if b.get('type') == 'string'
    )


def test_the_type_enums_come_from_the_callers_rows():
    add = registry.get('add_timeline_event')
    assert add is not None
    schema = add.input_schema(_reports_caller(True))
    assert _string_branch(schema['properties']['interview_type'])['enum'] == [
        'unknown',
        'panel',
    ]
    stage = schema['$defs']['StageReportIn']['properties']['stage_type']
    assert _string_branch(stage)['enum'] == ['technical', 'other']
    # Without a caller (as built), no enum: the server accepts any active
    # key, the enum only guides.
    plain = add.input_schema()
    assert 'enum' not in _string_branch(plain['properties']['interview_type'])


def test_the_report_fields_are_stripped_without_the_feature():
    for name in (
        'add_timeline_event',
        'edit_timeline_event',
        'finalize_application',
    ):
        tool = registry.get(name)
        assert tool is not None
        schema = tool.input_schema(_reports_caller(False))
        assert not REPORT_FIELDS & set(schema['properties']), name
        assert not any('Report' in d for d in schema.get('$defs', {})), name
        output = tool.output_schema_for(_reports_caller(False))
        assert output is not None
        assert 'pending_reports' not in str(output), name
        assert 'report_status' not in str(output), name
        full = tool.input_schema(_reports_caller(True))
        assert 'report' in full['properties'], name


def test_answers_drop_the_report_fields_key_for_key():
    payload = {
        'id': '1',
        'occurred': None,
        'report': None,
        'nested': [{'report_status': None, 'kept': 1}],
    }
    assert without_report_fields(payload) == {
        'id': '1',
        'nested': [{'kept': 1}],
    }


# The reports guidance a description may carry (R-030).
_GUIDANCE = ('occurred', 'pending_report', 'evt-1017', 'report')


def test_report_guidance_is_in_descriptions_for_reports_users_only():
    without = _reports_caller(False)
    for tool in registry.tools:
        text = (tool.as_mcp(without).description or '').lower()
        assert not any(word in text for word in _GUIDANCE), tool.name
    with_reports = _reports_caller(True)
    noted = {
        tool.name
        for tool in registry.tools
        if 'interview reports' in (tool.as_mcp(with_reports).description or '')
    }
    assert noted == {
        'add_timeline_event',
        'edit_timeline_event',
        'finalize_application',
    }
    add = registry.get('add_timeline_event')
    assert add is not None
    assert 'EVT-1017' in (add.as_mcp(with_reports).description or '')


# What a schema's own descriptions may not say to a user without reports.
_SCHEMA_GUIDANCE = (*_GUIDANCE, 'pending', 'stage', 'happened')


def _descriptions(node: Any) -> list[str]:
    """Every ``description`` a JSON schema carries, nested ones too."""
    if isinstance(node, list):
        return [text for item in node for text in _descriptions(item)]
    if not isinstance(node, dict):
        return []
    own = node.get('description')
    found = [own] if isinstance(own, str) else []
    return found + [
        text
        for key, value in node.items()
        if key != 'description'
        for text in _descriptions(value)
    ]


def test_schema_descriptions_speak_of_reports_to_reports_users_only():
    """The models' docstrings and field descriptions become the schemas'
    ``description``: the output schema too reads nothing of reports
    without the feature (R-030)."""
    without = _reports_caller(False)
    for tool in registry.tools:
        published = tool.as_mcp(without)
        for schema in (published.inputSchema, published.outputSchema):
            for text in _descriptions(schema):
                lowered = text.lower()
                assert not any(word in lowered for word in _SCHEMA_GUIDANCE), (
                    tool.name,
                    text,
                )
    with_reports = _reports_caller(True)
    for name in (
        'add_timeline_event',
        'edit_timeline_event',
        'finalize_application',
    ):
        tool = registry.get(name)
        assert tool is not None
        output = tool.as_mcp(with_reports).outputSchema
        assert any('no report' in text for text in _descriptions(output)), name


class _ReportNamed(BaseModel):
    report: str | None = None
    occurred: bool | None = None


def test_only_report_tools_lose_fields_named_like_the_reports_ones():
    """A field of another tool that happens to be called ``report`` or
    ``occurred`` stays: only the timeline and close tools carry the
    feature."""
    other = McpTool(
        name='other',
        title='Other',
        description='Not a reports tool.',
        scope=McpScope.READ,
        input_model=_ReportNamed,
        handler=_noop,
        output_schema=_ReportNamed.model_json_schema(),
    )
    without = _reports_caller(False)
    assert not other.strips_reports(without)
    assert {'report', 'occurred'} <= set(
        other.input_schema(without)['properties']
    )
    output = other.output_schema_for(without)
    assert output is not None
    assert 'report' in output['properties']
    tagged = replace(other, report_fields=True)
    assert tagged.strips_reports(without)
    assert not tagged.strips_reports(_reports_caller(True))
    assert not tagged.strips_reports(None)
    assert 'report' not in tagged.input_schema(without)['properties']
