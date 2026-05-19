"""Typed settings loader for MCP Server."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from mcp_server.config.loader import loaded_config
from mcp_server.config.settings.models import MCPServerSettings


def load_settings(config: dict[str, Any] | None = None) -> MCPServerSettings:
	"""Validate loaded YAML/env config and return typed settings."""
	raw_config = config if config is not None else loaded_config()
	try:
		return MCPServerSettings.model_validate(raw_config)
	except ValidationError as error:
		raise RuntimeError(f"Invalid MCP Server configuration: {error}") from error
