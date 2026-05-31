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
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry


class TestTemplateInputResolution:
    @pytest.mark.asyncio
    async def test_execute_with_scoped_document_ids_resolves_document_texts(self):
        registry = InputResolverRegistry()
        registry.register(FakeMultiDocumentResolver())
        llm = RecordingLLMClient(
            response='{"status":"completed","degradation_level":"none","candidates":[]}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=registry)
        tool = structured_template_tool()

        result = await executor.execute(
            tool,
            {"business_id": "biz-1"},
            {"query": "Extract obligations", "document_ids": ["doc-a"], "token_budget": 800},
        )

        assert result.success is True
        assert "multi_document" in result.resolvers_applied
        assert "ORDER: respondent shall file reply" in llm.calls[0]["prompt"]
        assert llm.calls[0]["max_tokens"] == 800
