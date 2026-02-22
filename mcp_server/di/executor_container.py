# mcp_server/di/executor_container.py
"""
Executor DI Container
=====================

Dependency injection container for MCP Server executors.
Following Context Engine's pattern.

Provides BOTH template and native executors with shared infrastructure:
- Resolvers (shared by both)
- LLM client (template only)
- Handler registry (native only)

Usage:
    container = ExecutorContainer()
    container.config.from_dict(DEFAULT_CONFIG)
    container.db.override(providers.Object(db_instance))
    
    template_exec = container.template_executor()
    native_exec = container.native_executor()
"""

from dependency_injector import containers, providers

from mcp_server.executor.handlers import HandlerRegistry
from mcp_server.executor.handlers.core import DocumentSearchHandler
from mcp_server.executor.llm_client import BedrockLLMClient, MockLLMClient
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.resolvers import ResolverRegistry, DocumentResolver
from mcp_server.executor.template_executor import TemplateExecutor
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.di")


def _create_resolver_registry(document_resolver: DocumentResolver) -> ResolverRegistry:
	"""Factory function to create and populate resolver registry."""
	registry=ResolverRegistry()
	registry.register(document_resolver)
	logger.info("Resolver registry initialized", resolvers=["document"])
	return registry


def _create_handler_registry(document_search_handler: DocumentSearchHandler, ) -> HandlerRegistry:
	"""Factory function to create and populate handler registry."""
	registry=HandlerRegistry()
	registry.register(document_search_handler)
	logger.info("Handler registry initialized", handlers=registry.list_handlers())
	return registry


class ExecutorContainer(containers.DeclarativeContainer):
	"""
	DI Container for MCP Server executors.
	
	Provides:
	- Resolver registry (SHARED by both executors)
	- LLM client (for template executor)
	- Handler registry (for native executor)
	- Template executor
	- Native executor
	"""
	
	# ═══════════════════════════════════════════════════════════════════════════
	# CONFIGURATION
	# ═══════════════════════════════════════════════════════════════════════════
	
	config=providers.Configuration()
	
	# ═══════════════════════════════════════════════════════════════════════════
	# INFRASTRUCTURE (external dependencies)
	# ═══════════════════════════════════════════════════════════════════════════
	
	db=providers.Dependency()
	vector_store=providers.Dependency()
	
	# ═══════════════════════════════════════════════════════════════════════════
	# SHARED: RESOLVERS (used by BOTH executors)
	# ═══════════════════════════════════════════════════════════════════════════
	
	document_resolver=providers.Singleton(DocumentResolver, db=db, max_chunks=config.resolver.max_chunks,
		max_content_length=config.resolver.max_content_length, )
	
	resolver_registry=providers.Singleton(_create_resolver_registry, document_resolver=document_resolver, )
	
	# ═══════════════════════════════════════════════════════════════════════════
	# TEMPLATE EXECUTOR
	# ═══════════════════════════════════════════════════════════════════════════
	
	llm_client=providers.Singleton(BedrockLLMClient, region=config.aws_region, )
	
	mock_llm_client=providers.Singleton(MockLLMClient)
	
	template_executor=providers.Singleton(TemplateExecutor, llm_client=llm_client, resolver_registry=resolver_registry,
		default_model=config.llm.default_model, default_max_tokens=config.llm.default_max_tokens,
		default_temperature=config.llm.default_temperature, )
	
	mock_template_executor=providers.Singleton(TemplateExecutor, llm_client=mock_llm_client,
		resolver_registry=resolver_registry, default_model=config.llm.default_model,
		default_max_tokens=config.llm.default_max_tokens, default_temperature=config.llm.default_temperature, )
	
	# ═══════════════════════════════════════════════════════════════════════════
	# NATIVE EXECUTOR
	# ═══════════════════════════════════════════════════════════════════════════
	
	# Handlers (add more as you build domain expertise)
	document_search_handler=providers.Singleton(DocumentSearchHandler, db=db, vector_store=vector_store, )
	
	handler_registry=providers.Singleton(_create_handler_registry, document_search_handler=document_search_handler, )
	
	native_executor=providers.Singleton(NativeExecutor, handler_registry=handler_registry,
		resolver_registry=resolver_registry,  # SHARED!
	)


# Default configuration
DEFAULT_CONFIG={"aws_region": "us-east-1", "resolver": {"max_chunks": 100, "max_content_length": 100000, },
	"llm": {"default_model": "anthropic.claude-3-haiku-20240307-v1:0", "default_max_tokens": 1000,
		"default_temperature": 0.3, }, }