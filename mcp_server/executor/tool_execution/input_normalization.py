"""Input normalization helpers for MCP tool execution."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Optional


def strip_null_inputs(input_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
	"""Drop None-valued arguments so optional JSON-schema fields stay truly optional."""
	if not isinstance(input_data, dict):
		return {}
	return {key: value for key, value in input_data.items() if value is not None}


def apply_schema_defaults(input_data: Optional[Dict[str, Any]], input_schema: Optional[Dict[str, Any]]) -> Dict[str, Any]:
	"""Apply top-level JSON-schema defaults before execution validation."""
	normalized = dict(input_data or {})
	if not isinstance(input_schema, dict):
		return normalized
	properties = input_schema.get("properties") or {}
	if not isinstance(properties, dict):
		return normalized
	for key, definition in properties.items():
		if key in normalized:
			continue
		if isinstance(definition, dict) and "default" in definition:
			normalized[key] = deepcopy(definition["default"])
	return normalized
