import pytest

from mcp_server.config import loader as config_loader
from mcp_server.config.settings import MCPServerSettings, load_settings


def test_load_settings_validates_yaml_shape():
	settings = load_settings(
		{
			"server": {"name": "test", "version": "1", "port": 8001, "transport": "streamable-http"},
			"llm": {"provider": "local", "openai_model": "test-model"},
			"resolver": {"max_chunks": 5, "max_content_length": 500},
			"retrieval": {"vector_index_name": "custom_vector_index"},
			"mongo": {"database": "mcp-server"},
			"redis": {"host": "localhost", "port": 6379},
			"catalog": {"cache_ttl_seconds": 60, "enable_redis_cache": False},
			"execution": {"timeouts_seconds": {"fast": 1, "standard": 2, "slow": 3}},
		}
	)

	assert isinstance(settings, MCPServerSettings)
	assert settings.server.environment == "local"
	assert settings.llm.provider == "local"
	assert settings.llm.request_timeout_seconds == 120.0
	assert settings.retrieval.vector_index_name == "custom_vector_index"
	assert settings.retrieval.embedding.provider == "openai"
	assert settings.retrieval.embedding.model == "text-embedding-3-small"
	assert settings.retrieval.embedding.resolved_dimensions == 1536
	assert settings.retrieval.embedding.timeout_seconds == 8.0
	assert settings.retrieval.embedding.max_retries == 2
	assert settings.execution.timeouts_seconds["standard"] == 2
	assert settings.legal_authority.provider == "indian_kanoon"
	assert settings.legal_authority.indian_kanoon.result_limit == 8


def test_load_settings_fails_fast_on_unknown_config_key():
	with pytest.raises(RuntimeError, match="Invalid MCP Server configuration"):
		load_settings({"execution": {"timeouts_seconds": {"standard": 30}}, "unknown": {"x": 1}})


def test_load_settings_requires_positive_execution_timeouts():
	with pytest.raises(RuntimeError, match="must be positive"):
		load_settings({"execution": {"timeouts_seconds": {"standard": 0}}})


def test_load_config_applies_vector_index_env_override(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	monkeypatch.setenv("MCP_VECTOR_INDEX_NAME", "custom_vector_index")

	config = config_loader.load_config()

	assert config["retrieval"]["vector_index_name"] == "custom_vector_index"


def test_load_config_applies_embedding_env_overrides(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	monkeypatch.setenv("MCP_EMBEDDING_PROVIDER", "bedrock")
	monkeypatch.setenv("MCP_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0")
	monkeypatch.setenv("MCP_EMBEDDING_DIMENSIONS", "1024")
	monkeypatch.setenv("MCP_REQUIRED_EMBEDDING_PROVIDER", "bedrock")
	monkeypatch.setenv("MCP_REQUIRED_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0")
	monkeypatch.setenv("MCP_REQUIRED_EMBEDDING_DIMENSIONS", "1024")
	monkeypatch.setenv("MCP_EMBEDDING_TIMEOUT_SECONDS", "4.5")
	monkeypatch.setenv("MCP_EMBEDDING_MAX_RETRIES", "4")
	monkeypatch.setenv("MCP_EMBEDDING_CIRCUIT_FAILURE_THRESHOLD", "2")
	monkeypatch.setenv("MCP_EMBEDDING_STARTUP_PROBE_ENABLED", "true")

	config = config_loader.load_config()
	settings = load_settings(config)

	assert settings.retrieval.embedding.provider == "bedrock"
	assert settings.retrieval.embedding.model == "amazon.titan-embed-text-v2:0"
	assert settings.retrieval.embedding.resolved_dimensions == 1024
	assert settings.retrieval.embedding.required_provider == "bedrock"
	assert settings.retrieval.embedding.required_model == "amazon.titan-embed-text-v2:0"
	assert settings.retrieval.embedding.required_dimensions == 1024
	assert settings.retrieval.embedding.timeout_seconds == 4.5
	assert settings.retrieval.embedding.max_retries == 4
	assert settings.retrieval.embedding.circuit_breaker_failure_threshold == 2
	assert settings.retrieval.embedding.startup_probe_enabled is True


def test_load_config_applies_llm_timeout_env_overrides(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	monkeypatch.setenv("MCP_LLM_REQUEST_TIMEOUT_SECONDS", "12.5")
	monkeypatch.setenv("MCP_LLM_MAX_RETRIES", "5")

	config = config_loader.load_config()
	settings = load_settings(config)

	assert settings.llm.request_timeout_seconds == 12.5
	assert settings.llm.max_retries == 5


def test_load_config_applies_execution_timeout_env_overrides(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	monkeypatch.setenv("MCP_EXECUTION_TIMEOUT_FAST_SECONDS", "6")
	monkeypatch.setenv("MCP_EXECUTION_TIMEOUT_STANDARD_SECONDS", "42")
	monkeypatch.setenv("MCP_EXECUTION_TIMEOUT_SLOW_SECONDS", "120")

	config = config_loader.load_config()
	settings = load_settings(config)

	assert settings.execution.timeouts_seconds == {"fast": 6.0, "standard": 42.0, "slow": 120.0}


def test_load_config_applies_legal_authority_env_overrides(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	monkeypatch.setenv("MCP_INDIAN_KANOON_BASE_URL", "https://authority.example")
	monkeypatch.setenv("MCP_INDIAN_KANOON_PUBLIC_BASE_URL", "https://authority-public.example")
	monkeypatch.setenv("MCP_INDIAN_KANOON_API_TOKEN", "test-token")
	monkeypatch.setenv("MCP_INDIAN_KANOON_TIMEOUT_SECONDS", "3.5")
	monkeypatch.setenv("MCP_INDIAN_KANOON_RESULT_LIMIT", "5")
	monkeypatch.setenv("MCP_INDIAN_KANOON_SEARCH_MAX_CITES", "7")
	monkeypatch.setenv("MCP_INDIAN_KANOON_FRAGMENT_HYDRATION_LIMIT", "2")
	monkeypatch.setenv("MCP_INDIAN_KANOON_FRAGMENT_MAX_CHARS", "900")
	monkeypatch.setenv("MCP_INDIAN_KANOON_DOCUMENT_HYDRATION_LIMIT", "2")
	monkeypatch.setenv("MCP_INDIAN_KANOON_DOCUMENT_HYDRATION_MAX_DOCSIZE_CHARS", "123456")
	monkeypatch.setenv("MCP_INDIAN_KANOON_DOCUMENT_EXCERPT_MAX_CHARS", "1200")
	monkeypatch.setenv("MCP_INDIAN_KANOON_DOCUMENT_MAX_CITES", "9")
	monkeypatch.setenv("MCP_INDIAN_KANOON_DOCUMENT_MAX_CITED_BY", "11")
	monkeypatch.setenv("MCP_INDIAN_KANOON_MAX_RETRIES", "1")

	config = config_loader.load_config()
	settings = load_settings(config)

	provider = settings.legal_authority.indian_kanoon
	assert provider.base_url == "https://authority.example"
	assert provider.public_base_url == "https://authority-public.example"
	assert provider.api_token == "test-token"
	assert provider.timeout_seconds == 3.5
	assert provider.result_limit == 5
	assert provider.search_max_cites == 7
	assert provider.fragment_hydration_limit == 2
	assert provider.fragment_max_chars == 900
	assert provider.document_hydration_limit == 2
	assert provider.document_hydration_max_docsize_chars == 123456
	assert provider.document_excerpt_max_chars == 1200
	assert provider.document_max_cites == 9
	assert provider.document_max_cited_by == 11
	assert provider.max_retries == 1


def test_load_config_leaves_legal_authority_token_empty_without_canonical_env(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})

	config = config_loader.load_config()
	settings = load_settings(config)

	assert settings.legal_authority.indian_kanoon.api_token == ""


def test_load_config_applies_server_environment_env_overrides(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	monkeypatch.setenv("ENVIRONMENT", "production")
	monkeypatch.setenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS", "true")

	config = config_loader.load_config()
	settings = load_settings(config)

	assert settings.server.environment == "production"
	assert settings.server.allow_local_llm_provider_for_tests is True
