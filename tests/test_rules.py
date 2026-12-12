"""Tests covering each rule category. Not exhaustive, but enough to keep
the rule set honest as it evolves.
"""

from __future__ import annotations

from agent_xray_mcp.analyze import analyze_catalog, analyze_tool, grade_from_score
from agent_xray_mcp.models import Tool, ToolAnnotations, ToolCatalog


def _well_designed_tool() -> Tool:
    return Tool(
        name="slack_send_message",
        description="Post a message to a Slack channel. Use this when you need to notify a "
        "channel or DM a user. Returns the posted message ID.",
        inputSchema={
            "type": "object",
            "properties": {
                "channel": {
                    "type": "string",
                    "description": "Slack channel ID, e.g. 'C123456'.",
                    "maxLength": 32,
                },
                "text": {
                    "type": "string",
                    "description": "Message body. Slack mrkdwn is supported.",
                },
            },
            "required": ["channel", "text"],
        },
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False
        ),
    )


def test_well_designed_tool_grades_high():
    report = analyze_tool(_well_designed_tool())
    assert report.score >= 90, report


def test_camel_case_flagged():
    tool = Tool(name="sendMessage", description="Send a message.")
    report = analyze_tool(tool)
    ids = {i.rule_id for i in report.issues}
    assert "naming/not_snake_case" in ids


def test_generic_verb_flagged():
    tool = Tool(name="server_run", description="Run something.")
    report = analyze_tool(tool)
    ids = {i.rule_id for i in report.issues}
    assert "naming/generic_verb" in ids


def test_missing_description_critical():
    tool = Tool(name="slack_get_thing")
    report = analyze_tool(tool)
    crit = [i for i in report.issues if i.rule_id == "description/missing"]
    assert len(crit) == 1
    assert crit[0].severity.value == "critical"


def test_unbounded_array_flagged():
    tool = Tool(
        name="svc_send_batch",
        description="Send a batch of messages.",
        inputSchema={
            "type": "object",
            "properties": {
                "messages": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Messages to send.",
                }
            },
            "required": ["messages"],
        },
    )
    ids = {i.rule_id for i in analyze_tool(tool).issues}
    assert "schema/unbounded_array" in ids


def test_mode_flag_flagged():
    tool = Tool(
        name="svc_do_thing",
        description="Do a thing.",
        inputSchema={
            "type": "object",
            "properties": {
                "mode": {"type": "string", "description": "What to do."},
                "target": {"type": "string", "description": "Target.", "maxLength": 100},
            },
            "required": ["mode", "target"],
        },
    )
    ids = {i.rule_id for i in analyze_tool(tool).issues}
    assert "schema/mode_flag" in ids


def test_list_without_limit_flagged():
    tool = Tool(
        name="svc_list_users",
        description="List users.",
        inputSchema={"type": "object", "properties": {}},
    )
    ids = {i.rule_id for i in analyze_tool(tool).issues}
    assert "pagination/list_without_limit" in ids


def test_destructive_verb_without_hint():
    tool = Tool(
        name="svc_delete_thing",
        description="Delete a thing.",
        inputSchema={
            "type": "object",
            "properties": {"id": {"type": "string", "description": "ID.", "maxLength": 36}},
            "required": ["id"],
        },
    )
    ids = {i.rule_id for i in analyze_tool(tool).issues}
    assert "annotations/destructive_without_hint" in ids


def test_grade_thresholds():
    assert grade_from_score(100) == "A"
    assert grade_from_score(85) == "B"
    assert grade_from_score(68) == "D+"
    assert grade_from_score(65) == "D"
    assert grade_from_score(50) == "F"


def test_empty_catalog_grades_perfect():
    report = analyze_catalog(ToolCatalog(tools=[]))
    assert report.overall_score == 100
