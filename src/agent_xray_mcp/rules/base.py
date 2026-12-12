"""Rule infrastructure. Every check is a Rule subclass that yields Issues."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator

from agent_xray_mcp.models import Issue, Severity, Tool, ToolCatalog


class Rule(ABC):
    """Base class for a single static check applied to a tool."""

    id: str  # e.g. "naming/missing_service_prefix"
    severity: Severity
    description: str  # One-line description of what the rule checks for

    @abstractmethod
    def check(self, tool: Tool) -> Iterator[Issue]:
        """Yield zero or more Issues for the given tool."""

    def set_catalog(self, catalog: ToolCatalog) -> None:
        """Optional hook: receive catalog-level context before per-tool checks.

        Most rules only need to look at a single tool. Rules that depend on
        cross-tool state (e.g. duplicate-name detection) override this hook
        to cache whatever they need before ``check`` is called.
        """

    def issue(self, tool: Tool, message: str, fix: str | None = None) -> Issue:
        """Helper to build an Issue with this rule's id and severity."""
        return Issue(
            rule_id=self.id,
            severity=self.severity,
            tool=tool.name,
            message=message,
            fix=fix,
        )


# Global rule registry. Rules register themselves via the decorator below.
_REGISTRY: list[Rule] = []


def register(rule_cls: type[Rule]) -> type[Rule]:
    """Class decorator to register a Rule subclass."""
    _REGISTRY.append(rule_cls())
    return rule_cls


def all_rules() -> list[Rule]:
    """Return all registered rule instances."""
    return list(_REGISTRY)
