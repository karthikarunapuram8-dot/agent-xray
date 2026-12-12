"""Schema rules.

Anchors: MCP best practices require schema validation, parameter
descriptions, and bounded return sizes via pagination. Unbounded
arrays and undescribed parameters are the most common cause of
agents calling tools incorrectly or blowing the context window.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from agent_xray_mcp.models import Issue, Severity, Tool
from agent_xray_mcp.rules.base import Rule, register

# Heuristics: parameter names that strongly suggest enum-style values.
_ENUM_HINT_NAMES = {
    "status",
    "state",
    "type",
    "kind",
    "category",
    "level",
    "priority",
    "severity",
    "format",
    "mode",
    "direction",
    "order",
    "sort",
    "method",
    "operation",
    "action",
}

# Parameter names that strongly suggest one-tool-many-jobs design.
_MODE_FLAG_NAMES = {"mode", "action", "operation", "command", "verb", "op"}


def _properties(tool: Tool) -> dict[str, dict[str, Any]]:
    if not tool.inputSchema:
        return {}
    props = tool.inputSchema.get("properties")
    return props if isinstance(props, dict) else {}


def _required(tool: Tool) -> set[str]:
    if not tool.inputSchema:
        return set()
    req = tool.inputSchema.get("required")
    return set(req) if isinstance(req, list) else set()


@register
class MissingInputSchema(Rule):
    id = "schema/missing"
    severity = Severity.CRITICAL
    description = "Tool has no input schema, model cannot know what to pass"

    def check(self, tool: Tool) -> Iterator[Issue]:
        if tool.inputSchema is None:
            yield self.issue(
                tool,
                "Tool has no inputSchema",
                fix=(
                    "Declare a JSON Schema with properties, descriptions, and required fields. "
                    "Without one, the model guesses parameter names."
                ),
            )
            return
        if not _properties(tool) and tool.inputSchema.get("type") != "object":
            yield self.issue(
                tool,
                "inputSchema has no 'properties' and is not an empty-object schema",
                fix=(
                    "Either set type='object' with no properties for a no-argument tool, "
                    "or declare the actual properties."
                ),
            )


@register
class MissingParamDescription(Rule):
    id = "schema/missing_param_description"
    severity = Severity.MAJOR
    description = "Every input parameter should have a description"

    def check(self, tool: Tool) -> Iterator[Issue]:
        missing = [
            name
            for name, schema in _properties(tool).items()
            if not isinstance(schema, dict) or not schema.get("description")
        ]
        if missing:
            shown = ", ".join(missing[:5])
            extra = f" and {len(missing) - 5} more" if len(missing) > 5 else ""
            yield self.issue(
                tool,
                f"Parameters missing descriptions: {shown}{extra}",
                fix=(
                    "Add a 'description' to each property explaining what it controls "
                    "and the expected format. Include an example for non-obvious fields."
                ),
            )


@register
class UnboundedString(Rule):
    id = "schema/unbounded_string"
    severity = Severity.MINOR
    description = "String parameters should declare a maxLength"

    # Common parameter names where unbounded length is expected and fine.
    _ALLOWED_UNBOUNDED = {"query", "prompt", "content", "body", "text", "message"}

    def check(self, tool: Tool) -> Iterator[Issue]:
        offenders = []
        for name, schema in _properties(tool).items():
            if not isinstance(schema, dict):
                continue
            if schema.get("type") == "string" and "maxLength" not in schema:
                if name.lower() in self._ALLOWED_UNBOUNDED:
                    continue
                if "enum" in schema:
                    continue
                offenders.append(name)
        if offenders:
            yield self.issue(
                tool,
                f"String parameters without maxLength: {', '.join(offenders)}",
                fix="Add 'maxLength' to constrain input size and prevent malformed calls.",
            )


@register
class UnboundedArray(Rule):
    id = "schema/unbounded_array"
    severity = Severity.MAJOR
    description = "Array parameters should declare a maxItems"

    def check(self, tool: Tool) -> Iterator[Issue]:
        offenders = []
        for name, schema in _properties(tool).items():
            if not isinstance(schema, dict):
                continue
            if schema.get("type") == "array" and "maxItems" not in schema:
                offenders.append(name)
        if offenders:
            yield self.issue(
                tool,
                f"Array parameters without maxItems: {', '.join(offenders)}",
                fix=(
                    "Add 'maxItems'. Unbounded arrays let the agent pass thousands of "
                    "elements, causing latency spikes and silent truncation downstream."
                ),
            )


@register
class MissingEnum(Rule):
    id = "schema/missing_enum"
    severity = Severity.MINOR
    description = "Parameters that look enum-like should declare 'enum'"

    def check(self, tool: Tool) -> Iterator[Issue]:
        offenders = []
        for name, schema in _properties(tool).items():
            if not isinstance(schema, dict):
                continue
            if name.lower() in _ENUM_HINT_NAMES and "enum" not in schema:
                offenders.append(name)
        if offenders:
            yield self.issue(
                tool,
                f"Likely enum parameters without 'enum': {', '.join(offenders)}",
                fix=(
                    "Declare valid values via 'enum'. Models hallucinate string values "
                    "frequently when the allowed set is not declared."
                ),
            )


@register
class ExcessiveOptionality(Rule):
    id = "schema/excessive_optionality"
    severity = Severity.MAJOR
    description = "Too many optional parameters signal an overloaded tool"

    MAX_OPTIONAL = 8

    def check(self, tool: Tool) -> Iterator[Issue]:
        props = _properties(tool)
        required = _required(tool)
        optional = [n for n in props if n not in required]
        if len(optional) > self.MAX_OPTIONAL:
            yield self.issue(
                tool,
                f"{len(optional)} optional parameters",
                fix=(
                    "More than 8 optional parameters usually means the tool is doing "
                    "several jobs. Split into specific, intent-named tools."
                ),
            )


@register
class ModeFlag(Rule):
    id = "schema/mode_flag"
    severity = Severity.MAJOR
    description = "Mode-style parameters indicate one-tool-many-jobs design"

    def check(self, tool: Tool) -> Iterator[Issue]:
        props = _properties(tool)
        offenders = [n for n in props if n.lower() in _MODE_FLAG_NAMES]
        if offenders:
            yield self.issue(
                tool,
                f"Mode-style parameters present: {', '.join(offenders)}",
                fix=(
                    "Parameters named mode/action/operation usually branch the tool's "
                    "behavior. Split each branch into its own named tool. Models pick "
                    "the wrong mode value far more often than the wrong tool."
                ),
            )
