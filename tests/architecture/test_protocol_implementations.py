import inspect
from typing import Any, get_type_hints

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.business_service.protocols import DocumentCorpusProtocol
from mcp_server.catalog.protocols import ToolCatalogProtocol
from mcp_server.catalog.tool_catalog import ToolCatalog
from mcp_server.executor.handlers.base import BaseNativeHandler
from mcp_server.executor.handlers.protocols import HandlerRegistryProtocol, NativeToolProtocol
from mcp_server.executor.handlers.registry import HandlerRegistry
from mcp_server.executor.llm.bedrock_client import BedrockLLMClient
from mcp_server.executor.llm.local_client import LocalDeterministicLLMClient
from mcp_server.executor.llm.openai_client import OpenAILLMClient
from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.executor.llm.routing_client import RoutingLLMClient
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.protocols import (
	NativeExecutorProtocol,
	TemplateExecutorProtocol,
	ToolExecutorProtocol,
	ToolImplementationExecutorProtocol,
)
from mcp_server.executor.resolvers.base import BaseResolver, ResolverRegistry
from mcp_server.executor.resolvers.protocols import InputResolverProtocol, ResolverRegistryProtocol
from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.executor.tool_executor import ToolExecutor
from mcp_server.models.execution_result import ExecutionResult


def test_executor_protocols_have_explicit_implementers_for_ide_navigation():
	assert ToolExecutorProtocol in inspect.getmro(ToolExecutor)
	assert ToolImplementationExecutorProtocol in inspect.getmro(TemplateExecutorProtocol)
	assert ToolImplementationExecutorProtocol in inspect.getmro(NativeExecutorProtocol)
	assert TemplateExecutorProtocol in inspect.getmro(TemplateExecutor)
	assert NativeExecutorProtocol in inspect.getmro(NativeExecutor)
	assert hasattr(TemplateExecutor, "fill_template")


def test_tool_executor_execute_signature_matches_executor_protocol_for_ide_navigation():
	protocol_signature=inspect.signature(ToolExecutorProtocol.execute)
	implementation_signature=inspect.signature(ToolExecutor.execute)

	for name, protocol_parameter in protocol_signature.parameters.items():
		assert name in implementation_signature.parameters
		assert implementation_signature.parameters[name].kind == protocol_parameter.kind

	implementation_hints=get_type_hints(ToolExecutor.execute)
	assert implementation_hints["kwargs"] is Any
	assert implementation_hints["return"] is ExecutionResult

def test_handler_and_resolver_protocols_have_explicit_implementers_for_ide_navigation():
	assert NativeToolProtocol in inspect.getmro(BaseNativeHandler)
	assert HandlerRegistryProtocol in inspect.getmro(HandlerRegistry)
	assert InputResolverProtocol in inspect.getmro(BaseResolver)
	assert ResolverRegistryProtocol in inspect.getmro(ResolverRegistry)


def test_provider_and_adapter_protocols_have_explicit_implementers_for_ide_navigation():
	assert LLMClientProtocol in inspect.getmro(OpenAILLMClient)
	assert LLMClientProtocol in inspect.getmro(BedrockLLMClient)
	assert LLMClientProtocol in inspect.getmro(LocalDeterministicLLMClient)
	assert LLMClientProtocol in inspect.getmro(RoutingLLMClient)
	assert DocumentCorpusProtocol in inspect.getmro(BusinessServiceDocumentCorpus)
	assert ToolCatalogProtocol in inspect.getmro(ToolCatalog)
