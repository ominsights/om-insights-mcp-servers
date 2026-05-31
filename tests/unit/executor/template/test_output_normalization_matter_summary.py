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

class TestTemplateOutputNormalizationMatterSummary:
    @pytest.mark.asyncio
    async def test_enforced_output_schema_drops_configured_nested_extra_fields(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "matter_ai_summary": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "headline": {"type": "string"},
                        "warnings": {"type": "array", "items": {"type": "object"}},
                    },
                    "required": ["headline", "warnings"],
                },
            },
            "required": ["status", "matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "drop_fields_at_paths": {
                "matter_ai_summary": ["case_title", "court", "jurisdiction"],
            },
            "list_item_objects": {
                "matter_ai_summary.warnings": {
                    "field": "message",
                    "extra": {"code": "LEGAL_MATTER_SUMMARY_WARNING"},
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"completed","matter_ai_summary":{"headline":"Delay condonation matter",'
            '"case_title":"ABC v XYZ","court":"District Court","jurisdiction":"Karnataka",'
            '"warnings":["limited source facts"]}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate matter summary"},
        )

        assert result.success is True
        assert result.data["structured_data"] == {
            "status": "completed",
            "matter_ai_summary": {
                "headline": "Delay condonation matter",
                "warnings": [
                    {"message": "limited source facts", "code": "LEGAL_MATTER_SUMMARY_WARNING"},
                ],
            },
        }
        assert "case_title" not in result.data["response"]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_maps_titled_items_to_object(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "matter_ai_summary": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary_sections": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "case_overview": {"type": "string"},
                                "current_status": {"type": "string"},
                                "key_issues": {"type": "array", "items": {"type": "string"}},
                                "precedent_summary": {"type": "string"},
                                "risk_flags": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "label": {"type": "string"},
                                            "detail": {"type": "string"},
                                            "severity": {"type": "string"},
                                            "source_refs": {"type": "array"},
                                        },
                                        "required": ["label", "detail", "severity", "source_refs"],
                                    },
                                },
                                "lawyer_attention_points": {"type": "array", "items": {"type": "string"}},
                                "source_refs": {"type": "array"},
                            },
                            "required": [
                                "case_overview",
                                "current_status",
                                "key_issues",
                                "precedent_summary",
                                "risk_flags",
                                "lawyer_attention_points",
                                "source_refs",
                            ],
                        },
                    },
                    "required": ["summary_sections"],
                },
            },
            "required": ["status", "matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "titled_items_to_object": {
                "matter_ai_summary.summary_sections": {
                    "title_field": "title",
                    "content_field": "content",
                    "required_defaults": {
                        "case_overview": "Could not determine.",
                        "current_status": "Could not determine.",
                        "key_issues": [],
                        "precedent_summary": "No precedents produced.",
                        "risk_flags": [],
                        "lawyer_attention_points": [],
                        "source_refs": [],
                    },
                    "mappings": {
                        "case overview": {"target": "case_overview", "kind": "string"},
                        "legal issues": {"target": "key_issues", "kind": "array"},
                        "risks and attention points": {
                            "target": "risk_flags",
                            "kind": "object_array",
                            "object_template": {
                                "label": "Model-identified risk",
                                "detail": "$content",
                                "severity": "cannot_determine",
                                "source_refs": [],
                            },
                        },
                    },
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"completed","matter_ai_summary":{"summary_sections":['
            '{"title":"Case Overview","content":"Commercial recovery dispute."},'
            '{"title":"Legal Issues","content":"Delay condonation."},'
            '{"title":"Risks and Attention Points","content":"Costs risk remains unclear."}'
            ']}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate matter summary"},
        )

        sections = result.data["structured_data"]["matter_ai_summary"]["summary_sections"]
        assert result.success is True
        assert sections["case_overview"] == "Commercial recovery dispute."
        assert sections["current_status"] == "Could not determine."
        assert sections["key_issues"] == ["Delay condonation."]
        assert sections["risk_flags"] == [
            {
                "label": "Model-identified risk",
                "detail": "Costs risk remains unclear.",
                "severity": "cannot_determine",
                "source_refs": [],
            },
        ]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_coerces_configured_nested_fields(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "matter_ai_summary": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary_sections": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "key_issues": {"type": "array", "items": {"type": "string"}},
                                "risk_flags": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "label": {"type": "string"},
                                            "detail": {"type": "string"},
                                            "severity": {"type": "string"},
                                            "source_refs": {"type": "array"},
                                        },
                                        "required": ["label", "detail", "severity", "source_refs"],
                                    },
                                },
                            },
                            "required": ["key_issues", "risk_flags"],
                        },
                    },
                    "required": ["summary_sections"],
                },
            },
            "required": ["status", "matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "field_coercions": {
                "matter_ai_summary.summary_sections.key_issues": {
                    "kind": "string_list",
                    "split_numbered": True,
                    "max_length": 20,
                },
                "matter_ai_summary.summary_sections.risk_flags": {
                    "kind": "object_array_from_string",
                    "truncate_fields": {"detail": 10},
                    "object_template": {
                        "label": "Model-identified risk",
                        "detail": "$content",
                        "severity": "cannot_determine",
                        "source_refs": [],
                    },
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"completed","matter_ai_summary":{"summary_sections":{'
            '"key_issues":["1. Delay condonation. 2. Costs exposure.","3. Limitation risk."],'
            '"risk_flags":"Costs risk remains unclear."'
            '}}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate matter summary"},
        )

        sections = result.data["structured_data"]["matter_ai_summary"]["summary_sections"]
        assert result.success is True
        assert sections["key_issues"] == ["Delay condonation.", "Costs exposure.", "Limitation risk."]
        assert sections["risk_flags"] == [
            {
                "label": "Model-identified risk",
                "detail": "Costs r...",
                "severity": "cannot_determine",
                "source_refs": [],
            },
        ]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_normalizes_object_array_aliases_and_drops_extra_fields(
        self, input_resolver_registry
    ):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
                "matter_ai_summary": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "summary_sections": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "risk_flags": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "label": {"type": "string"},
                                            "detail": {"type": "string"},
                                            "severity": {
                                                "type": "string",
                                                "enum": ["low", "medium", "high", "cannot_determine"],
                                            },
                                            "source_refs": {"type": "array"},
                                        },
                                        "required": ["label", "detail", "severity", "source_refs"],
                                    },
                                },
                            },
                            "required": ["risk_flags"],
                        },
                    },
                    "required": ["summary_sections"],
                },
            },
            "required": ["status", "matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "field_coercions": {
                "matter_ai_summary.summary_sections.risk_flags": {
                    "kind": "object_array_from_string",
                    "allowed_fields": ["label", "detail", "severity", "source_refs"],
                    "list_fields": ["source_refs"],
                    "field_aliases": {
                        "label": ["risk"],
                        "detail": ["description", "risk"],
                        "source_refs": ["authority_refs"],
                    },
                    "default_fields": {"severity": "cannot_determine", "source_refs": []},
                    "enum_values": {"severity": ["low", "medium", "high", "cannot_determine"]},
                    "enum_defaults": {"severity": "cannot_determine"},
                    "truncate_fields": {"label": 12, "detail": 18},
                },
            },
        }
        llm = RecordingLLMClient(
            '{"status":"completed","matter_ai_summary":{"summary_sections":{"risk_flags":['
            '{"risk":"Limitation risk from delay","description":"Delay may defeat specific performance",'
            '"severity":"severe","authority_refs":"A v B, indian_kanoon","extra":"drop me"}'
            ']}}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate matter summary"},
        )

        risk = result.data["structured_data"]["matter_ai_summary"]["summary_sections"]["risk_flags"][0]
        assert result.success is True
        assert risk == {
            "label": "Limitatio...",
            "detail": "Delay may defea...",
            "severity": "cannot_determine",
            "source_refs": ["A v B, indian_kanoon"],
        }

    @pytest.mark.asyncio
    async def test_summary_root_fields_can_be_wrapped_and_risk_messages_normalized(self, input_resolver_registry):
        tool = structured_template_tool()
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "failed"], "default": "completed"},
				"matter_ai_summary": {
					"type": "object",
					"additionalProperties": False,
					"properties": {
						"headline": {"type": "string"},
                        "summary_sections": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "risk_flags": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "label": {"type": "string"},
                                            "detail": {"type": "string"},
                                            "severity": {"type": "string"},
                                            "source_refs": {"type": "array"},
                                        },
                                        "required": ["label", "detail", "severity", "source_refs"],
                                    },
                                }
                            },
                            "required": ["risk_flags"],
                        },
                        "warnings": {"type": "array", "items": {"type": "object"}},
                        "model_metadata": {"type": "object"},
                    },
					"required": ["headline", "summary_sections", "warnings", "model_metadata"],
				},
            },
            "required": ["status", "matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
			"wrap_root_fields_under": {
				"target": "matter_ai_summary",
				"fields": ["headline", "summary_sections", "warnings", "model_metadata"],
			},
            "field_coercions": {
                "matter_ai_summary.summary_sections.risk_flags": {
                    "kind": "object_array_from_string",
                    "allowed_fields": ["label", "detail", "severity", "source_refs"],
                    "list_fields": ["source_refs"],
                    "field_aliases": {
                        "label": ["code"],
                        "detail": ["message"],
                        "source_refs": ["authority_refs"],
                    },
                    "default_fields": {"severity": "cannot_determine", "source_refs": []},
                }
            },
        }
        llm = RecordingLLMClient(
			'{"status":"completed","headline":"Case update",'
            '"summary_sections":{"risk_flags":[{"code":"LEGAL_RESEARCH_WARNING",'
            '"message":"Authority is thin.","authority_refs":["A v B"]}]},'
            '"warnings":[],"model_metadata":{}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(tool, {"business_id": "test_business"}, {"query": "Generate"})

        assert result.success is True
        structured = result.data["structured_data"]
        assert "headline" not in structured
        assert structured["matter_ai_summary"]["headline"] == "Case update"
        assert structured["matter_ai_summary"]["summary_sections"]["risk_flags"] == [
            {
                "label": "LEGAL_RESEARCH_WARNING",
                "detail": "Authority is thin.",
                "severity": "cannot_determine",
                "source_refs": ["A v B"],
            }
        ]
