import pytest

from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from tests.unit.support.fakes.resolvers import FakeDocumentResolver


@pytest.fixture
def input_resolver_registry():
	registry = InputResolverRegistry()
	registry.register(FakeDocumentResolver())
	return registry


class TestInputResolverRegistry:
    @pytest.mark.asyncio
    async def test_resolve_all_applies_resolver(self, input_resolver_registry):
        """Test that resolve_all applies applicable resolvers."""
        input_data = {"document_id": "doc_123"}
        context = {"business_id": "test_business"}
        
        result, applied = await input_resolver_registry.resolve_all(input_data, context)
        
        assert "document_text" in result
        assert "document" in applied

    @pytest.mark.asyncio
    async def test_resolve_all_skips_when_output_exists(self, input_resolver_registry):
        """Test that resolver is skipped when output field exists."""
        input_data = {"document_id": "doc_123", "document_text": "Already provided"}
        context = {"business_id": "test_business"}
        
        result, applied = await input_resolver_registry.resolve_all(input_data, context)
        
        assert result["document_text"] == "Already provided"
        assert "document" not in applied

    @pytest.mark.asyncio
    async def test_resolve_all_no_applicable_resolvers(self, input_resolver_registry):
        """Test when no resolvers are applicable."""
        input_data = {"query": "some query"}
        context = {"business_id": "test_business"}
        
        result, applied = await input_resolver_registry.resolve_all(input_data, context)
        
        assert result == input_data
        assert len(applied) == 0
