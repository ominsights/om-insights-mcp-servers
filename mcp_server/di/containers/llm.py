"""LLM provider wiring for template tools."""

from dependency_injector import containers, providers

from mcp_server.executor.llm.factory import create_llm_client


def create_configured_llm_client(config: dict):
	"""Create LLM client from the container-owned config."""
	return create_llm_client(config)


class LLMContainer(containers.DeclarativeContainer):
	"""Provider-routed LLM client for template execution."""

	config = providers.Configuration()

	llm_client = providers.Singleton(create_configured_llm_client, config)

	default_model = providers.Callable(
		lambda llm_cfg: llm_cfg.get("bedrock_model") if llm_cfg.get("provider") == "bedrock"
		else llm_cfg.get("openai_model"),
		config.llm,
	)
