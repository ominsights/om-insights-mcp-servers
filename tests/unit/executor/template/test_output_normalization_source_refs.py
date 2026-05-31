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

class TestTemplateOutputNormalizationSourceRefs:
    @pytest.mark.asyncio
    async def test_source_ref_objects_are_rendered_as_citation_strings(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "properties": {
                "matter_ai_summary": {
                    "type": "object",
                    "properties": {
                        "summary_sections": {
                            "type": "object",
                            "properties": {
                                "source_refs": {"type": "array", "items": {"type": "string"}},
                                "risk_flags": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "label": {"type": "string"},
                                            "detail": {"type": "string"},
                                            "severity": {"type": "string"},
                                            "source_refs": {"type": "array", "items": {"type": "string"}},
                                        },
                                        "required": ["label", "detail", "severity", "source_refs"],
                                    },
                                },
                            },
                            "required": ["source_refs", "risk_flags"],
                        }
                    },
                    "required": ["summary_sections"],
                }
            },
            "required": ["matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "field_coercions": {
                "matter_ai_summary.summary_sections.source_refs": {
                    "kind": "string_list",
                    "object_format": "source_ref",
                },
                "matter_ai_summary.summary_sections.risk_flags": {
                    "kind": "object_array_from_string",
                    "allowed_fields": ["label", "detail", "severity", "source_refs"],
                    "list_fields": ["source_refs"],
                    "list_field_object_formats": {"source_refs": "source_ref"},
                    "default_fields": {"severity": "cannot_determine"},
                },
            }
        }
        llm = RecordingLLMClient(
            '{"matter_ai_summary":{"summary_sections":{"source_refs":['
            '{"title":"A v B","document_id":"123","court":"Supreme Court of India",'
            '"date":"2020-01-01","provider":"indian_kanoon","url":"https://indiankanoon.org/doc/123/"}],'
            '"risk_flags":[{"label":"Verify authority","detail":"Manual check needed",'
            '"source_refs":[{"title":"A v B","document_id":"123","provider":"indian_kanoon"}]}]}}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(tool, {"business_id": "test_business"}, {"query": "Generate"})

        sections = result.data["structured_data"]["matter_ai_summary"]["summary_sections"]
        assert result.success is True
        assert sections["source_refs"] == [
            "A v B, 123, Supreme Court of India, 2020-01-01, indian_kanoon, https://indiankanoon.org/doc/123/"
        ]
        assert sections["risk_flags"][0]["source_refs"] == ["A v B, 123, indian_kanoon"]

    @pytest.mark.asyncio
    async def test_source_ref_strings_can_be_normalized_to_structured_objects(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"], "default": "completed"},
                "source_update": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary_id": {"type": "string"},
                        "change_log": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "section": {"type": "string"},
                                    "reason": {"type": "string"},
                                    "source_refs": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "additionalProperties": False,
                                            "properties": {
                                                "type": {"type": "string"},
                                                "source_id": {"type": "string"},
                                                "locator": {"type": ["string", "null"]},
                                            },
                                            "required": ["type", "source_id"],
                                        },
                                    },
                                },
                                "required": ["section", "reason", "source_refs"],
                            },
                        },
                    },
                    "required": ["summary_id", "change_log"],
                },
            },
            "required": ["status", "source_update"],
        }
        tool.implementation["output_normalization"] = {
            "field_coercions": {
                "source_update.change_log": {
                    "kind": "object_array_from_string",
                    "allowed_fields": ["section", "reason", "source_refs"],
                    "list_fields": ["source_refs"],
                    "list_field_object_formats": {"source_refs": "source_ref_object"},
                }
            }
        }
        llm = RecordingLLMClient(
            '{"status":"completed","source_update":{'
            '"summary_id":"summary-1","change_log":[{"section":"source_refs","reason":"Source added",'
            '"source_refs":["uploaded_document:A-DOC-002"]}]}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(tool, {"business_id": "test_business"}, {"query": "Normalize source refs"})

        change_refs = result.data["structured_data"]["source_update"]["change_log"][0]["source_refs"]
        assert result.success is True
        assert change_refs == [{"type": "uploaded_document", "source_id": "A-DOC-002"}]
