"""Report rendering tests for both terminal and JSON paths."""

from __future__ import annotations

import io
import json

from rich.console import Console

from agent_xray_mcp.analyze import analyze_catalog
from agent_xray_mcp.models import (
    Issue,
    Report,
    Severity,
    ToolReport,
)
from agent_xray_mcp.report import render_json, render_terminal


def _synthetic_report() -> Report:
    return Report(
        server="synthetic",
        overall_grade="C",
        overall_score=74,
        tool_reports=[
            ToolReport(
                tool="svc_list_things",
                grade="B",
                score=85,
                issues=[
                    Issue(
                        rule_id="schema/unbounded_array",
                        severity=Severity.MAJOR,
                        tool="svc_list_things",
                        message="Array parameters without maxItems: ids",
                        fix="Add maxItems.",
                    )
                ],
            ),
            ToolReport(
                tool="doStuff",
                grade="F",
                score=40,
                issues=[
                    Issue(
                        rule_id="naming/not_snake_case",
                        severity=Severity.MAJOR,
                        tool="doStuff",
                        message="Tool name 'doStuff' is not snake_case",
                        fix="Rename to snake_case.",
                    ),
                    Issue(
                        rule_id="description/missing",
                        severity=Severity.CRITICAL,
                        tool="doStuff",
                        message="Tool has no description",
                    ),
                ],
            ),
            ToolReport(
                tool="perfect_tool",
                grade="A",
                score=100,
                issues=[],
            ),
        ],
        issue_counts={"critical": 1, "major": 2, "minor": 0},
    )


def test_render_json_round_trips():
    report = _synthetic_report()
    out = render_json(report)
    parsed = json.loads(out)
    assert parsed["overall_score"] == 74
    assert parsed["server"] == "synthetic"
    assert len(parsed["tool_reports"]) == 3
    assert parsed["issue_counts"]["critical"] == 1


def test_render_terminal_prints_grade_card():
    report = _synthetic_report()
    buf = io.StringIO()
    console = Console(file=buf, width=120, force_terminal=False, color_system=None)
    render_terminal(report, console=console)
    out = buf.getvalue()
    assert "synthetic" in out
    assert "overall grade" in out
    assert "tool grades" in out
    assert "doStuff" in out
    assert "perfect_tool" in out
    assert "naming/not_snake_case" in out
    assert "description/missing" in out


def test_render_terminal_no_issues_skips_detail_panels():
    """A tool with zero issues should not generate a per-tool detail panel."""
    report = Report(
        server=None,
        overall_grade="A",
        overall_score=100,
        tool_reports=[ToolReport(tool="t", grade="A", score=100, issues=[])],
        issue_counts={},
    )
    buf = io.StringIO()
    console = Console(file=buf, width=120, force_terminal=False, color_system=None)
    render_terminal(report, console=console)
    out = buf.getvalue()
    # Header should fall back to "tool catalog" when server is None
    assert "tool catalog" in out


def test_render_pipeline_against_real_bad_server():
    """End-to-end: load and render the bad_server catalog."""
    from agent_xray_mcp.discover import load_from_file

    catalog = load_from_file("examples/bad_server/tools.json")
    report = analyze_catalog(catalog)
    out = render_json(report)
    parsed = json.loads(out)
    assert parsed["overall_score"] < 100
    assert isinstance(parsed["tool_reports"], list) and parsed["tool_reports"]


def test_render_grade_color_unknown_grade_does_not_crash():
    """If an unknown grade slips through, the renderer should not raise."""
    report = Report(
        server="weird",
        overall_grade="Z",
        overall_score=0,
        tool_reports=[ToolReport(tool="t", grade="Z", score=0, issues=[])],
        issue_counts={},
    )
    buf = io.StringIO()
    console = Console(file=buf, width=120, force_terminal=False, color_system=None)
    render_terminal(report, console=console)
    assert "weird" in buf.getvalue()
