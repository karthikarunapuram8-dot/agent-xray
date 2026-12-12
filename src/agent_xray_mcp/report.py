"""Rich terminal report rendering and JSON export.

The terminal output is the launch asset: a grade card that fits in one
screenshot. Designed to be intuitive at a glance and CI-friendly via JSON.
"""

from __future__ import annotations

import json

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from agent_xray_mcp.models import Report, Severity, ToolReport

_GRADE_COLOR = {
    "A": "bright_green",
    "A-": "bright_green",
    "B+": "green",
    "B": "green",
    "B-": "yellow",
    "C+": "yellow",
    "C": "yellow",
    "C-": "yellow",
    "D+": "red",
    "D": "red",
    "F": "bright_red",
}

_SEVERITY_COLOR = {
    Severity.CRITICAL: "bright_red",
    Severity.MAJOR: "red",
    Severity.MINOR: "yellow",
    Severity.INFO: "blue",
}


def _grade_text(grade: str) -> Text:
    return Text(grade, style=f"bold {_GRADE_COLOR.get(grade, 'white')}")


def render_terminal(report: Report, console: Console | None = None) -> None:
    """Print the report to the terminal as a grade card."""
    console = console or Console()

    server_label = report.server or "tool catalog"
    header = Text.assemble(
        ("agent-xray", "bold cyan"),
        ("  ", ""),
        (server_label, "bold"),
    )
    console.print()
    console.print(header)

    # Summary panel
    summary = Table.grid(padding=(0, 2))
    summary.add_column(justify="right", style="dim")
    summary.add_column()
    summary.add_row("overall grade", _grade_text(report.overall_grade))
    summary.add_row("score", Text(f"{report.overall_score} / 100"))
    summary.add_row("tools analyzed", Text(str(len(report.tool_reports))))
    summary.add_row(
        "issues",
        Text.assemble(
            (
                f"{report.issue_counts.get('critical', 0)} critical",
                f"bold {_SEVERITY_COLOR[Severity.CRITICAL]}",
            ),
            ("  ", ""),
            (
                f"{report.issue_counts.get('major', 0)} major",
                f"bold {_SEVERITY_COLOR[Severity.MAJOR]}",
            ),
            ("  ", ""),
            (
                f"{report.issue_counts.get('minor', 0)} minor",
                f"bold {_SEVERITY_COLOR[Severity.MINOR]}",
            ),
        ),
    )
    console.print(Panel(summary, title="summary", title_align="left", border_style="cyan"))

    # Per-tool table
    table = Table(
        title="tool grades",
        title_style="bold",
        title_justify="left",
        border_style="dim",
        show_lines=False,
    )
    table.add_column("tool", style="bold")
    table.add_column("grade", justify="center")
    table.add_column("score", justify="right")
    table.add_column("issues", justify="right")

    for tr in sorted(report.tool_reports, key=lambda r: r.score):
        table.add_row(
            tr.tool,
            _grade_text(tr.grade),
            str(tr.score),
            str(len(tr.issues)),
        )
    console.print(table)

    # Detailed issues, grouped by tool, worst first
    for tr in sorted(report.tool_reports, key=lambda r: r.score):
        if not tr.issues:
            continue
        _render_tool_issues(tr, console)


def _render_tool_issues(tr: ToolReport, console: Console) -> None:
    title = Text.assemble(
        (tr.tool, "bold"),
        ("  ", ""),
        _grade_text(tr.grade),
        ("  ", ""),
        (f"({tr.score}/100)", "dim"),
    )
    body = Table.grid(padding=(0, 1))
    body.add_column()
    body.add_column()

    # Sort issues by severity (critical first)
    severity_order = {
        Severity.CRITICAL: 0,
        Severity.MAJOR: 1,
        Severity.MINOR: 2,
        Severity.INFO: 3,
    }
    for issue in sorted(tr.issues, key=lambda i: severity_order[i.severity]):
        badge = Text(issue.severity.value.upper(), style=f"bold {_SEVERITY_COLOR[issue.severity]}")
        msg = Text.assemble(
            (issue.message, ""),
            ("  ", ""),
            (f"[{issue.rule_id}]", "dim"),
        )
        body.add_row(badge, msg)
        if issue.fix:
            body.add_row(Text(""), Text(f"fix: {issue.fix}", style="green"))
    console.print(Panel(body, title=title, title_align="left", border_style="dim"))


def render_json(report: Report) -> str:
    """Serialize the report as compact JSON for CI consumption."""
    return json.dumps(report.model_dump(mode="json"), indent=2)
