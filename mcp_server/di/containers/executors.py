"""Template and native executor wiring."""

from dependency_injector import containers, providers

from mcp_server.config.settings import LLMSettings
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.template_executor import TemplateExecutor


class ExecutionContainer(containers.DeclarativeContainer):
	"""Implementation-specific executors behind ToolExecutor."""

	llm_settings = providers.Dependency(instance_of=LLMSettings)
	llm_client = providers.Dependency()
	default_model = providers.Dependency()
	input_resolver_registry = providers.Dependency()
	native_handler_registry = providers.Dependency()

	template_executor = providers.Singleton(
		TemplateExecutor,
		llm_client=llm_client,
		input_resolver_registry=input_resolver_registry,
		default_model=default_model,
		default_max_tokens=llm_settings.provided.default_max_tokens,
		default_temperature=llm_settings.provided.default_temperature,
	)

	native_executor = providers.Singleton(
		NativeExecutor,
		native_handler_registry=native_handler_registry,
		input_resolver_registry=input_resolver_registry,
	)
