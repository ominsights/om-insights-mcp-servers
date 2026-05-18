from mcp_server.di.containers.llm import LLMContainer


def test_llm_container_uses_container_owned_config(monkeypatch):
	seen = {}
	client = object()

	def fake_create_llm_client(config):
		seen.update(config)
		return client

	monkeypatch.setattr("mcp_server.di.containers.llm.create_llm_client", fake_create_llm_client)

	container = LLMContainer()
	container.config.from_dict({"llm": {"provider": "local", "openai_model": "test-model"}})

	assert container.llm_client() is client
	assert seen == {"llm": {"provider": "local", "openai_model": "test-model"}}
