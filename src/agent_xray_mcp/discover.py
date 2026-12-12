"""MCP tool discovery.

Two paths for the MVP:
  1. From a JSON file containing either a tools/list response or an
     object with a 'tools' array. This is the offline demo path.
  2. From a live MCP server spawned via stdio command. We send a
     minimal JSON-RPC initialize + tools/list handshake. We don't
     depend on the official mcp Python SDK so the CLI stays light;
     real-world servers should round-trip cleanly through this.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

from agent_xray_mcp.models import ToolCatalog


def load_from_file(path: str | Path) -> ToolCatalog:
    """Load a tool catalog from a JSON file."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    data = json.loads(raw)
    if isinstance(data, list):
        data = {"tools": data}
    return ToolCatalog.from_tools_list_response(data, server=str(path))


def load_from_stdio(command: str | list[str], timeout: float = 10.0) -> ToolCatalog:
    """Spawn an MCP server as a subprocess and request its tool list.

    `command` is the command used to launch the server. It may be passed as
    a pre-tokenized argv list (preferred) or as a string that will be split
    using shell-like quoting rules. The subprocess is always launched with
    ``shell=False`` to avoid shell injection.
    """
    if isinstance(command, str):
        argv = shlex.split(command, posix=os.name != "nt")
    else:
        argv = list(command)
    if not argv:
        raise ValueError("command must contain at least one argument")

    label = command if isinstance(command, str) else " ".join(argv)

    proc = subprocess.Popen(
        argv,
        shell=False,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    try:
        # Minimal MCP handshake: initialize, then tools/list.
        _send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "agent-xray-mcp", "version": "0.1.0"},
                },
            },
        )
        _read_response(proc, expected_id=1, timeout=timeout)
        _send(
            proc,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            },
        )
        _send(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        response = _read_response(proc, expected_id=2, timeout=timeout)
        return ToolCatalog.from_tools_list_response(response, server=label)
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()


def _send(proc: subprocess.Popen, message: dict) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(message) + "\n")
    proc.stdin.flush()


def _read_response(proc: subprocess.Popen, expected_id: int, timeout: float) -> dict:
    """Read JSON-RPC responses until we see one with the expected id."""
    assert proc.stdout is not None
    import select

    deadline = _now() + timeout
    while True:
        remaining = deadline - _now()
        if remaining <= 0:
            raise TimeoutError(f"Timed out waiting for id={expected_id}")
        if sys.platform == "win32":
            # select on Windows pipes doesn't work the same way; fall back to blocking readline.
            line = proc.stdout.readline()
        else:
            ready, _, _ = select.select([proc.stdout], [], [], remaining)
            if not ready:
                raise TimeoutError(f"Timed out waiting for id={expected_id}")
            line = proc.stdout.readline()
        if not line:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"MCP server closed stdout. stderr:\n{err}")
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue  # Ignore non-JSON lines (some servers log to stdout, which is a bug)
        if msg.get("id") == expected_id:
            if "error" in msg:
                raise RuntimeError(f"MCP error: {msg['error']}")
            return msg


def _now() -> float:
    import time

    return time.monotonic()
