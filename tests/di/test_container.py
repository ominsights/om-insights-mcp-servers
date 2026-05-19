from mcp_server.config.settings import LLMSettings, MCPServerSettings
from mcp_server.di.containers.llm import LLMContainer
from mcp_server.di.executor_container import ExecutorContainer


def test_llm_container_uses_container_owned_config(monkeypatch):
	seen = {}
	client = object()

	def fake_create_llm_client(config):
		seen.update(config)
		return client

	monkeypatch.setattr("mcp_server.di.containers.llm.create_llm_client", fake_create_llm_client)

	container = LLMContainer()
	container.llm_settings.override(LLMSettings(provider="local", openai_model="test-model"))

	assert container.llm_client() is client
	assert seen["llm"]["provider"] == "local"
	assert seen["llm"]["openai_model"] == "test-model"


def test_executor_container_requires_typed_settings():
	container = ExecutorContainer()
	settings = MCPServerSettings.model_validate(
		{
			"llm": {"provider": "local", "openai_model": "container-model"},
			"resolver": {"max_chunks": 7, "max_content_length": 7000},
		}
	)

	container.settings.override(settings)

	assert container.llm.default_model() == "container-model"
