"""The MCP tool registry (ADR-0028).

Each tool is ``(name, required_scope, needs_cvs, handler)`` plus its input
model (the REST request schema) and output schema (the REST response
schema). One scope per tool:

- ``tools/list`` shows a tool only when the token holds its scope and the
  tool either does not need ``cvs`` or the user has it;
- ``tools/call`` answers an unknown tool, or a CV tool for a user without
  ``cvs``, with the unknown-route body (``GEN-1001``), and a tool outside
  the scope with ``AUTH-1052``. Only then is the input validated and the
  use case run.

``read`` tools carry ``readOnlyHint``; ``delete`` tools ``destructiveHint``,
so AI apps ask the user first. Results carry the REST JSON body as text and
as ``structuredContent`` (a list is wrapped as ``{"result": [...]}``: the
spec wants an object).

Tools are shown per caller (ADR-0029, :func:`for_caller`): an input's
``interview_type`` and ``stage_type`` list the active managed keys. A
caller without ``interview_reports`` sees none of the feature: the tools
that carry it (``report_fields``) lose the report fields (``occurred``,
``report``, ``pending_report``, ``report_status``, ``pending_reports``)
from their schemas and answers, and no description carries its
``reports_note``.
"""

import base64
import copy
import json
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import redis.asyncio as redis
from mcp import types
from pydantic import AnyUrl, BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.mcp_scopes import McpScope
from app.presentation.mcp.auth import McpCaller
from app.presentation.mcp.deps import deps
from app.presentation.mcp.errors import (
    NOT_FOUND_BODY,
    SCOPE_MISSING_BODY,
    exception_error,
    tool_error,
)


@dataclass(frozen=True)
class ToolContext:
    """What a tool handler acts with: the caller, one database session for
    the call, and the Redis client."""

    caller: McpCaller
    session: AsyncSession
    redis: redis.Redis

    @property
    def user_id(self) -> int:
        return self.caller.user.id


Handler = Callable[[ToolContext, Any], Awaitable[Any]]


@dataclass(frozen=True)
class McpTool:
    name: str
    title: str
    description: str
    scope: McpScope
    input_model: type[BaseModel]
    handler: Handler
    needs_cvs: bool = False
    output_schema: dict[str, Any] | None = None
    # Applied to the raw arguments before validation (e.g. CV item ids).
    prepare: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    # Applied to the published input schema (e.g. ids made optional).
    input_schema_hook: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    # ADR-0029: the tool's schemas and answers carry the report fields,
    # taken out for a caller without ``interview_reports``.
    report_fields: bool = False
    # ADR-0029: the description's interview reports sentences, appended for
    # a caller with ``interview_reports`` only.
    reports_note: str | None = None

    def description_for(self, caller: McpCaller | None = None) -> str:
        if self.reports_note is None or caller is None:
            return self.description
        if not caller.has_reports:
            return self.description
        return f'{self.description} {self.reports_note}'

    def strips_reports(self, caller: McpCaller | None) -> bool:
        """Whether this caller gets the tool without the report fields."""
        return (
            self.report_fields
            and caller is not None
            and (not caller.has_reports)
        )

    def input_schema(self, caller: McpCaller | None = None) -> dict[str, Any]:
        schema = self.input_model.model_json_schema()
        if self.input_schema_hook is not None:
            schema = self.input_schema_hook(schema)
        return for_caller(
            schema, caller, enums=True, strip=self.strips_reports(caller)
        )

    def output_schema_for(
        self, caller: McpCaller | None = None
    ) -> dict[str, Any] | None:
        if self.output_schema is None:
            return None
        return for_caller(
            self.output_schema,
            caller,
            enums=False,
            strip=self.strips_reports(caller),
        )

    def annotations(self) -> types.ToolAnnotations:
        if self.scope is McpScope.READ:
            return types.ToolAnnotations(
                title=self.title, readOnlyHint=True, openWorldHint=False
            )
        return types.ToolAnnotations(
            title=self.title,
            readOnlyHint=False,
            destructiveHint=self.scope is McpScope.DELETE,
            openWorldHint=False,
        )

    def as_mcp(self, caller: McpCaller | None = None) -> types.Tool:
        return types.Tool(
            name=self.name,
            title=self.title,
            description=self.description_for(caller),
            inputSchema=self.input_schema(caller),
            outputSchema=self.output_schema_for(caller),
            annotations=self.annotations(),
        )


# --- per-caller schemas (ADR-0029) ----------------------------------------------

# The fields of the interview reports feature, in inputs and answers.
REPORT_FIELDS = frozenset({
    'occurred',
    'report',
    'pending_report',
    'report_status',
    'pending_reports',
})


def _set_enum(prop: dict[str, Any], keys: Sequence[str]) -> None:
    """``keys`` as the string branch's enum (``str`` or ``str | None``)."""
    branches = prop.get('anyOf', [prop])
    for branch in branches:
        if isinstance(branch, dict) and branch.get('type') == 'string':
            branch['enum'] = list(keys)


def _refs(node: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(node, dict):
        ref = node.get('$ref')
        if isinstance(ref, str) and ref.startswith('#/$defs/'):
            found.add(ref.removeprefix('#/$defs/'))
        for value in node.values():
            found |= _refs(value)
    elif isinstance(node, list):
        for value in node:
            found |= _refs(value)
    return found


def _drop_unused_defs(schema: dict[str, Any]) -> None:
    defs = schema.get('$defs')
    if not isinstance(defs, dict):
        return
    while True:
        used = _refs({k: v for k, v in schema.items() if k != '$defs'})
        for definition in defs.values():
            used |= _refs(definition)
        unused = [name for name in defs if name not in used]
        if not unused:
            break
        for name in unused:
            del defs[name]
    if not defs:
        del schema['$defs']


def for_caller(
    schema: dict[str, Any],
    caller: McpCaller | None,
    enums: bool,
    strip: bool = False,
) -> dict[str, Any]:
    """``schema`` as this caller sees it: without the report fields when
    ``strip`` (a report tool, a user without ``interview_reports``); on an
    input (``enums``), the active interview types (and, with reports, stage
    types) as the enums of ``interview_type`` and ``stage_type``. No
    caller: as built."""
    if caller is None:
        return schema
    schema = copy.deepcopy(schema)
    type_keys = [row.key for row in caller.interview_types]

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        props = node.get('properties')
        if isinstance(props, dict):
            if strip:
                for name in REPORT_FIELDS & props.keys():
                    del props[name]
                required = node.get('required')
                if isinstance(required, list):
                    node['required'] = [
                        name for name in required if name not in REPORT_FIELDS
                    ]
            if enums and type_keys and 'interview_type' in props:
                _set_enum(props['interview_type'], type_keys)
            if enums and caller.stage_types and 'stage_type' in props:
                _set_enum(props['stage_type'], caller.stage_types)
        for value in node.values():
            walk(value)

    walk(schema)
    _drop_unused_defs(schema)
    return schema


def without_report_fields(payload: Any) -> Any:
    """A REST answer with the report fields taken out (a caller without
    ``interview_reports`` gets today's answers, key for key)."""
    if isinstance(payload, list):
        return [without_report_fields(item) for item in payload]
    if isinstance(payload, dict):
        return {
            key: without_report_fields(value)
            for key, value in payload.items()
            if key not in REPORT_FIELDS
        }
    return payload


# --- results -----------------------------------------------------------------


def to_json(value: Any) -> Any:
    """The JSON the REST route answers for ``value``: models as FastAPI
    serializes a ``response_model`` (``mode='json'``, aliases)."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode='json', by_alias=True)
    if isinstance(value, (list, tuple)):
        return [to_json(item) for item in value]
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    return value


def json_result(
    value: Any, drop_report_fields: bool = False
) -> types.CallToolResult:
    """The REST body as text, and as ``structuredContent`` (an object; a
    list becomes ``{"result": [...]}``)."""
    payload = to_json(value)
    if drop_report_fields:
        payload = without_report_fields(payload)
    structured = payload if isinstance(payload, dict) else {'result': payload}
    return types.CallToolResult(
        content=[
            types.TextContent(
                type='text', text=json.dumps(payload, ensure_ascii=False)
            )
        ],
        structuredContent=structured,
        isError=False,
    )


def markdown_result(content: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type='text', text=content)],
        isError=False,
    )


def pdf_result(content: bytes, filename: str) -> types.CallToolResult:
    """A PDF as an embedded resource, ``application/pdf``, base64."""
    return types.CallToolResult(
        content=[
            types.EmbeddedResource(
                type='resource',
                resource=types.BlobResourceContents(
                    uri=AnyUrl(f'applika://files/{quote(filename)}'),
                    mimeType='application/pdf',
                    blob=base64.b64encode(content).decode('ascii'),
                ),
            )
        ],
        isError=False,
    )


# --- output schemas ------------------------------------------------------------


def _serialization_schema(model: type[BaseModel]) -> dict[str, Any]:
    return model.model_json_schema(mode='serialization')


def object_output(model: type[BaseModel]) -> dict[str, Any]:
    return _serialization_schema(model)


def list_output(model: type[BaseModel]) -> dict[str, Any]:
    """``{"result": [<model>]}``, with the model's ``$defs`` at the root."""
    item = _serialization_schema(model)
    defs = item.pop('$defs', None)
    schema: dict[str, Any] = {
        'type': 'object',
        'properties': {'result': {'type': 'array', 'items': item}},
        'required': ['result'],
    }
    if defs:
        schema['$defs'] = defs
    return schema


def any_of_output(*models: type[BaseModel]) -> dict[str, Any]:
    """One of several REST bodies (``add_timeline_event`` answers the event,
    or the application it closed)."""
    defs: dict[str, Any] = {}
    options = []
    for model in models:
        option = _serialization_schema(model)
        defs.update(option.pop('$defs', {}))
        options.append(option)
    schema: dict[str, Any] = {'type': 'object', 'anyOf': options}
    if defs:
        schema['$defs'] = defs
    return schema


DELETED_OUTPUT: dict[str, Any] = {
    'type': 'object',
    'properties': {'deleted': {'type': 'boolean', 'const': True}},
    'required': ['deleted'],
}


def deleted() -> dict[str, Any]:
    """A REST 204 has no body; a tool answers ``{"deleted": true}``."""
    return {'deleted': True}


# --- the registry ---------------------------------------------------------------


def _check_unique(tools: Sequence[McpTool]) -> None:
    names = [tool.name for tool in tools]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        raise ValueError(f'Duplicate MCP tool names: {sorted(duplicates)}')


class ToolRegistry:
    def __init__(self, tools: Iterable[McpTool]) -> None:
        self.tools: tuple[McpTool, ...] = tuple(tools)
        _check_unique(self.tools)
        self._by_name = {tool.name: tool for tool in self.tools}

    def get(self, name: str) -> McpTool | None:
        return self._by_name.get(name)

    def visible(self, caller: McpCaller) -> list[McpTool]:
        """The tools this caller's scope and ``cvs`` feature allow."""
        return [
            tool
            for tool in self.tools
            if tool.scope in caller.scopes
            and (caller.has_cvs or not tool.needs_cvs)
        ]

    def refusal(
        self, caller: McpCaller, name: str
    ) -> types.CallToolResult | None:
        """Why this caller may not run ``name``, or None when it may."""
        tool = self._by_name.get(name)
        if tool is None or (tool.needs_cvs and not caller.has_cvs):
            return tool_error(dict(NOT_FOUND_BODY))
        if tool.scope not in caller.scopes:
            return tool_error(dict(SCOPE_MISSING_BODY))
        return None

    async def call(
        self, caller: McpCaller, name: str, arguments: dict[str, Any] | None
    ) -> types.CallToolResult:
        refused = self.refusal(caller, name)
        if refused is not None:
            return refused
        tool = self._by_name[name]
        raw = dict(arguments or {})
        if tool.prepare is not None:
            raw = tool.prepare(raw)
        try:
            args = tool.input_model.model_validate(raw)
        except ValidationError as exc:
            return exception_error(exc, tool.name)
        async with deps.session_factory() as session:
            context = ToolContext(
                caller=caller, session=session, redis=deps.redis_factory()
            )
            try:
                output = await tool.handler(context, args)
            except Exception as exc:
                await session.rollback()
                return exception_error(exc, tool.name)
        if isinstance(output, types.CallToolResult):
            return output
        return json_result(
            output, drop_report_fields=tool.strips_reports(caller)
        )
