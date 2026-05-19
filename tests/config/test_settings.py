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
	assert settings.llm.provider == "local"
	assert settings.retrieval.vector_index_name == "custom_vector_index"
	assert settings.retrieval.embedding.provider == "openai"
	assert settings.retrieval.embedding.model == "text-embedding-3-small"
	assert settings.retrieval.embedding.resolved_dimensions == 1536
	assert settings.execution.timeouts_seconds["standard"] == 2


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

	config = config_loader.load_config()
	settings = load_settings(config)

	assert settings.retrieval.embedding.provider == "bedrock"
	assert settings.retrieval.embedding.model == "amazon.titan-embed-text-v2:0"
	assert settings.retrieval.embedding.resolved_dimensions == 1024
	assert settings.retrieval.embedding.required_provider == "bedrock"
	assert settings.retrieval.embedding.required_model == "amazon.titan-embed-text-v2:0"
	assert settings.retrieval.embedding.required_dimensions == 1024
