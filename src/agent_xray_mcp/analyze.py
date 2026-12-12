"""Analysis engine. Runs the rule set over a tool catalog and grades it."""

from __future__ import annotations

from collections import Counter

from agent_xray_mcp.models import Issue, Report, Tool, ToolCatalog, ToolReport
from agent_xray_mcp.rules import all_rules


def grade_from_score(score: int) -> str:
    """Map a 0-100 score to a letter grade. Conventional thresholds."""
    if score >= 93:
        return "A"
    if score >= 90:
        return "A-"
    if score >= 87:
        return "B+"
    if score >= 83:
        return "B"
    if score >= 80:
        return "B-"
    if score >= 77:
        return "C+"
    if score >= 73:
        return "C"
    if score >= 70:
        return "C-"
    if score >= 67:
        return "D+"
    if score >= 60:
        return "D"
    return "F"


def analyze_tool(tool: Tool) -> ToolReport:
    """Run all rules against a tool, compute its grade."""
    issues: list[Issue] = []
    for rule in all_rules():
        issues.extend(rule.check(tool))
    score = max(0, 100 - sum(i.points for i in issues))
    return ToolReport(
        tool=tool.name,
        grade=grade_from_score(score),
        score=score,
        issues=issues,
    )


def analyze_catalog(catalog: ToolCatalog) -> Report:
    """Run analysis across every tool in a catalog. Overall grade is the
    mean of tool scores, which behaves more sensibly than summing deductions
    across N tools (a 50-tool server with one minor issue per tool would
    otherwise be graded F)."""
    # Give rules a chance to cache catalog-level context (e.g. duplicate names)
    # before per-tool checks run.
    for rule in all_rules():
        rule.set_catalog(catalog)
    tool_reports = [analyze_tool(t) for t in catalog.tools]
    if not tool_reports:
        overall_score = 100
    else:
        overall_score = round(sum(r.score for r in tool_reports) / len(tool_reports))

    counts: Counter[str] = Counter()
    for r in tool_reports:
        for i in r.issues:
            counts[i.severity.value] += 1

    return Report(
        server=catalog.server,
        overall_grade=grade_from_score(overall_score),
        overall_score=overall_score,
        tool_reports=tool_reports,
        issue_counts=dict(counts),
    )
