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

	environment = os.getenv("ENVIRONMENT") or os.getenv("APP_ENV")
	if environment:
		config.setdefault("server", {})["environment"] = environment.strip().lower()
	if os.getenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS"):
		config.setdefault("server", {})["allow_local_llm_provider_for_tests"] = (
			os.getenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS", "").lower() in {"1", "true", "yes"}
		)

	if os.getenv("MCP_LLM_PROVIDER"):
		config.setdefault("llm", {})["provider"] = os.getenv("MCP_LLM_PROVIDER")

	if os.getenv("OPENAI_API_KEY"):
		config.setdefault("llm", {})["openai_api_key"] = os.getenv("OPENAI_API_KEY")

	if os.getenv("MCP_OPENAI_MODEL"):
		config.setdefault("llm", {})["openai_model"] = os.getenv("MCP_OPENAI_MODEL")

	if os.getenv("MCP_BEDROCK_MODEL"):
		config.setdefault("llm", {})["bedrock_model"] = os.getenv("MCP_BEDROCK_MODEL")
	if os.getenv("MCP_LLM_REQUEST_TIMEOUT_SECONDS"):
		config.setdefault("llm", {})["request_timeout_seconds"] = float(
			os.getenv("MCP_LLM_REQUEST_TIMEOUT_SECONDS") or "60"
		)
	if os.getenv("MCP_LLM_MAX_RETRIES"):
		config.setdefault("llm", {})["max_retries"] = int(os.getenv("MCP_LLM_MAX_RETRIES") or "3")
	execution_timeouts = config.setdefault("execution", {}).setdefault("timeouts_seconds", {})
	for timeout_class in ("fast", "standard", "slow"):
		env_name = f"MCP_EXECUTION_TIMEOUT_{timeout_class.upper()}_SECONDS"
		if os.getenv(env_name):
			execution_timeouts[timeout_class] = float(os.getenv(env_name) or "0")

	authority_config = config.setdefault("legal_authority", {}).setdefault("indian_kanoon", {})
	if os.getenv("MCP_LEGAL_AUTHORITY_PROVIDER"):
		config.setdefault("legal_authority", {})["provider"] = os.getenv("MCP_LEGAL_AUTHORITY_PROVIDER")
	if os.getenv("MCP_INDIAN_KANOON_BASE_URL"):
		authority_config["base_url"] = os.getenv("MCP_INDIAN_KANOON_BASE_URL")
	if os.getenv("MCP_INDIAN_KANOON_PUBLIC_BASE_URL"):
		authority_config["public_base_url"] = os.getenv("MCP_INDIAN_KANOON_PUBLIC_BASE_URL")
	if os.getenv("MCP_INDIAN_KANOON_API_TOKEN"):
		authority_config["api_token"] = os.getenv("MCP_INDIAN_KANOON_API_TOKEN")
	if os.getenv("MCP_INDIAN_KANOON_TIMEOUT_SECONDS"):
		authority_config["timeout_seconds"] = float(os.getenv("MCP_INDIAN_KANOON_TIMEOUT_SECONDS") or "12")
	if os.getenv("MCP_INDIAN_KANOON_RESULT_LIMIT"):
		authority_config["result_limit"] = int(os.getenv("MCP_INDIAN_KANOON_RESULT_LIMIT") or "8")
	if os.getenv("MCP_INDIAN_KANOON_SEARCH_MAX_CITES"):
		authority_config["search_max_cites"] = int(os.getenv("MCP_INDIAN_KANOON_SEARCH_MAX_CITES") or "5")
	if os.getenv("MCP_INDIAN_KANOON_FRAGMENT_HYDRATION_LIMIT"):
		authority_config["fragment_hydration_limit"] = int(
			os.getenv("MCP_INDIAN_KANOON_FRAGMENT_HYDRATION_LIMIT") or "3"
		)
	if os.getenv("MCP_INDIAN_KANOON_FRAGMENT_MAX_CHARS"):
		authority_config["fragment_max_chars"] = int(os.getenv("MCP_INDIAN_KANOON_FRAGMENT_MAX_CHARS") or "1800")
	if os.getenv("MCP_INDIAN_KANOON_DOCUMENT_HYDRATION_LIMIT"):
		authority_config["document_hydration_limit"] = int(
			os.getenv("MCP_INDIAN_KANOON_DOCUMENT_HYDRATION_LIMIT") or "3"
		)
	if os.getenv("MCP_INDIAN_KANOON_DOCUMENT_HYDRATION_MAX_DOCSIZE_CHARS"):
		authority_config["document_hydration_max_docsize_chars"] = int(
			os.getenv("MCP_INDIAN_KANOON_DOCUMENT_HYDRATION_MAX_DOCSIZE_CHARS") or "300000"
		)
	if os.getenv("MCP_INDIAN_KANOON_DOCUMENT_EXCERPT_MAX_CHARS"):
		authority_config["document_excerpt_max_chars"] = int(
			os.getenv("MCP_INDIAN_KANOON_DOCUMENT_EXCERPT_MAX_CHARS") or "2600"
		)
	if os.getenv("MCP_INDIAN_KANOON_DOCUMENT_MAX_CITES"):
		authority_config["document_max_cites"] = int(os.getenv("MCP_INDIAN_KANOON_DOCUMENT_MAX_CITES") or "10")
	if os.getenv("MCP_INDIAN_KANOON_DOCUMENT_MAX_CITED_BY"):
		authority_config["document_max_cited_by"] = int(
			os.getenv("MCP_INDIAN_KANOON_DOCUMENT_MAX_CITED_BY") or "10"
		)
	if os.getenv("MCP_INDIAN_KANOON_MAX_RETRIES"):
		authority_config["max_retries"] = int(os.getenv("MCP_INDIAN_KANOON_MAX_RETRIES") or "2")

	vector_index_name = os.getenv("MCP_VECTOR_INDEX_NAME") or os.getenv("VECTOR_INDEX_NAME")
	if vector_index_name:
		config.setdefault("retrieval", {})["vector_index_name"] = vector_index_name
	embedding_config = config.setdefault("retrieval", {}).setdefault("embedding", {})
	embedding_provider = os.getenv("MCP_EMBEDDING_PROVIDER") or os.getenv("EMBEDDING_PROVIDER")
	if embedding_provider:
		embedding_config["provider"] = embedding_provider.lower()
	openai_embedding_model = os.getenv("MCP_OPENAI_EMBEDDING_MODEL") or os.getenv("OPENAI_EMBEDDING_MODEL")
	if openai_embedding_model:
		embedding_config["openai_model"] = openai_embedding_model
	bedrock_embedding_model = os.getenv("MCP_EMBEDDING_MODEL") or os.getenv("EMBEDDING_MODEL_ID")
	if bedrock_embedding_model:
		embedding_config["bedrock_model"] = bedrock_embedding_model
	embedding_dimensions = os.getenv("MCP_EMBEDDING_DIMENSIONS") or os.getenv("EMBEDDING_DIMENSIONS")
	if embedding_dimensions:
		embedding_config["dimensions"] = int(embedding_dimensions)
	if os.getenv("MCP_EMBEDDING_TIMEOUT_SECONDS"):
		embedding_config["timeout_seconds"] = float(os.getenv("MCP_EMBEDDING_TIMEOUT_SECONDS") or "8")
	if os.getenv("MCP_EMBEDDING_MAX_RETRIES"):
		embedding_config["max_retries"] = int(os.getenv("MCP_EMBEDDING_MAX_RETRIES") or "2")
	if os.getenv("MCP_EMBEDDING_RETRY_BASE_DELAY_SECONDS"):
		embedding_config["retry_base_delay_seconds"] = float(
			os.getenv("MCP_EMBEDDING_RETRY_BASE_DELAY_SECONDS") or "0.2"
		)
	if os.getenv("MCP_EMBEDDING_RETRY_MAX_DELAY_SECONDS"):
		embedding_config["retry_max_delay_seconds"] = float(
			os.getenv("MCP_EMBEDDING_RETRY_MAX_DELAY_SECONDS") or "2.0"
		)
	if os.getenv("MCP_EMBEDDING_RETRY_JITTER_SECONDS"):
		embedding_config["retry_jitter_seconds"] = float(os.getenv("MCP_EMBEDDING_RETRY_JITTER_SECONDS") or "0.1")
	if os.getenv("MCP_EMBEDDING_CIRCUIT_FAILURE_THRESHOLD"):
		embedding_config["circuit_breaker_failure_threshold"] = int(
			os.getenv("MCP_EMBEDDING_CIRCUIT_FAILURE_THRESHOLD") or "3"
		)
	if os.getenv("MCP_EMBEDDING_CIRCUIT_RESET_SECONDS"):
		embedding_config["circuit_breaker_reset_seconds"] = float(
			os.getenv("MCP_EMBEDDING_CIRCUIT_RESET_SECONDS") or "30"
		)
	if os.getenv("MCP_EMBEDDING_STARTUP_PROBE_ENABLED"):
		embedding_config["startup_probe_enabled"] = (
			os.getenv("MCP_EMBEDDING_STARTUP_PROBE_ENABLED", "").lower() in {"1", "true", "yes"}
		)
	required_provider = os.getenv("MCP_REQUIRED_EMBEDDING_PROVIDER") or os.getenv("REQUIRED_EMBEDDING_PROVIDER")
	if required_provider:
		embedding_config["required_provider"] = required_provider.lower()
	required_model = os.getenv("MCP_REQUIRED_EMBEDDING_MODEL") or os.getenv("REQUIRED_EMBEDDING_MODEL")
	if required_model:
		embedding_config["required_model"] = required_model
	required_dimensions = os.getenv("MCP_REQUIRED_EMBEDDING_DIMENSIONS") or os.getenv("REQUIRED_EMBEDDING_DIMENSIONS")
	if required_dimensions:
		embedding_config["required_dimensions"] = int(required_dimensions)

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
