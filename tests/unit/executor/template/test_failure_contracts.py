import pytest

from mcp_server.exceptions import LLMInvocationError, ResolverError, TemplateExecutionError
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.executor.template_executor import TemplateExecutor
from tests.unit.support.builders.tools import (
	order_obligation_template_tool,
	readiness_template_tool,
	structured_template_tool,
	template_tool,
)
from tests.unit.support.fakes.llm import RecordingLLMClient
from tests.unit.support.fakes.resolvers import FailingDocumentResolver, FakeMultiDocumentResolver


class TestTemplateFailureContracts:
    @pytest.mark.asyncio
    async def test_execute_missing_template(self, executor):
        """Test error when prompt_template is missing."""
        tool = template_tool()
        tool.implementation = {"type": "template"}  # No prompt_template
        context = {"business_id": "test_business"}
        input_data = {"document_id": "doc_123"}
        
        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(tool, context, input_data)
        
        assert "missing prompt_template" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_resolver_errors_remain_typed(self):
        registry = InputResolverRegistry()
        registry.register(
            FailingDocumentResolver(
                ResolverError(
                    "Document inaccessible",
                    resolver_type="document",
                    input_field="document_id",
                )
            )
        )
        executor = TemplateExecutor(
            llm_client=RecordingLLMClient(),
            input_resolver_registry=registry,
        )

        with pytest.raises(ResolverError) as exc_info:
            await executor.execute(template_tool(), {"business_id": "biz-1"}, {"document_id": "doc-1"})

        assert exc_info.value.error_code == "RESOLVER_DOCUMENT_ERROR"
        assert exc_info.value.input_field == "document_id"

    @pytest.mark.asyncio
    async def test_llm_failure_becomes_typed_invocation_error(self, input_resolver_registry):
        executor = TemplateExecutor(
            llm_client=RecordingLLMClient(error=RuntimeError("provider unavailable")),
            input_resolver_registry=input_resolver_registry,
        )

        with pytest.raises(LLMInvocationError) as exc_info:
            await executor.execute(template_tool(), {"business_id": "biz-1"}, {"document_text": "Source text"})

        assert exc_info.value.error_code == "LLM_INVOCATION_ERROR"
        assert "provider unavailable" in str(exc_info.value)
