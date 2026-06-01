import pytest

from mcp_server.executor.template_executor import TemplateExecutor
from tests.unit.support.builders.tools import (
	structured_template_tool,
)
from tests.unit.support.fakes.llm import RecordingLLMClient

class TestTemplateOutputNormalizationPrimitives:
    @pytest.mark.asyncio
    async def test_enforced_output_schema_clamps_configured_numeric_bounds(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "properties": {
                "result_limit": {"type": "integer", "minimum": 1, "maximum": 15},
            },
            "required": ["result_limit"],
        }
        tool.implementation["output_normalization"] = {
            "numeric_bounds": {
                "result_limit": {"minimum": 1, "maximum": 15, "integer": True},
            },
        }
        llm = RecordingLLMClient('{"result_limit":20}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Build a legal authority query"},
        )

        assert result.success is True
        assert result.data["structured_data"]["result_limit"] == 15
        assert '"result_limit": 15' in result.data["response"]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_normalizes_configured_enum_aliases(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "properties": {
                "court_level": {
                    "type": "string",
                    "enum": ["supreme_court", "high_court", "district_court", "tribunal", "all"],
                },
            },
            "required": ["court_level"],
        }
        tool.implementation["output_normalization"] = {
            "enum_aliases": {
                "court_level": {"supreme court": "supreme_court"},
            },
        }
        llm = RecordingLLMClient('{"court_level":"Supreme Court"}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Build a legal authority query"},
        )

        assert result.success is True
        assert result.data["structured_data"]["court_level"] == "supreme_court"
        assert '"court_level": "supreme_court"' in result.data["response"]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_normalizes_configured_nested_enum_aliases(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "properties": {
                "matter_ai_summary": {
                    "type": "object",
                    "properties": {
                        "brief_change_summary": {
                            "type": "object",
                            "properties": {
                                "update_scope": {
                                    "type": "string",
                                    "enum": ["initial", "none", "minor", "material", "major"],
                                },
                            },
                            "required": ["update_scope"],
                        },
                    },
                    "required": ["brief_change_summary"],
                },
            },
            "required": ["matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "enum_aliases": {
                "matter_ai_summary.brief_change_summary.update_scope": {"partial": "minor"},
            },
        }
        llm = RecordingLLMClient('{"matter_ai_summary":{"brief_change_summary":{"update_scope":"partial"}}}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate matter summary"},
        )

        assert result.success is True
        assert result.data["structured_data"]["matter_ai_summary"]["brief_change_summary"]["update_scope"] == "minor"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_applies_configured_array_limits(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "properties": {
                "alternative_queries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 3,
                },
            },
            "required": ["alternative_queries"],
        }
        tool.implementation["output_normalization"] = {
            "array_limits": {"alternative_queries": 3},
        }
        llm = RecordingLLMClient('{"alternative_queries":["a","b","c","d"]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Build a legal authority query"},
        )

        assert result.success is True
        assert result.data["structured_data"]["alternative_queries"] == ["a", "b", "c"]
        assert '"alternative_queries": ["a", "b", "c"]' in result.data["response"]
