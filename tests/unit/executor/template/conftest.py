import pytest

from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.executor.template_tools.prompt_renderer import TemplatePromptRenderer
from tests.unit.support.fakes.llm import RecordingLLMClient
from tests.unit.support.fakes.resolvers import FakeDocumentResolver


@pytest.fixture
def llm_client():
	return RecordingLLMClient()


@pytest.fixture
def input_resolver_registry():
	registry = InputResolverRegistry()
	registry.register(FakeDocumentResolver())
	return registry


@pytest.fixture
def executor(llm_client, input_resolver_registry):
	return TemplateExecutor(
		llm_client=llm_client,
		input_resolver_registry=input_resolver_registry,
	)


@pytest.fixture
def prompt_renderer():
	return TemplatePromptRenderer()
