"""Annotation and pagination rules.

Anchors: MCP best practices recommend annotations (readOnlyHint,
destructiveHint, idempotentHint, openWorldHint) to help clients reason
about tool behavior, and pagination on any tool that lists resources.
"""

from __future__ import annotations

from collections.abc import Iterator

from agent_xray_mcp.models import Issue, Severity, Tool
from agent_xray_mcp.rules.base import Rule, register

_LIST_VERBS = {"list", "search", "find", "query"}
_DESTRUCTIVE_VERBS = {"delete", "remove", "drop", "purge", "destroy", "cancel"}


def _first_verb(tool: Tool) -> str | None:
    parts = tool.name.split("_")
    if len(parts) >= 2 and parts[1].isalpha():
        return parts[1]
    if parts:
        return parts[0]
    return None


@register
class MissingAnnotations(Rule):
    id = "annotations/missing"
    severity = Severity.MINOR
    description = "Tool should provide MCP behavior annotations"

    def check(self, tool: Tool) -> Iterator[Issue]:
        ann = tool.annotations
        if ann is None or all(
            getattr(ann, f) is None
            for f in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
        ):
            yield self.issue(
                tool,
                "No behavior annotations declared",
                fix=(
                    "Add at minimum 'readOnlyHint' and 'destructiveHint'. Clients use "
                    "these to decide whether to ask the user before invoking."
                ),
            )


@register
class DestructiveWithoutHint(Rule):
    id = "annotations/destructive_without_hint"
    severity = Severity.MAJOR
    description = "Destructive-sounding tools must declare destructiveHint"

    def check(self, tool: Tool) -> Iterator[Issue]:
        verb = _first_verb(tool)
        if verb and verb.lower() in _DESTRUCTIVE_VERBS:
            ann = tool.annotations
            if ann is None or ann.destructiveHint is not True:
                yield self.issue(
                    tool,
                    f"Tool name implies destruction ('{verb}') but destructiveHint is not true",
                    fix=(
                        "Set annotations.destructiveHint=true so clients can prompt the user "
                        "for confirmation before calling."
                    ),
                )


@register
class ListWithoutPagination(Rule):
    id = "pagination/list_without_limit"
    severity = Severity.MAJOR
    description = "List/search tools should accept a 'limit' parameter"

    def check(self, tool: Tool) -> Iterator[Issue]:
        verb = _first_verb(tool)
        if not verb or verb.lower() not in _LIST_VERBS:
            return
        if not tool.inputSchema:
            return
        props = tool.inputSchema.get("properties") or {}
        param_names = {n.lower() for n in props.keys()}
        if not (param_names & {"limit", "max_results", "page_size", "count", "top"}):
            yield self.issue(
                tool,
                "List/search tool has no limit/page_size/max_results parameter",
                fix=(
                    "Add a 'limit' parameter (default 20 to 50) and return pagination "
                    "metadata. Unbounded list tools blow the context window on real data."
                ),
            )
