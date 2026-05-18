"""Configuration loading for MCP Server.

YAML remains the source of truth. Environment variables are applied here so
runtime modules do not read configuration ad hoc.
"""

import os
from pathlib import Path

import yaml

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.config")

CONFIG_FILE = Path(__file__).parent / "mcp_server_config.yaml"
_loaded_config: dict = {}


def load_config() -> dict:
	"""Load YAML config and apply supported environment overrides."""
	global _loaded_config

	if CONFIG_FILE.exists():
		with open(CONFIG_FILE, "r", encoding="utf-8") as handle:
			config = yaml.safe_load(handle) or {}
		logger.info("Configuration loaded", source=str(CONFIG_FILE))
	else:
		logger.warning("Config file not found, using defaults", path=str(CONFIG_FILE))
		config = {}

	if os.getenv("AWS_REGION"):
		config.setdefault("llm", {})["bedrock_region"] = os.getenv("AWS_REGION")

	if os.getenv("MCP_LLM_PROVIDER"):
		config.setdefault("llm", {})["provider"] = os.getenv("MCP_LLM_PROVIDER")

	if os.getenv("OPENAI_API_KEY"):
		config.setdefault("llm", {})["openai_api_key"] = os.getenv("OPENAI_API_KEY")

	if os.getenv("MCP_OPENAI_MODEL"):
		config.setdefault("llm", {})["openai_model"] = os.getenv("MCP_OPENAI_MODEL")

	if os.getenv("MCP_BEDROCK_MODEL"):
		config.setdefault("llm", {})["bedrock_model"] = os.getenv("MCP_BEDROCK_MODEL")

	if os.getenv("REDIS_HOST"):
		config.setdefault("redis", {})["host"] = os.getenv("REDIS_HOST")
	elif os.getenv("REDIS_URL"):
		from urllib.parse import urlparse

		parsed = urlparse(os.getenv("REDIS_URL") or "")
		config.setdefault("redis", {})["url"] = os.getenv("REDIS_URL")
		config.setdefault("redis", {})["host"] = parsed.hostname or "localhost"
		config.setdefault("redis", {})["port"] = parsed.port or 6379
		config.setdefault("redis", {})["use_tls"] = parsed.scheme == "rediss"

	if os.getenv("MCP_PORT"):
		config.setdefault("server", {})["port"] = int(os.getenv("MCP_PORT") or "8001")

	_loaded_config = config
	return config


def loaded_config() -> dict:
	"""Return the last loaded config, loading it if needed."""
	global _loaded_config
	if not _loaded_config:
		_loaded_config = load_config()
	return _loaded_config
