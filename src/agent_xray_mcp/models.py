"""Core data models for agent-xray.

Mirrors the MCP tool definition shape so we can analyze either a live
server's tools/list response or a saved JSON catalog.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Severity(str, Enum):
    """Issue severity. Maps to point deductions in the scorer."""

    CRITICAL = "critical"  # 30 points
    MAJOR = "major"  # 10 points
    MINOR = "minor"  # 3 points
    INFO = "info"  # 0 points (informational only)


class ToolAnnotations(BaseModel):
    """MCP tool annotations. All optional per the spec."""

    title: str | None = None
    readOnlyHint: bool | None = None
    destructiveHint: bool | None = None
    idempotentHint: bool | None = None
    openWorldHint: bool | None = None


class Tool(BaseModel):
    """A single MCP tool definition. Permissive on the schema since real
    servers in the wild often emit partial or unusual shapes."""

    name: str
    description: str | None = None
    inputSchema: dict[str, Any] | None = Field(default=None, alias="inputSchema")
    outputSchema: dict[str, Any] | None = Field(default=None, alias="outputSchema")
    annotations: ToolAnnotations | None = None

    model_config = {"populate_by_name": True, "extra": "ignore"}


class ToolCatalog(BaseModel):
    """A collection of tools, optionally with a server name."""

    server: str | None = None
    tools: list[Tool] = Field(default_factory=list)

    @classmethod
    def from_tools_list_response(
        cls, data: dict[str, Any], server: str | None = None
    ) -> "ToolCatalog":
        """Build a catalog from an MCP `tools/list` JSON-RPC result payload.

        Accepts either the full JSON-RPC envelope or just the `result` body.
        """
        if "result" in data and isinstance(data["result"], dict):
            data = data["result"]
        raw_tools = data.get("tools", [])
        return cls(server=server, tools=[Tool.model_validate(t) for t in raw_tools])


class Issue(BaseModel):
    """A single rule violation found on a tool."""

    rule_id: str
    severity: Severity
    tool: str
    message: str
    fix: str | None = None  # Suggested remediation, one short sentence

    @property
    def points(self) -> int:
        return {
            Severity.CRITICAL: 30,
            Severity.MAJOR: 10,
            Severity.MINOR: 3,
            Severity.INFO: 0,
        }[self.severity]


class ToolReport(BaseModel):
    """Per-tool grade and issues."""

    tool: str
    grade: str
    score: int
    issues: list[Issue] = Field(default_factory=list)


class Report(BaseModel):
    """Top-level report for a server."""

    server: str | None = None
    overall_grade: str
    overall_score: int
    tool_reports: list[ToolReport] = Field(default_factory=list)
    issue_counts: dict[str, int] = Field(default_factory=dict)

    @property
    def total_issues(self) -> int:
        return sum(self.issue_counts.values())
