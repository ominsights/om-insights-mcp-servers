# mcp_server/executor/factory.py
"""
Executor Factory
================

Factory functions for creating configured executors.

Usage:
    from mcp_server.executor.factory import create_smart_template_executor
    
    executor = create_smart_template_executor(db)
    result = await executor.execute(tool, context, input_data)
"""

from typing import Optional, Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.executor.llm_client import BedrockLLMClient, MockLLMClient
from mcp_server.executor.resolvers import ResolverRegistry, DocumentResolver
from mcp_server.executor.template_executor import TemplateExecutor


def create_template_executor(db: AsyncIOMotorDatabase, *, use_mock_llm: bool = False,
		bedrock_client: Optional[Any] = None, default_model: str = "anthropic.claude-3-haiku-20240307-v1:0",
		default_max_tokens: int = 1000, default_temperature: float = 0.3, max_document_chunks: int = 100,
		max_document_content_length: int = 100_000) -> TemplateExecutor:
	"""
	Create a configured TemplateExecutor.
	
	Args:
		db: MongoDB database connection
		use_mock_llm: Use mock LLM client (for testing)
		bedrock_client: Optional pre-configured Bedrock client
		default_model: Default LLM model
		default_max_tokens: Default max output tokens
		default_temperature: Default sampling temperature
		max_document_chunks: Max chunks per document
		max_document_content_length: Max content length per document
	
	Returns:
		Configured TemplateExecutor
	"""
	# Create LLM client
	if use_mock_llm:
		llm_client=MockLLMClient()
	else:
		llm_client=BedrockLLMClient(bedrock_client=bedrock_client)
	
	# Create resolver registry with document resolver
	resolver_registry=ResolverRegistry()
	resolver_registry.register(
		DocumentResolver(db=db, max_chunks=max_document_chunks, max_content_length=max_document_content_length))
	
	# Create executor
	return TemplateExecutor(llm_client=llm_client, resolver_registry=resolver_registry, default_model=default_model,
		default_max_tokens=default_max_tokens, default_temperature=default_temperature)


def create_resolver_registry(db: AsyncIOMotorDatabase, *, include_document_resolver: bool = True,
		max_document_chunks: int = 100, max_document_content_length: int = 100_000) -> ResolverRegistry:
	"""
	Create a configured ResolverRegistry.
	
	Args:
		db: MongoDB database connection
		include_document_resolver: Include document resolver
		max_document_chunks: Max chunks per document
		max_document_content_length: Max content length per document
	
	Returns:
		Configured ResolverRegistry
	"""
	registry=ResolverRegistry()
	
	if include_document_resolver:
		registry.register(
			DocumentResolver(db=db, max_chunks=max_document_chunks, max_content_length=max_document_content_length))
	
	return registry