# tests/executor/test_template_executor.py
"""
Tests for TemplateExecutor
"""

from typing import Dict, Any

import pytest

from mcp_server.exceptions import TemplateExecutionError
from mcp_server.executor.resolvers import ResolverRegistry, BaseResolver
from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.models.tool import Tool


class MockLLMClient:
    """Mock LLM client for testing - returns predictable responses."""
    
    async def invoke(
        self,
        prompt: str,
        *,
        system_prompt=None,
        model: str,
        max_tokens: int,
        temperature: float
    ) -> tuple[str, int]:
        """Return mock response based on prompt content."""
        prompt_lower = prompt.lower()
        
        if "summarize" in prompt_lower:
            response = "This is a mock summary of the document."
        elif "analyze" in prompt_lower:
            response = "Analysis complete with key findings."
        else:
            response = f"Mock response for prompt."
        
        # Mock token count
        mock_tokens = (len(prompt) + len(response)) // 4
        return response, mock_tokens


class MockDocumentResolver(BaseResolver):
    """Mock document resolver for testing."""
    
    def __init__(self, mock_content: str = "This is mock document content."):
        self._mock_content = mock_content
    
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
        return self._mock_content


def create_test_tool(
    prompt_template: str = "Summarize: {document_text}",
    system_prompt: str = "You are a helpful assistant."
) -> Tool:
    """Create a test tool."""
    return Tool(
        tool_id="test_tool_001",
        name="Test Summarizer",
        slug="test_summarizer",
        description="Test tool for summarization",
        short_description="Test summarizer",
        category="analysis",
        input_schema={
            "type": "object",
            "properties": {
                "document_id": {"type": "string"},
                "document_text": {"type": "string"}
            }
        },
        implementation={
            "type": "template",
            "prompt_template": prompt_template,
            "system_prompt": system_prompt,
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 500,
            "temperature": 0.3
        }
    )


@pytest.fixture
def mock_llm_client():
    """Create mock LLM client."""
    return MockLLMClient()


@pytest.fixture
def resolver_registry():
    """Create resolver registry with mock document resolver."""
    registry = ResolverRegistry()
    registry.register(MockDocumentResolver())
    return registry


@pytest.fixture
def executor(mock_llm_client, resolver_registry):
    """Create TemplateExecutor with mocks."""
    return TemplateExecutor(
        llm_client=mock_llm_client,
        resolver_registry=resolver_registry
    )


class TestTemplateExecutor:
    """Tests for TemplateExecutor."""
    
    @pytest.mark.asyncio
    async def test_execute_with_document_resolution(self, executor):
        """Test execution with document_id resolution."""
        tool = create_test_tool()
        context = {"business_id": "test_business"}
        input_data = {"document_id": "doc_123"}
        
        result = await executor.execute(tool, context, input_data)
        
        assert result.success is True
        assert "response" in result.data
        assert result.tokens_used > 0
        assert "document" in result.resolvers_applied
    
    @pytest.mark.asyncio
    async def test_execute_with_direct_text(self, executor):
        """Test execution with document_text provided directly."""
        tool = create_test_tool()
        context = {"business_id": "test_business"}
        input_data = {"document_text": "Direct document content here."}
        
        result = await executor.execute(tool, context, input_data)
        
        assert result.success is True
        assert "response" in result.data
        # No resolver should be applied since document_text is provided
        assert "document" not in result.resolvers_applied
    
    @pytest.mark.asyncio
    async def test_execute_missing_template(self, executor):
        """Test error when prompt_template is missing."""
        tool = create_test_tool()
        tool.implementation = {"type": "template"}  # No prompt_template
        context = {"business_id": "test_business"}
        input_data = {"document_id": "doc_123"}
        
        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(tool, context, input_data)
        
        assert "missing prompt_template" in str(exc_info.value).lower()
    
    @pytest.mark.asyncio
    async def test_fill_template_simple(self, executor):
        """Test simple template filling."""
        template = "Query: {query}"
        input_data = {"query": "What is the meaning of life?"}
        
        result = executor._fill_template(template, input_data)
        
        assert result == "Query: What is the meaning of life?"
    
    @pytest.mark.asyncio
    async def test_fill_template_with_default(self, executor):
        """Test template filling with default value."""
        template = "Limit: {limit:10}"
        input_data = {}
        
        result = executor._fill_template(template, input_data)
        
        assert result == "Limit: 10"
    
    @pytest.mark.asyncio
    async def test_fill_template_nested(self, executor):
        """Test template filling with nested keys."""
        template = "User: {user.name}"
        input_data = {"user": {"name": "John"}}
        
        result = executor._fill_template(template, input_data)
        
        assert result == "User: John"
    
    @pytest.mark.asyncio
    async def test_fill_template_list(self, executor):
        """Test template filling with list value."""
        template = "Items:\n{items}"
        input_data = {"items": ["apple", "banana", "cherry"]}
        
        result = executor._fill_template(template, input_data)
        
        assert "- apple" in result
        assert "- banana" in result
        assert "- cherry" in result


class TestResolverRegistry:
    """Tests for ResolverRegistry."""
    
    @pytest.mark.asyncio
    async def test_resolve_all_applies_resolver(self, resolver_registry):
        """Test that resolve_all applies applicable resolvers."""
        input_data = {"document_id": "doc_123"}
        context = {"business_id": "test_business"}
        
        result, applied = await resolver_registry.resolve_all(input_data, context)
        
        assert "document_text" in result
        assert "document" in applied
    
    @pytest.mark.asyncio
    async def test_resolve_all_skips_when_output_exists(self, resolver_registry):
        """Test that resolver is skipped when output field exists."""
        input_data = {"document_id": "doc_123", "document_text": "Already provided"}
        context = {"business_id": "test_business"}
        
        result, applied = await resolver_registry.resolve_all(input_data, context)
        
        assert result["document_text"] == "Already provided"
        assert "document" not in applied
    
    @pytest.mark.asyncio
    async def test_resolve_all_no_applicable_resolvers(self, resolver_registry):
        """Test when no resolvers are applicable."""
        input_data = {"query": "some query"}
        context = {"business_id": "test_business"}
        
        result, applied = await resolver_registry.resolve_all(input_data, context)
        
        assert result == input_data
        assert len(applied) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
