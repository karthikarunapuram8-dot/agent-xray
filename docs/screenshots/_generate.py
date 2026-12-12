"""Capture agent-xray grade cards as SVGs for the README.

Run from the repo root:
    python docs/screenshots/_generate.py
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from agent_xray_mcp.analyze import analyze_catalog
from agent_xray_mcp.discover import load_from_file
from agent_xray_mcp.models import Severity
from agent_xray_mcp.report import (
    _SEVERITY_COLOR,
    _grade_text,
    _render_tool_issues,
    render_terminal,
)

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent


def _record_console() -> Console:
    return Console(record=True, width=92, color_system="truecolor", force_terminal=True)


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT)).replace("\\", "/")


def _render_compact(report, console: Console) -> None:
    """Header, summary, tool grades, and the worst tool's issue panel."""
    server_label = report.server or "tool catalog"
    console.print()
    console.print(Text.assemble(("agent-xray", "bold cyan"), ("  ", ""), (server_label, "bold")))

    summary = Table.grid(padding=(0, 2))
    summary.add_column(justify="right", style="dim")
    summary.add_column()
    summary.add_row("overall grade", _grade_text(report.overall_grade))
    summary.add_row("score", Text(f"{report.overall_score} / 100"))
    summary.add_row("tools analyzed", Text(str(len(report.tool_reports))))
    summary.add_row(
        "issues",
        Text.assemble(
            (f"{report.issue_counts.get('critical', 0)} critical",
             f"bold {_SEVERITY_COLOR[Severity.CRITICAL]}"),
            ("  ", ""),
            (f"{report.issue_counts.get('major', 0)} major",
             f"bold {_SEVERITY_COLOR[Severity.MAJOR]}"),
            ("  ", ""),
            (f"{report.issue_counts.get('minor', 0)} minor",
             f"bold {_SEVERITY_COLOR[Severity.MINOR]}"),
        ),
    )
    console.print(Panel(summary, title="summary", title_align="left", border_style="cyan"))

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
        table.add_row(tr.tool, _grade_text(tr.grade), str(tr.score), str(len(tr.issues)))
    console.print(table)

    worst = sorted(report.tool_reports, key=lambda r: r.score)[0]
    if worst.issues:
        _render_tool_issues(worst, console)


def capture(catalog_path: Path, out_path: Path, title: str, compact: bool = False) -> None:
    console = _record_console()
    catalog = load_from_file(str(catalog_path))
    catalog.server = _rel(catalog_path)
    report = analyze_catalog(catalog)
    if compact:
        _render_compact(report, console)
    else:
        render_terminal(report, console=console)
    console.save_svg(str(out_path), title=title)
    print(f"wrote {_rel(out_path)}")


def capture_compare(bad_path: Path, good_path: Path, out_path: Path, title: str) -> None:
    console = _record_console()
    bad = analyze_catalog(load_from_file(str(bad_path)))
    good = analyze_catalog(load_from_file(str(good_path)))

    grade_color = {
        "A": "bright_green", "A-": "bright_green",
        "B+": "green", "B": "green", "B-": "yellow",
        "C+": "yellow", "C": "yellow", "C-": "yellow",
        "D+": "red", "D": "red", "F": "bright_red",
    }

    def card(label, name, grade, score, counts):
        grid = Table.grid(padding=(0, 2))
        grid.add_column(justify="right", style="dim")
        grid.add_column()
        color = grade_color.get(grade, "white")
        grid.add_row("server", Text(name, style="bold"))
        grid.add_row("grade", Text(grade, style=f"bold {color}"))
        grid.add_row("score", Text(f"{score} / 100"))
        grid.add_row(
            "issues",
            Text.assemble(
                (f"{counts.get('critical', 0)} critical", "bold bright_red"),
                ("  ", ""),
                (f"{counts.get('major', 0)} major", "bold red"),
                ("  ", ""),
                (f"{counts.get('minor', 0)} minor", "bold yellow"),
            ),
        )
        return Panel(grid, title=label, title_align="left", border_style="cyan")

    row = Table.grid(padding=(0, 2))
    row.add_column()
    row.add_column()
    row.add_row(
        card("before", "bad_server", bad.overall_grade, bad.overall_score, bad.issue_counts),
        card("after", "good_server", good.overall_grade, good.overall_score, good.issue_counts),
    )
    console.print()
    console.print(Text("agent-xray  before vs after", style="bold cyan"))
    console.print(row)
    console.save_svg(str(out_path), title=title)
    print(f"wrote {_rel(out_path)}")


def main() -> None:
    capture(
        ROOT / "examples" / "bad_server" / "tools.json",
        OUT / "bad-server.svg",
        "agent-xray-mcp lint examples/bad_server/tools.json",
        compact=True,
    )
    capture(
        ROOT / "examples" / "good_server" / "tools.json",
        OUT / "good-server.svg",
        "agent-xray-mcp lint examples/good_server/tools.json",
    )
    capture_compare(
        ROOT / "examples" / "bad_server" / "tools.json",
        ROOT / "examples" / "good_server" / "tools.json",
        OUT / "before-after.svg",
        "agent-xray before vs after",
    )


if __name__ == "__main__":
    main()
