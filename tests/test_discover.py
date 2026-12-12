"""Discovery layer tests: file loading (including BOM tolerance) and the
stdio subprocess path (with subprocess mocked out)."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from agent_xray_mcp.analyze import analyze_catalog
from agent_xray_mcp.discover import load_from_file, load_from_stdio


def test_load_from_file_basic():
    catalog = load_from_file("examples/good_server/tools.json")
    assert len(catalog.tools) >= 1
    assert catalog.server == "examples/good_server/tools.json"


def test_load_from_file_with_bom_matches_without_bom():
    """A UTF-8 BOM at the start of the file must not change the parsed result."""
    src = Path("examples/bad_server/tools.json").read_bytes()
    bom_src = b"\xef\xbb\xbf" + src

    plain = load_from_file("examples/bad_server/tools.json")
    plain_score = analyze_catalog(plain).overall_score

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="wb") as tmp:
        tmp.write(bom_src)
        tmp_path = tmp.name

    try:
        bom_catalog = load_from_file(tmp_path)
        bom_score = analyze_catalog(bom_catalog).overall_score
        assert bom_score == plain_score
        assert len(bom_catalog.tools) == len(plain.tools)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def test_load_from_file_accepts_bare_array():
    """If the file contains a bare list of tools (no wrapping object),
    load_from_file should still build a catalog."""
    payload = [{"name": "svc_get_thing", "description": "x"}]
    with tempfile.NamedTemporaryFile(
        suffix=".json", delete=False, mode="w", encoding="utf-8"
    ) as tmp:
        json.dump(payload, tmp)
        tmp_path = tmp.name
    try:
        catalog = load_from_file(tmp_path)
        assert [t.name for t in catalog.tools] == ["svc_get_thing"]
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def test_load_from_stdio_uses_shell_false_and_splits_string():
    """The stdio launcher must invoke subprocess.Popen with shell=False and
    a tokenized argv list, never the raw string."""
    fake_proc = MagicMock()
    fake_proc.stdin = MagicMock()
    fake_proc.stdout = MagicMock()
    # Provide a tools/list response on the second readline, then EOF safety.
    init_reply = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}) + "\n"
    tools_reply = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "result": {"tools": [{"name": "svc_get_x", "description": "x"}]},
            }
        )
        + "\n"
    )
    fake_proc.stdout.readline.side_effect = [init_reply, tools_reply]
    fake_proc.stderr = MagicMock()
    fake_proc.wait.return_value = 0

    with patch("agent_xray_mcp.discover.subprocess.Popen", return_value=fake_proc) as popen:
        # On a non-Windows platform select.select is used; patch it to always be ready.
        with (
            patch("agent_xray_mcp.discover.select")
            if False
            else patch("select.select", return_value=([fake_proc.stdout], [], []))
        ):
            catalog = load_from_stdio("python -u my_server.py --flag x")

    args, kwargs = popen.call_args
    # First positional arg must be a list, not a string
    assert isinstance(args[0], list)
    assert args[0][:2] == ["python", "-u"]
    assert kwargs["shell"] is False
    assert catalog.tools[0].name == "svc_get_x"


def test_load_from_stdio_accepts_argv_list():
    fake_proc = MagicMock()
    fake_proc.stdin = MagicMock()
    fake_proc.stdout = MagicMock()
    init_reply = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}) + "\n"
    tools_reply = json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"tools": []}}) + "\n"
    fake_proc.stdout.readline.side_effect = [init_reply, tools_reply]
    fake_proc.stderr = MagicMock()

    with patch("agent_xray_mcp.discover.subprocess.Popen", return_value=fake_proc) as popen:
        with patch("select.select", return_value=([fake_proc.stdout], [], [])):
            catalog = load_from_stdio(["python", "server.py"])
    args, kwargs = popen.call_args
    assert args[0] == ["python", "server.py"]
    assert kwargs["shell"] is False
    assert catalog.tools == []


def test_load_from_stdio_rejects_empty_command():
    with pytest.raises(ValueError):
        load_from_stdio("")
    with pytest.raises(ValueError):
        load_from_stdio([])


def test_load_from_stdio_raises_on_server_error():
    fake_proc = MagicMock()
    fake_proc.stdin = MagicMock()
    fake_proc.stdout = MagicMock()
    err_reply = (
        json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -1, "message": "boom"}}) + "\n"
    )
    fake_proc.stdout.readline.side_effect = [err_reply]
    fake_proc.stderr = MagicMock()

    with patch("agent_xray_mcp.discover.subprocess.Popen", return_value=fake_proc):
        with patch("select.select", return_value=([fake_proc.stdout], [], [])):
            with pytest.raises(RuntimeError, match="MCP error"):
                load_from_stdio("python server.py")


def test_load_from_stdio_handles_closed_stdout():
    """Empty readline means the child process exited; we surface a RuntimeError."""
    fake_proc = MagicMock()
    fake_proc.stdin = MagicMock()
    fake_proc.stdout = MagicMock()
    fake_proc.stdout.readline.side_effect = [""]
    fake_proc.stderr = MagicMock()
    fake_proc.stderr.read.return_value = "kaboom"

    with patch("agent_xray_mcp.discover.subprocess.Popen", return_value=fake_proc):
        with patch("select.select", return_value=([fake_proc.stdout], [], [])):
            with pytest.raises(RuntimeError, match="closed stdout"):
                load_from_stdio("python server.py")


def test_load_from_stdio_terminate_path_on_finally():
    """Verify the cleanup path: terminate() is called; if it times out, kill()
    is called as a fallback."""
    fake_proc = MagicMock()
    fake_proc.stdin = MagicMock()
    fake_proc.stdout = MagicMock()
    init_reply = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}) + "\n"
    tools_reply = json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"tools": []}}) + "\n"
    fake_proc.stdout.readline.side_effect = [init_reply, tools_reply]
    fake_proc.stderr = MagicMock()
    fake_proc.wait.side_effect = subprocess.TimeoutExpired("cmd", 2)

    with patch("agent_xray_mcp.discover.subprocess.Popen", return_value=fake_proc):
        with patch("select.select", return_value=([fake_proc.stdout], [], [])):
            load_from_stdio("python server.py")
    fake_proc.terminate.assert_called_once()
    fake_proc.kill.assert_called_once()
