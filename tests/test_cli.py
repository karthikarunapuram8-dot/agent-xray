"""CLI surface tests using Typer's testing harness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from agent_xray_mcp.cli import app

runner = CliRunner()

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
GOOD = EXAMPLES / "good_server" / "tools.json"
BAD = EXAMPLES / "bad_server" / "tools.json"


def test_lint_good_server_exit_zero_score_100():
    result = runner.invoke(app, ["lint", str(GOOD), "--json"])
    assert result.exit_code == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["overall_score"] == 100
    assert payload["overall_grade"] == "A"


def test_lint_bad_server_score_in_70s_band():
    result = runner.invoke(app, ["lint", str(BAD), "--json"])
    assert result.exit_code == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    score = payload["overall_score"]
    assert 70 <= score < 80, f"expected C band, got {score}"
    counts = payload["issue_counts"]
    # bad_server has multiple major findings
    assert counts.get("major", 0) >= 1


def test_lint_bad_server_terminal_mentions_issue_counts():
    result = runner.invoke(app, ["lint", str(BAD)])
    assert result.exit_code == 0
    # Terminal renderer prints "critical", "major", "minor" labels in summary panel
    assert "critical" in result.stdout
    assert "major" in result.stdout
    assert "minor" in result.stdout


def test_lint_bad_fail_under_90_exits_one():
    result = runner.invoke(app, ["lint", str(BAD), "--fail-under", "90"])
    assert result.exit_code == 1


def test_lint_good_fail_under_90_exits_zero():
    result = runner.invoke(app, ["lint", str(GOOD), "--fail-under", "90"])
    assert result.exit_code == 0


def test_lint_json_has_required_keys():
    result = runner.invoke(app, ["lint", str(BAD), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    for key in ("server", "overall_grade", "overall_score", "tool_reports", "issue_counts"):
        assert key in payload, f"missing key {key}"


def test_lint_missing_file_nonzero_exit():
    result = runner.invoke(app, ["lint", "/tmp/definitely-not-a-real-catalog.json"])
    assert result.exit_code != 0


def test_rules_prints_all_rule_ids():
    result = runner.invoke(app, ["rules"])
    assert result.exit_code == 0
    # 18 rules total after duplicate-within-catalog
    assert (
        result.stdout.count("naming/")
        + result.stdout.count("description/")
        + result.stdout.count("schema/")
        + result.stdout.count("annotations/")
        + result.stdout.count("pagination/")
        >= 18
    )
    assert "naming/duplicate_within_catalog" in result.stdout


def test_lint_no_args_nonzero_with_help():
    result = runner.invoke(app, ["lint"])
    assert result.exit_code != 0


@pytest.mark.parametrize("threshold", [0, 50, 73, 74, 75, 89, 90, 91, 100, 101])
def test_fail_under_boundaries_against_bad_server(threshold):
    """bad_server scores 74 with the baseline rule set. fail-under should fire
    iff threshold > 74."""
    result = runner.invoke(app, ["lint", str(BAD), "--fail-under", str(threshold)])
    payload_result = runner.invoke(app, ["lint", str(BAD), "--json"])
    score = json.loads(payload_result.stdout)["overall_score"]
    expected_exit = 1 if score < threshold else 0
    assert result.exit_code == expected_exit, (
        f"threshold={threshold} score={score} exit={result.exit_code}"
    )
