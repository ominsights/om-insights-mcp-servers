import pytest

from mcp_server.executor.template_executor import TemplateExecutor
from tests.unit.support.builders.tools import (
	order_obligation_template_tool,
	readiness_template_tool,
	structured_template_tool,
	template_tool,
)
from tests.unit.support.fakes.llm import RecordingLLMClient
from tests.unit.support.fakes.resolvers import FakeMultiDocumentResolver


class TestTemplatePromptRendering:
    @pytest.mark.asyncio
    async def test_prompt_renderer_simple(self, prompt_renderer):
        """Test simple template filling."""
        template = "Query: {query}"
        input_data = {"query": "What is the meaning of life?"}
        
        result = prompt_renderer.render(template, input_data)
        
        assert result == "Query: What is the meaning of life?"

    @pytest.mark.asyncio
    async def test_prompt_renderer_with_default(self, prompt_renderer):
        """Test template filling with default value."""
        template = "Limit: {limit:10}"
        input_data = {}
        
        result = prompt_renderer.render(template, input_data)
        
        assert result == "Limit: 10"

    @pytest.mark.asyncio
    async def test_prompt_renderer_nested(self, prompt_renderer):
        """Test template filling with nested keys."""
        template = "User: {user.name}"
        input_data = {"user": {"name": "John"}}
        
        result = prompt_renderer.render(template, input_data)
        
        assert result == "User: John"

    @pytest.mark.asyncio
    async def test_prompt_renderer_list(self, prompt_renderer):
        """Test template filling with list value."""
        template = "Items:\n{items}"
        input_data = {"items": ["apple", "banana", "cherry"]}
        
        result = prompt_renderer.render(template, input_data)
        
        assert "- apple" in result
        assert "- banana" in result
        assert "- cherry" in result

    @pytest.mark.asyncio
    async def test_prompt_renderer_does_not_expand_braces_inside_user_input(self, prompt_renderer):
        """User-provided braces remain literal and are not treated as placeholders."""
        template = "Question: {query}\nContext: {context:missing}"
        input_data = {"query": "Compare {other_variable} with {context}", "other_variable": "SHOULD_NOT_APPEAR"}

        result = prompt_renderer.render(template, input_data)

        assert "Question: Compare {other_variable} with {context}" in result
        assert "Context: missing" in result
        assert "SHOULD_NOT_APPEAR" not in result
