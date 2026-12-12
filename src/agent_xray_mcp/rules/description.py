"""Description rules.

Anchors: MCP best practices say tool descriptions must narrowly and
unambiguously describe functionality. Models that cannot tell tools
apart will pick wrong, retry, and burn tokens.
"""

from __future__ import annotations

from collections.abc import Iterator

from agent_xray_mcp.models import Issue, Severity, Tool
from agent_xray_mcp.rules.base import Rule, register


@register
class MissingDescription(Rule):
    id = "description/missing"
    severity = Severity.CRITICAL
    description = "Tool must have a description"

    def check(self, tool: Tool) -> Iterator[Issue]:
        if not tool.description or not tool.description.strip():
            yield self.issue(
                tool,
                "Tool has no description",
                fix=(
                    "Add a one to three sentence description. The model uses this to decide "
                    "whether to call your tool over alternatives."
                ),
            )


@register
class DescriptionTooShort(Rule):
    id = "description/too_short"
    severity = Severity.MINOR
    description = "Tool description is suspiciously short"

    MIN_CHARS = 30

    def check(self, tool: Tool) -> Iterator[Issue]:
        desc = (tool.description or "").strip()
        if 0 < len(desc) < self.MIN_CHARS:
            yield self.issue(
                tool,
                f"Description is only {len(desc)} characters",
                fix=(
                    "Expand to at least one full sentence describing what the tool does, "
                    "what it returns, and when to use it versus alternatives."
                ),
            )


@register
class DescriptionTooVerbose(Rule):
    id = "description/too_verbose"
    severity = Severity.MINOR
    description = "Tool description is excessively long and wastes context tokens"

    MAX_CHARS = 1500

    def check(self, tool: Tool) -> Iterator[Issue]:
        desc = (tool.description or "").strip()
        if len(desc) > self.MAX_CHARS:
            yield self.issue(
                tool,
                f"Description is {len(desc)} characters long",
                fix=(
                    "Tool descriptions live in the prompt for every turn. "
                    "Tighten to under 1500 characters. Move detail to a separate doc URL "
                    "if needed."
                ),
            )
