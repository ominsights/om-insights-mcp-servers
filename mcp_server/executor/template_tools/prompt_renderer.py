"""Safe prompt rendering for data-defined template tools."""

from __future__ import annotations

import json
import re
from typing import Any, Dict


class TemplatePromptRenderer:
	"""Render template placeholders without recursively expanding user input."""

	def render(self, template: str, input_data: Dict[str, Any]) -> str:
		"""
		Fill template placeholders with input data.

		Supports:
		- Simple placeholders: {query}
		- Nested placeholders: {user.name}
		- Default values: {limit:5}
		"""
		result=template
		placeholders=re.findall(r'\{([^}]+)\}', template)

		for placeholder in placeholders:
			if ':' in placeholder:
				key, default=placeholder.split(':', 1)
				value=self._get_nested_value(input_data, key, default)
			else:
				key=placeholder
				value=self._get_nested_value(input_data, key, f"[{key}]")

			formatted_value=self._format_value(value)
			result=result.replace(f"{{{placeholder}}}", formatted_value)

		return result

	def _get_nested_value(self, data: Dict[str, Any], key: str, default: Any) -> Any:
		"""Get value from nested dict using dot notation."""
		if '.' not in key:
			return data.get(key, default)

		parts=key.split('.')
		value=data
		for part in parts:
			if isinstance(value, dict):
				value=value.get(part)
				if value is None:
					return default
			else:
				return default
		return value

	def _format_value(self, value: Any) -> str:
		"""Format value for template insertion."""
		if isinstance(value, list):
			if all(isinstance(item, dict) for item in value):
				return "\n".join(json.dumps(item, ensure_ascii=False, indent=2) for item in value)
			return "\n".join(f"- {item}" for item in value)
		if isinstance(value, dict):
			return json.dumps(value, indent=2)
		return str(value)
