import pytest

from mcp_server.config.settings import MCPServerSettings, load_settings


def test_load_settings_validates_yaml_shape():
	settings = load_settings(
		{
			"server": {"name": "test", "version": "1", "port": 8001, "transport": "streamable-http"},
			"llm": {"provider": "local", "openai_model": "test-model"},
			"resolver": {"max_chunks": 5, "max_content_length": 500},
			"mongo": {"database": "mcp-server"},
			"redis": {"host": "localhost", "port": 6379},
			"catalog": {"cache_ttl_seconds": 60, "enable_redis_cache": False},
			"execution": {"timeouts_seconds": {"fast": 1, "standard": 2, "slow": 3}},
		}
	)

	assert isinstance(settings, MCPServerSettings)
	assert settings.llm.provider == "local"
	assert settings.execution.timeouts_seconds["standard"] == 2


def test_load_settings_fails_fast_on_unknown_config_key():
	with pytest.raises(RuntimeError, match="Invalid MCP Server configuration"):
		load_settings({"execution": {"timeouts_seconds": {"standard": 30}}, "unknown": {"x": 1}})


def test_load_settings_requires_positive_execution_timeouts():
	with pytest.raises(RuntimeError, match="must be positive"):
		load_settings({"execution": {"timeouts_seconds": {"standard": 0}}})
