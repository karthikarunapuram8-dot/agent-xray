"""Naming rules.

Anchors: MCP best practices say tool names should use snake_case, start
with an action verb, and include a service prefix to avoid collisions
with other servers in the same agent context.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator

from agent_xray_mcp.models import Issue, Severity, Tool, ToolCatalog
from agent_xray_mcp.rules.base import Rule, register

# Action verbs the MCP guide explicitly calls out as good starters.
_ACTION_VERBS = {
    "get",
    "list",
    "search",
    "find",
    "create",
    "update",
    "delete",
    "remove",
    "add",
    "fetch",
    "read",
    "write",
    "send",
    "set",
    "post",
    "patch",
    "approve",
    "reject",
    "cancel",
    "submit",
    "query",
    "count",
    "describe",
    "check",
    "validate",
}

# Generic verbs that are red flags: they signal an overloaded "do everything" tool.
_GENERIC_VERBS = {"run", "execute", "process", "handle", "do", "manage", "invoke", "call"}

_SNAKE_CASE_RE = re.compile(r"^[a-z][a-z0-9_]*$")


@register
class NotSnakeCase(Rule):
    id = "naming/not_snake_case"
    severity = Severity.MAJOR
    description = "Tool name should be snake_case"

    def check(self, tool: Tool) -> Iterator[Issue]:
        if not _SNAKE_CASE_RE.match(tool.name):
            yield self.issue(
                tool,
                f"Tool name '{tool.name}' is not snake_case",
                fix="Rename to lowercase_with_underscores, e.g. 'send_message' not 'sendMessage'",
            )


@register
class MissingServicePrefix(Rule):
    id = "naming/missing_service_prefix"
    severity = Severity.MAJOR
    description = "Tool name should include a service prefix to avoid collisions"

    def check(self, tool: Tool) -> Iterator[Issue]:
        if not _SNAKE_CASE_RE.match(tool.name):
            return  # Let the snake_case rule handle this
        parts = tool.name.split("_")
        if len(parts) < 2:
            yield self.issue(
                tool,
                f"Tool name '{tool.name}' has no service prefix",
                fix=(
                    "Prefix with the service name, e.g. 'slack_send_message' rather than "
                    "'send_message'. Agents often run multiple MCP servers."
                ),
            )


@register
class NoActionVerb(Rule):
    id = "naming/no_action_verb"
    severity = Severity.MAJOR
    description = "Tool name should start with an action verb"

    def check(self, tool: Tool) -> Iterator[Issue]:
        if not _SNAKE_CASE_RE.match(tool.name):
            return
        parts = tool.name.split("_")
        # Service prefix is typically first, so check the verb-position word too.
        candidates = {parts[0]}
        if len(parts) >= 2:
            candidates.add(parts[1])
        if not candidates & _ACTION_VERBS and not candidates & _GENERIC_VERBS:
            yield self.issue(
                tool,
                f"Tool name '{tool.name}' does not start with a recognized action verb",
                fix=(
                    "Start with a verb like get, list, search, create, update, send. "
                    "Names that read as nouns are harder for the model to select correctly."
                ),
            )


@register
class DuplicateWithinCatalog(Rule):
    id = "naming/duplicate_within_catalog"
    severity = Severity.CRITICAL
    description = "Tool names must be unique within a server catalog"

    def __init__(self) -> None:
        self._duplicates: set[str] = set()

    def set_catalog(self, catalog: ToolCatalog) -> None:
        counts = Counter(t.name for t in catalog.tools)
        self._duplicates = {name for name, count in counts.items() if count > 1}

    def check(self, tool: Tool) -> Iterator[Issue]:
        if tool.name in self._duplicates:
            yield self.issue(
                tool,
                f"Tool name '{tool.name}' is defined more than once in the catalog",
                fix=(
                    "Tool names must be unique. The model and the MCP client both key on "
                    "name, so duplicates make one definition unreachable. Rename one of "
                    "the colliding tools to reflect its specific behavior."
                ),
            )


@register
class GenericVerb(Rule):
    id = "naming/generic_verb"
    severity = Severity.MAJOR
    description = "Tool name uses a generic verb that signals an overloaded tool"

    def check(self, tool: Tool) -> Iterator[Issue]:
        if not _SNAKE_CASE_RE.match(tool.name):
            return
        parts = tool.name.split("_")
        candidates = {parts[0]}
        if len(parts) >= 2:
            candidates.add(parts[1])
        hits = candidates & _GENERIC_VERBS
        if hits:
            verb = next(iter(hits))
            yield self.issue(
                tool,
                f"Tool name uses generic verb '{verb}'",
                fix=(
                    f"'{verb}' is a code smell. It usually wraps a many-modes-in-one tool. "
                    "Split into specific, intent-named tools."
                ),
            )
