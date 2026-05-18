"""Input normalization helpers for MCP tool execution."""

from __future__ import annotations

from typing import Any, Dict, Optional


def strip_null_inputs(input_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
	"""Drop None-valued arguments so optional JSON-schema fields stay truly optional."""
	if not isinstance(input_data, dict):
		return {}
	return {key: value for key, value in input_data.items() if value is not None}
