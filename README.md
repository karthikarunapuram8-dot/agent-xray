# agent-xray

> Grade your agent's tools before the agent has to.

<p align="center">
  <a href="https://github.com/karthikarunapuram8-dot/agent-xray/actions"><img src="https://img.shields.io/github/actions/workflow/status/karthikarunapuram8-dot/agent-xray/ci.yml" alt="CI"/></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python"/></a>
  <a href="https://github.com/karthikarunapuram8-dot/agent-xray/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="License"/></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/karthikarunapuram8-dot/agent-xray/main/docs/screenshots/bad-server.svg" alt="agent-xray output on a bad MCP server" width="780"/>
</p>

Most MCP servers ship tools that agents cannot use well: cryptic parameters, unbounded lists, no annotations on destructive calls. agent-xray catches the problems statically, before the agent ever runs.

## Install

Install the `agent-xray-mcp` package with Python 3.10 or newer.

```bash
python -m pip install agent-xray-mcp
```

For an install directly from this repository, run `python -m pip install "agent-xray-mcp @ git+https://github.com/karthikarunapuram8-dot/agent-xray.git"`.

## Use

```bash
agent-xray-mcp lint tools.json                  # grade card in your terminal
agent-xray-mcp lint tools.json --json           # machine readable for CI
agent-xray-mcp lint tools.json --fail-under 80  # non-zero exit below threshold
```

You can also lint a live MCP server with `agent-xray-mcp lint --stdio "python my_server.py"`.

## Why

Tool descriptions and schemas are prompts. The model uses them to pick the right tool, fill arguments correctly, and decide whether a call is safe. Bad ones cost tokens and cause silent failures that are painful to debug from a trace. Linting them is cheap. Running an agent against a broken catalog is not.

Concrete patterns agent-xray catches, drawn from `examples/bad_server/tools.json`:

- `query_sap` exposes 11 optional SAP transaction code parameters (`BUKRS`, `KUNNR`, `MATNR`, `BUDAT_FROM`, `WAERS`, ...) with no descriptions. The model cannot tell which apply, guesses wrong, retries. Also has a `mode` parameter, which is a one-tool-many-jobs smell. Score: F (48).
- `doStuff` has the generic name plus a `type: string` `action` field that branches behavior. The model invents action values that do not exist on the server. Score: F (58).
- `list_customers` returns 47 fields per record with no `limit` parameter. On a real tenant this blows the context window. Score: B (84).
- `delete_record` does not declare `destructiveHint: true`. The MCP client cannot prompt the user before the call lands. Score: C+ (78).

Each finding ships with a one-line fix.

## Before vs After

<p align="center">
  <img src="https://raw.githubusercontent.com/karthikarunapuram8-dot/agent-xray/main/docs/screenshots/before-after.svg" alt="bad_server vs good_server score" width="780"/>
</p>

The same SAP-shaped surface, redesigned: split tools per intent, snake_case with service prefix, every parameter described, bounded strings, paginated search, destructive operations annotated. See `examples/good_server/tools.json`.

## Rules

Severity points are subtracted from a starting score of 100 per tool. Overall grade is the mean of tool scores.

| ID | Severity | Description |
|---|---|---|
| `description/missing` | critical | Tool must have a description |
| `description/too_short` | minor | Tool description is suspiciously short |
| `description/too_verbose` | minor | Tool description is excessively long and wastes context tokens |
| `schema/missing` | critical | Tool has no input schema, model cannot know what to pass |
| `schema/missing_param_description` | major | Every input parameter should have a description |
| `schema/unbounded_array` | major | Array parameters should declare a `maxItems` |
| `schema/unbounded_string` | minor | String parameters should declare a `maxLength` |
| `schema/missing_enum` | minor | Parameters that look enum-like should declare `enum` |
| `schema/excessive_optionality` | major | Too many optional parameters signal an overloaded tool |
| `schema/mode_flag` | major | Mode-style parameters indicate one-tool-many-jobs design |
| `annotations/missing` | minor | Tool should provide MCP behavior annotations |
| `annotations/destructive_without_hint` | major | Destructive-sounding tools must declare `destructiveHint` |
| `pagination/list_without_limit` | major | List/search tools should accept a `limit` parameter |
| `naming/not_snake_case` | major | Tool name should be snake_case |
| `naming/missing_service_prefix` | major | Tool name should include a service prefix to avoid collisions |
| `naming/no_action_verb` | major | Tool name should start with an action verb |
| `naming/generic_verb` | major | Tool name uses a generic verb that signals an overloaded tool |
| `naming/duplicate_within_catalog` | critical | Tool names must be unique within a server catalog |

Severities deduct 30 (critical), 10 (major), and 3 (minor) points. Run `agent-xray-mcp rules` to print the live list.

## CI

```yaml
name: Lint MCP tools
on: [push, pull_request]
jobs:
  agent-xray:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: python -m pip install agent-xray-mcp==0.1.0
      - run: agent-xray-mcp lint tools.json --fail-under 80
```

`--fail-under` returns exit code 1 when the overall score drops below the threshold. Use it to block PRs that regress the catalog.

## JSON output

```json
{
  "server": "examples/bad_server/tools.json",
  "overall_grade": "C",
  "overall_score": 74,
  "issue_counts": { "critical": 0, "major": 10, "minor": 18 },
  "tool_reports": [
    {
      "tool": "query_sap",
      "grade": "F",
      "score": 48,
      "issues": [
        { "rule_id": "schema/mode_flag", "severity": "major",
          "tool": "query_sap", "message": "Mode-style parameters present: mode",
          "fix": "Split each branch into its own named tool." }
      ]
    }
  ]
}
```

## Roadmap

- [x] Static linter with 18 rules
- [x] Live discovery over MCP stdio
- [x] JSON output and `--fail-under` for CI
- [ ] `agent-xray-mcp diff` to fail on regressions between commits
- [ ] PR annotations action
- [ ] Anthropic Agent SDK adapter
- [ ] OpenAI Agents SDK adapter
- [ ] LangGraph adapter
- [ ] CrewAI adapter
- [ ] Drift detection from live traces
- [ ] Organization scorecards

## Contributing

Issues and PRs welcome. Clone the repository, install the dev dependencies with `python -m pip install -e ".[dev]"`, and run `python -m pytest -q` before opening a PR.

## License

MIT.
