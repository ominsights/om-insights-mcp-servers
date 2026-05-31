import pytest

from mcp_server.exceptions import TemplateExecutionError
from mcp_server.executor.template_executor import TemplateExecutor
from tests.unit.support.builders.tools import (
	order_obligation_template_tool,
	readiness_template_tool,
	structured_template_tool,
	template_tool,
)
from tests.unit.support.fakes.llm import RecordingLLMClient
from tests.unit.support.fakes.resolvers import FakeMultiDocumentResolver


class TestTemplateOutputSchemaValidation:
    @pytest.mark.asyncio
    async def test_enforced_output_schema_returns_structured_data_and_caps_tokens(self, input_resolver_registry):
        llm = RecordingLLMClient('{"status":"completed","degradation_level":"none","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            structured_template_tool(),
            {"business_id": "test_business"},
            {"query": "Extract", "token_budget": 1200},
        )

        assert result.success is True
        assert result.data["structured_data"]["status"] == "completed"
        assert llm.calls[-1]["max_tokens"] == 1200

    @pytest.mark.asyncio
    async def test_enforced_output_schema_rejects_invalid_json(self, input_resolver_registry):
        llm = RecordingLLMClient('Here is JSON: {"status":"completed","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(
                structured_template_tool(),
                {"business_id": "test_business"},
                {"query": "Extract"},
            )

        assert exc_info.value.error_code == "INVALID_JSON_OUTPUT"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_rejects_non_object_json(self, input_resolver_registry):
        llm = RecordingLLMClient('[{"status":"completed","degradation_level":"none","candidates":[]}]')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(
                structured_template_tool(),
                {"business_id": "test_business"},
                {"query": "Extract"},
            )

        assert exc_info.value.error_code == "INVALID_OUTPUT_SHAPE"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_rejects_schema_mismatch(self, input_resolver_registry):
        llm = RecordingLLMClient('{"status":"completed","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(
                structured_template_tool(),
                {"business_id": "test_business"},
                {"query": "Extract"},
            )

        assert exc_info.value.error_code == "OUTPUT_SCHEMA_VALIDATION_FAILED"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_applies_declared_defaults(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema["properties"]["degradation_level"]["default"] = "none"
        llm = RecordingLLMClient('{"status":"completed","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Extract"},
        )

        assert result.success is True
        assert result.data["structured_data"]["degradation_level"] == "none"
        assert '"degradation_level": "none"' in result.data["response"]
        assert llm.calls[0]["response_format"] == "json_object"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_normalizes_status_alias(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema["properties"]["status"]["enum"] = ["completed", "partial", "failed"]
        llm = RecordingLLMClient('{"status":"ok","degradation_level":"none","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Extract"},
        )

        assert result.success is True
        assert result.data["structured_data"]["status"] == "completed"
        assert '"status": "completed"' in result.data["response"]
