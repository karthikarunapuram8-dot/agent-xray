"""agent-xray command-line interface.

Subcommands:
  lint     Statically analyze a tool catalog or live MCP server.
  rules    List all available rules.
"""

from __future__ import annotations

import sys
from typing import Optional

import typer
from rich.console import Console

from agent_xray_mcp.analyze import analyze_catalog
from agent_xray_mcp.discover import load_from_file, load_from_stdio
from agent_xray_mcp.report import render_json, render_terminal
from agent_xray_mcp.rules import all_rules

app = typer.Typer(
    name="agent-xray-mcp",
    help="Static analysis for MCP servers. Grade your agent's tools.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def lint(
    source: Optional[str] = typer.Argument(
        None,
        help="Path to a tool catalog JSON file (or use --stdio to launch a live server).",
    ),
    stdio: Optional[str] = typer.Option(
        None,
        "--stdio",
        help="Shell command to launch an MCP server over stdio, e.g. 'python my_server.py'",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit JSON to stdout instead of the terminal grade card.",
    ),
    fail_under: Optional[int] = typer.Option(
        None,
        "--fail-under",
        help="Exit with code 1 if overall score is below this threshold. Useful for CI.",
    ),
) -> None:
    """Lint an MCP tool catalog and print a grade card."""
    if not source and not stdio:
        typer.echo("Provide a tool catalog file path or --stdio command.", err=True)
        raise typer.Exit(code=2)
    if source and stdio:
        typer.echo("Use either a file path OR --stdio, not both.", err=True)
        raise typer.Exit(code=2)

    try:
        catalog = load_from_file(source) if source else load_from_stdio(stdio)  # type: ignore[arg-type]
    except FileNotFoundError as e:
        typer.echo(f"File not found: {e.filename}", err=True)
        raise typer.Exit(code=2) from e
    except Exception as e:
        typer.echo(f"Failed to load tool catalog: {e}", err=True)
        raise typer.Exit(code=2) from e

    report = analyze_catalog(catalog)

    if json_output:
        sys.stdout.write(render_json(report) + "\n")
    else:
        render_terminal(report)

    if fail_under is not None and report.overall_score < fail_under:
        raise typer.Exit(code=1)


@app.command()
def rules() -> None:
    """List every check that agent-xray runs."""
    console = Console()
    for rule in all_rules():
        console.print(
            f"[bold cyan]{rule.id}[/bold cyan]  "
            f"[dim]({rule.severity.value})[/dim]\n  {rule.description}"
        )


if __name__ == "__main__":
    app()
