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

class TestTemplateOutputNormalizationResearchEnvelopes:
    @pytest.mark.asyncio
    async def test_enforced_output_schema_wraps_configured_root_fields_under_target(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "research_results": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary": {"type": "string"},
                        "key_precedents": {"type": "array"},
                        "warnings": {"type": "array", "items": {"type": "object"}},
                    },
                    "required": ["summary", "key_precedents", "warnings"],
                },
            },
            "required": ["status", "research_results"],
        }
        tool.implementation["output_normalization"] = {
            "wrap_root_fields_under": {
                "target": "research_results",
                "fields": ["summary", "key_precedents", "warnings"],
                "drop_fields": ["query"],
            },
            "list_item_objects": {
                "research_results.warnings": {
                    "field": "message",
                    "extra": {"code": "LEGAL_RESEARCH_WARNING"},
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"partial","query":{"primary_query":"x"},"summary":"S","key_precedents":[],"warnings":["thin results"]}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Research precedent"},
        )

        assert result.success is True
        assert result.data["structured_data"] == {
            "status": "partial",
            "research_results": {
                "summary": "S",
                "key_precedents": [],
                "warnings": [{"message": "thin results", "code": "LEGAL_RESEARCH_WARNING"}],
            },
        }
        assert '"query"' not in result.data["response"]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_applies_configured_path_defaults(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "research_results": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary": {"type": "string"},
                        "key_precedents": {"type": "array"},
                        "source_quality_summary": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "best_source_quality": {"type": "string"},
                                "manual_verification_needed": {"type": "boolean"},
                            },
                            "required": ["best_source_quality", "manual_verification_needed"],
                        },
                        "warnings": {"type": "array", "items": {"type": "object"}},
                    },
                    "required": ["summary", "key_precedents", "source_quality_summary", "warnings"],
                },
            },
            "required": ["status", "research_results"],
        }
        tool.implementation["output_normalization"] = {
            "path_defaults": {
                "research_results.source_quality_summary": {
                    "best_source_quality": "unknown",
                    "manual_verification_needed": True,
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"partial","research_results":{"summary":"S","key_precedents":[],"warnings":[]}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Research precedent"},
        )

        assert result.success is True
        assert result.data["structured_data"]["research_results"]["source_quality_summary"] == {
            "best_source_quality": "unknown",
            "manual_verification_needed": True,
        }

    @pytest.mark.asyncio
    async def test_enforced_output_schema_moves_flat_sibling_fields_into_object(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "research_results": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary": {"type": "string"},
                        "key_precedents": {"type": "array"},
                        "source_quality_summary": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "best_source_quality": {"type": "string"},
                                "document_excerpt_count": {"type": "integer"},
                                "fragment_count": {"type": "integer"},
                                "manual_verification_needed": {"type": "boolean"},
                            },
                            "required": [
                                "best_source_quality",
                                "document_excerpt_count",
                                "fragment_count",
                                "manual_verification_needed",
                            ],
                        },
                        "warnings": {"type": "array", "items": {"type": "object"}},
                    },
                    "required": ["summary", "key_precedents", "source_quality_summary", "warnings"],
                },
            },
            "required": ["status", "research_results"],
        }
        tool.implementation["output_normalization"] = {
            "object_from_sibling_fields": {
                "research_results.source_quality_summary": {
                    "primary_target": "best_source_quality",
                    "fields": [
                        "document_excerpt_count",
                        "fragment_count",
                        "manual_verification_needed",
                    ],
                    "defaults": {
                        "best_source_quality": "unknown",
                        "document_excerpt_count": 0,
                        "fragment_count": 0,
                        "manual_verification_needed": True,
                    },
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"completed","research_results":{"summary":"S","key_precedents":[],'
            '"source_quality_summary":"document_excerpt","document_excerpt_count":2,'
            '"fragment_count":0,"manual_verification_needed":false,"warnings":[]}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Research precedent"},
        )

        research_results = result.data["structured_data"]["research_results"]
        assert research_results["source_quality_summary"] == {
            "best_source_quality": "document_excerpt",
            "document_excerpt_count": 2,
            "fragment_count": 0,
            "manual_verification_needed": False,
        }
        assert "document_excerpt_count" not in research_results
        assert "fragment_count" not in research_results
