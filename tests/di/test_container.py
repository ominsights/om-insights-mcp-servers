from mcp_server.config.settings import LLMSettings, MCPServerSettings, ServerSettings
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
	container.server_settings.override(ServerSettings(allow_local_llm_provider_for_tests=True))

	assert container.llm_client() is client
	assert seen["llm"]["provider"] == "local"
	assert seen["llm"]["openai_model"] == "test-model"
	assert seen["server"]["allow_local_llm_provider_for_tests"] is True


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


def test_executor_container_wires_embedding_provider_from_typed_settings():
	container = ExecutorContainer()
	settings = MCPServerSettings.model_validate(
		{
			"llm": {"provider": "local", "openai_api_key": "test-key"},
			"retrieval": {"embedding": {"provider": "openai", "dimensions": 2}},
		}
	)

	container.settings.override(settings)

	embedding_provider = container.embedding_provider()
	assert embedding_provider.provider == "openai"
	assert embedding_provider.model == "text-embedding-3-small"
	assert embedding_provider.dimensions == 2
