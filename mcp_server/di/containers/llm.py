"""LLM provider wiring for template tools."""

from dependency_injector import containers, providers

from mcp_server.config.settings import LLMSettings
from mcp_server.executor.llm.factory import create_llm_client


def create_configured_llm_client(llm_settings: LLMSettings):
	"""Create LLM client from the container-owned config."""
	return create_llm_client({"llm": llm_settings.model_dump(mode="python")})


def select_default_model(llm_settings: LLMSettings) -> str:
	"""Return the default model for the configured provider path."""
	if llm_settings.provider == "bedrock":
		return llm_settings.bedrock_model
	return llm_settings.openai_model


class LLMContainer(containers.DeclarativeContainer):
	"""Provider-routed LLM client for template execution."""

	llm_settings = providers.Dependency(instance_of=LLMSettings)

	llm_client = providers.Singleton(create_configured_llm_client, llm_settings)

	default_model = providers.Callable(select_default_model, llm_settings)
