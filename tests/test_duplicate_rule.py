"""Catalog-level duplicate name rule."""

from __future__ import annotations

from agent_xray_mcp.analyze import analyze_catalog
from agent_xray_mcp.models import Tool, ToolCatalog


def _collect_rule_ids(report) -> dict[str, list[str]]:
    """Map tool name -> list of rule_ids fired on that tool."""
    out: dict[str, list[str]] = {}
    for tr in report.tool_reports:
        out.setdefault(tr.tool, []).extend(i.rule_id for i in tr.issues)
    return out


def test_duplicate_rule_fires_on_both_offenders():
    catalog = ToolCatalog(
        tools=[
            Tool(
                name="sap_query_sap",
                description="Run a query against SAP via RFC, returning rows.",
            ),
            Tool(
                name="sap_query_sap",
                description="Another tool that happens to share the same name.",
            ),
            Tool(
                name="sap_get_thing",
                description="Fetch one thing from SAP by id, returning the record.",
            ),
        ]
    )
    report = analyze_catalog(catalog)
    fired = _collect_rule_ids(report)
    # Both duplicates flagged
    rule = "naming/duplicate_within_catalog"
    dup_hits = [t for t, ids in fired.items() if rule in ids]
    assert (
        dup_hits.count("sap_query_sap")
        + sum(rule in fired[tr.tool] for tr in report.tool_reports if tr.tool == "sap_query_sap")
        >= 1
    )
    # Count the actual issue occurrences across all tool_reports for that name:
    occurrences = sum(
        1
        for tr in report.tool_reports
        if tr.tool == "sap_query_sap"
        for i in tr.issues
        if i.rule_id == rule
    )
    assert occurrences == 2
    # The unique tool should NOT be flagged
    assert rule not in fired["sap_get_thing"]


def test_duplicate_rule_silent_when_names_unique():
    catalog = ToolCatalog(
        tools=[
            Tool(name="svc_a", description="A descriptive sentence here for tool A."),
            Tool(name="svc_b", description="A descriptive sentence here for tool B."),
        ]
    )
    report = analyze_catalog(catalog)
    fired = _collect_rule_ids(report)
    rule = "naming/duplicate_within_catalog"
    for ids in fired.values():
        assert rule not in ids


def test_duplicate_rule_severity_is_critical_and_30_points():
    """Critical severity deducts 30 points; ensure that's what we get."""
    catalog = ToolCatalog(
        tools=[
            Tool(
                name="svc_get_thing",
                description="Fetch a thing by id, returning the full record body.",
                inputSchema={"type": "object", "properties": {}},
            ),
            Tool(
                name="svc_get_thing",
                description="Same name, different intent - this is the collision target.",
                inputSchema={"type": "object", "properties": {}},
            ),
        ]
    )
    report = analyze_catalog(catalog)
    # Each duplicate tool should have lost at least 30 points from the duplicate rule alone.
    for tr in report.tool_reports:
        dup_issue = next(
            (i for i in tr.issues if i.rule_id == "naming/duplicate_within_catalog"),
            None,
        )
        assert dup_issue is not None
        assert dup_issue.severity.value == "critical"
        assert dup_issue.points == 30


def test_good_server_has_no_duplicate_warnings():
    from agent_xray_mcp.discover import load_from_file

    catalog = load_from_file("examples/good_server/tools.json")
    report = analyze_catalog(catalog)
    rule = "naming/duplicate_within_catalog"
    for tr in report.tool_reports:
        ids = [i.rule_id for i in tr.issues]
        assert rule not in ids
