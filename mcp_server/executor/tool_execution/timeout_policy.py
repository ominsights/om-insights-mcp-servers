"""Timeout policy for MCP tool execution."""

from __future__ import annotations

from typing import Dict, Mapping, Optional

from mcp_server.models.tool import Tool


class ToolExecutionTimeoutPolicy:
	"""Resolve execution timeout by tool timeout_class."""

	def __init__(self, timeout_seconds_by_class: Optional[Mapping[str, float]] = None):
		self._timeout_seconds_by_class={
			"fast": 10,
			"standard": 30,
			"slow": 60,
			**(timeout_seconds_by_class or {}),
		}

	def timeout_for(self, tool: Tool) -> float:
		"""Return timeout seconds for the tool's timeout class."""
		timeout_class=str(getattr(tool, "timeout_class", "standard") or "standard").lower()
		try:
			return float(self._timeout_seconds_by_class.get(timeout_class, self._timeout_seconds_by_class["standard"]))
		except Exception:
			return 30.0
