"""Rule modules. Import all of them so the registry populates on import."""

from agent_xray_mcp.rules import annotations, description, naming, schema  # noqa: F401
from agent_xray_mcp.rules.base import Rule, all_rules, register

__all__ = ["Rule", "all_rules", "register"]
