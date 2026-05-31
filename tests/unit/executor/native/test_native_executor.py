# tests/unit/executor/native/test_native_executor.py
"""
Tests for NativeExecutor
"""

from typing import Dict, Any

import pytest

from mcp_server.exceptions import NativeExecutionError
from mcp_server.executor.handlers.native_handler_base import NativeToolHandlerBase
from mcp_server.executor.handlers.native_handler_registry import NativeHandlerRegistry
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.resolvers.input_resolver_base import InputResolverBase
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.models.tool import Tool


class MockDocumentResolver(InputResolverBase):
	"""Mock document resolver for testing."""
	
	@property
	def resolver_type(self) -> str:
		return "document"
	
	@property
	def input_field(self) -> str:
		return "document_id"
	
	@property
	def output_field(self) -> str:
		return "document_text"
	
	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> str:
		return f"Resolved content for {input_value}"


class MockSearchHandler(NativeToolHandlerBase):
	"""Mock search handler for testing."""
	
	@property
	def slug(self) -> str:
		return "mock_search"
	
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		return {"results": [{"id": "1", "text": "Result 1", "score": 0.95},
							{"id": "2", "text": "Result 2", "score": 0.85}, ], "query": input_data.get("query", ""),
				"document_text_received": "document_text" in input_data}


class FailingHandler(NativeToolHandlerBase):
	"""Handler that always fails for testing."""
	
	@property
	def slug(self) -> str:
		return "failing_handler"
	
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		raise ValueError("Intentional failure for testing")


def create_test_tool(handler: str = "mock_search") -> Tool:
	"""Create a test native tool."""
	return Tool(tool_id="test_native_001", name="Test Native Tool", slug="test_native", description="Test native tool",
				short_description="Test", category="search", input_schema={"type": "object",
																		   "properties": {"query": {"type": "string"},
																						  "document_id": {
																							  "type": "string"}}},
				implementation={"type": "native", "handler": handler})


@pytest.fixture
def input_resolver_registry():
	"""Create input resolver registry with mock resolver."""
	registry=InputResolverRegistry()
	registry.register(MockDocumentResolver())
	return registry


@pytest.fixture
def native_handler_registry():
	"""Create native handler registry with mock handlers."""
	registry=NativeHandlerRegistry()
	registry.register(MockSearchHandler())
	registry.register(FailingHandler())
	return registry


@pytest.fixture
def executor(native_handler_registry, input_resolver_registry):
	"""Create NativeExecutor with mocks."""
	return NativeExecutor(native_handler_registry=native_handler_registry, input_resolver_registry=input_resolver_registry)


class TestNativeExecutor:
	"""Tests for NativeExecutor."""
	
	@pytest.mark.asyncio
	async def test_execute_basic(self, executor):
		"""Test basic native execution."""
		tool=create_test_tool()
		context={"business_id": "test_business"}
		input_data={"query": "test query"}
		
		result=await executor.execute(tool, context, input_data)
		
		assert result.success is True
		assert "results" in result.data
		assert len(result.data["results"])==2
		assert result.data["query"]=="test query"
	
	@pytest.mark.asyncio
	async def test_execute_with_resolver(self, executor):
		"""Test execution with document resolution."""
		tool=create_test_tool()
		context={"business_id": "test_business"}
		input_data={"query": "test", "document_id": "doc_123"}
		
		result=await executor.execute(tool, context, input_data)
		
		assert result.success is True
		assert result.data["document_text_received"] is True
		assert "document" in result.resolvers_applied
	
	@pytest.mark.asyncio
	async def test_execute_missing_handler_config(self, executor):
		"""Test error when handler not specified in tool."""
		tool=create_test_tool()
		tool.implementation={"type": "native"}  # No handler
		context={"business_id": "test_business"}
		input_data={"query": "test"}
		
		with pytest.raises(NativeExecutionError) as exc_info:
			await executor.execute(tool, context, input_data)
		
		assert "missing handler" in str(exc_info.value).lower()
	
	@pytest.mark.asyncio
	async def test_execute_handler_not_found(self, executor):
		"""Test error when handler not in registry."""
		tool=create_test_tool(handler="nonexistent_handler")
		context={"business_id": "test_business"}
		input_data={"query": "test"}
		
		with pytest.raises(NativeExecutionError) as exc_info:
			await executor.execute(tool, context, input_data)
		
		assert "not found" in str(exc_info.value).lower()
	
	@pytest.mark.asyncio
	async def test_execute_handler_failure(self, executor):
		"""Test error handling when handler fails."""
		tool=create_test_tool(handler="failing_handler")
		context={"business_id": "test_business"}
		input_data={"query": "test"}
		
		with pytest.raises(NativeExecutionError) as exc_info:
			await executor.execute(tool, context, input_data)
		
		assert "failed" in str(exc_info.value).lower()
	
	@pytest.mark.asyncio
	async def test_latency_tracking(self, executor):
		"""Test that latency is tracked."""
		tool=create_test_tool()
		context={"business_id": "test_business"}
		input_data={"query": "test"}
		
		result=await executor.execute(tool, context, input_data)
		
		assert result.latency_ms >= 0


class TestNativeHandlerRegistry:
	"""Tests for NativeHandlerRegistry."""
	
	def test_register_and_get(self, native_handler_registry):
		"""Test registering and retrieving handlers."""
		handler=native_handler_registry.get("mock_search")
		assert handler is not None
		assert handler.slug=="mock_search"
	
	def test_get_nonexistent(self, native_handler_registry):
		"""Test getting nonexistent handler."""
		handler=native_handler_registry.get("nonexistent")
		assert handler is None
	
	def test_list_handlers(self, native_handler_registry):
		"""Test listing handlers."""
		handlers=native_handler_registry.list_handlers()
		assert "mock_search" in handlers
		assert "failing_handler" in handlers
	
	def test_contains(self, native_handler_registry):
		"""Test contains check."""
		assert "mock_search" in native_handler_registry
		assert "nonexistent" not in native_handler_registry


if __name__=="__main__":
	pytest.main([__file__, "-v"])
