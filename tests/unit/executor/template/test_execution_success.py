import pytest

from tests.unit.support.builders.tools import (
	template_tool,
)


class TestTemplateExecutionSuccess:
    @pytest.mark.asyncio
    async def test_execute_with_document_resolution(self, executor):
        """Test execution with document_id resolution."""
        tool = template_tool()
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
        tool = template_tool()
        context = {"business_id": "test_business"}
        input_data = {"document_text": "Direct document content here."}
        
        result = await executor.execute(tool, context, input_data)
        
        assert result.success is True
        assert "response" in result.data
        # No resolver should be applied since document_text is provided
        assert "document" not in result.resolvers_applied
