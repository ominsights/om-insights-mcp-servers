import inspect
from typing import Any, get_type_hints

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.indian_kanoon.provider import IndianKanoonAuthorityProvider
from mcp_server.retrieval.protocols import DocumentCorpusProtocol
from mcp_server.tool_catalog.protocols import (
	ToolAnalyticsStoreProtocol,
	ToolCatalogProtocol,
	ToolCatalogRepositoryProtocol,
)
from mcp_server.tool_catalog.facade import ToolCatalog
from mcp_server.tool_catalog.repository import MongoToolCatalogRepository
from mcp_server.executor.handlers.native_handler_base import NativeToolHandlerBase
from mcp_server.executor.handlers.protocols import NativeHandlerRegistryProtocol, NativeToolHandlerProtocol
from mcp_server.executor.handlers.native_handler_registry import NativeHandlerRegistry
from mcp_server.executor.llm.bedrock_client import BedrockLLMClient
from mcp_server.executor.llm.local_client import LocalDeterministicLLMClient
from mcp_server.executor.llm.openai_client import OpenAILLMClient
from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.executor.llm.routing_client import RoutingLLMClient
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.protocols import (
	ToolExecutorProtocol,
	ToolImplementationExecutorProtocol,
)
from mcp_server.executor.resolvers.input_resolver_base import InputResolverBase
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.executor.resolvers.protocols import InputResolverProtocol, InputResolverRegistryProtocol
from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.executor.tool_executor import ToolExecutor
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.services.legal_authority.protocols import (
	LegalAuthorityProviderProtocol,
	LegalAuthoritySearchServiceProtocol,
)
from mcp_server.services.legal_authority.service import LegalAuthoritySearchService


def test_executor_protocols_have_explicit_implementers_for_ide_navigation():
	assert ToolExecutorProtocol in inspect.getmro(ToolExecutor)
	assert ToolImplementationExecutorProtocol in inspect.getmro(TemplateExecutor)
	assert ToolImplementationExecutorProtocol in inspect.getmro(NativeExecutor)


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
	assert NativeToolHandlerProtocol in inspect.getmro(NativeToolHandlerBase)
	assert NativeHandlerRegistryProtocol in inspect.getmro(NativeHandlerRegistry)
	assert InputResolverProtocol in inspect.getmro(InputResolverBase)
	assert InputResolverRegistryProtocol in inspect.getmro(InputResolverRegistry)


def test_provider_and_adapter_protocols_have_explicit_implementers_for_ide_navigation():
	assert LLMClientProtocol in inspect.getmro(OpenAILLMClient)
	assert LLMClientProtocol in inspect.getmro(BedrockLLMClient)
	assert LLMClientProtocol in inspect.getmro(LocalDeterministicLLMClient)
	assert LLMClientProtocol in inspect.getmro(RoutingLLMClient)
	assert DocumentCorpusProtocol in inspect.getmro(BusinessServiceDocumentCorpus)
	assert ToolCatalogProtocol in inspect.getmro(ToolCatalog)
	assert ToolCatalogRepositoryProtocol in inspect.getmro(MongoToolCatalogRepository)
	assert ToolAnalyticsStoreProtocol in inspect.getmro(MongoToolCatalogRepository)
	assert LegalAuthorityProviderProtocol in inspect.getmro(IndianKanoonAuthorityProvider)
	assert LegalAuthoritySearchServiceProtocol in inspect.getmro(LegalAuthoritySearchService)
