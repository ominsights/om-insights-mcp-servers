"""Safe input/output shaping for MCP execution logs."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Optional

from mcp_server.models.tool import Tool
from shared_layer.utils import estimate_payload_tokens


def strip_null_inputs(input_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
	"""Drop None-valued arguments so optional JSON-schema fields stay truly optional."""
	if not isinstance(input_data, dict):
		return {}
	return {key: value for key, value in input_data.items() if value is not None}


class ToolExecutionLogSanitizer:
	"""Build safe execution-log fields without persisting raw user text."""

	def sanitize_input(self, tool: Tool, input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Build a safe execution log record from tool input.

		Persists structural metadata only; never raw query text, document
		content, or other user-generated free text that may contain PII.
		"""
		sanitized: Dict[str, Any] = {}
		raw = dict(input_data or {})

		safe_keys = {
			"tool_slug", "business_id", "user_id", "session_id", "trace_id",
			"limit", "page", "response_mode", "data_type",
			"domain", "tier", "idempotency_key",
		}
		for key in safe_keys:
			if key in raw and raw[key] is not None:
				sanitized[key] = raw[key]

		for text_key in ("query", "document_id", "user_instruction", "prompt_template", "system_prompt"):
			value = raw.get(text_key)
			if isinstance(value, str) and value:
				sanitized[f"{text_key}_hash"] = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
				sanitized[f"{text_key}_length"] = len(value)

		for list_key in ("active_tools", "selected_tools", "tools_used", "document_filenames", "kb_entry_ids"):
			value = raw.get(list_key)
			if isinstance(value, (list, tuple)):
				sanitized[f"{list_key}_count"] = len(value)

		artifact_meta = raw.get("_artifact_context_meta", {}) if isinstance(raw, dict) else {}
		accepted_context = (tool.input_contract or {}).get("accepted_context", {}) or {}
		logged_artifacts = {}

		if isinstance(accepted_context, dict):
			for artifact_type, contract in accepted_context.items():
				if not isinstance(contract, dict):
					continue
				target_arg = contract.get("target_arg") or contract.get("field") or artifact_type
				payload = raw.get(target_arg)
				if payload is None:
					continue
				meta = artifact_meta.get(artifact_type, {}) if isinstance(artifact_meta, dict) else {}
				logged_artifacts[artifact_type] = {
					"target_arg": target_arg,
					"artifact_id": meta.get("artifact_id"),
					"schema_version": meta.get("schema_version"),
					"producer_tool": meta.get("producer_tool"),
					"token_estimate": meta.get("token_estimate")
					or estimate_payload_tokens(payload, json_serialize=False),
					"truncated": bool(meta.get("truncated", False)),
					"item_count": self._item_count(payload),
				}

		if logged_artifacts:
			sanitized["_artifact_context"] = logged_artifacts

		sanitized["_input_key_count"] = len(raw)
		return sanitized

	def summarize_output(self, data: Dict[str, Any], max_length: int = 200) -> str:
		"""Create a structural output summary without raw content."""
		if not data:
			return "No output"

		for key in ["results", "summary", "text", "analysis", "response"]:
			if key in data:
				value = data[key]
				if isinstance(value, list):
					return f"Found {len(value)} results"
				if isinstance(value, str):
					return f"{key}: {len(value)} chars"
				return f"{key}: present"

		return f"Output with {len(data.keys())} top-level keys"

	@staticmethod
	def _item_count(value: Any) -> Optional[int]:
		if isinstance(value, list):
			return len(value)
		if isinstance(value, dict):
			for key in ("chunks", "results", "items"):
				items=value.get(key)
				if isinstance(items, list):
					return len(items)
		return None
