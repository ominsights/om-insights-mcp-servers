import json
from pathlib import Path

import pytest

from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.models.tool import Tool
from tests.unit.support.builders.tools import (
	structured_template_tool,
)
from tests.unit.support.fakes.llm import RecordingLLMClient

class TestTemplateOutputNormalizationMatterSummary:
    def test_numbered_list_splitter_does_not_split_ia_references(self):
        assert TemplateExecutor._string_list(
            "1. Limitation may need review. 2. Interim relief is unclear.",
            split_numbered=True,
        ) == ["Limitation may need review.", "Interim relief is unclear."]
        assert TemplateExecutor._string_list(
            "Details of pending interlocutory applications (IA 1, IA 2, IA 3) are not provided.",
            split_numbered=True,
        ) == ["Details of pending interlocutory applications (IA 1, IA 2, IA 3) are not provided."]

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

    @pytest.mark.asyncio
    async def test_summary_root_sibling_fields_move_under_existing_matter_ai_summary(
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
                        "headline": {"type": "string"},
                        "summary_sections": {"type": "object"},
                        "brief_change_summary": {"type": "object"},
                        "research_results": {"type": "object"},
                        "research_manifest": {"type": "object"},
                        "warnings": {"type": "array"},
                        "model_metadata": {"type": "object"},
                    },
                    "required": [
                        "headline",
                        "summary_sections",
                        "brief_change_summary",
                        "research_results",
                        "research_manifest",
                        "warnings",
                        "model_metadata",
                    ],
                },
            },
            "required": ["status", "matter_ai_summary"],
        }
        tool.implementation["output_normalization"] = {
            "wrap_root_fields_under": {
                "target": "matter_ai_summary",
                "fields": [
                    "headline",
                    "summary_sections",
                    "brief_change_summary",
                    "research_results",
                    "research_manifest",
                    "warnings",
                    "model_metadata",
                ],
            },
        }
        llm = RecordingLLMClient(
            '{"status":"completed","matter_ai_summary":{"headline":"Case update",'
            '"summary_sections":{"case_overview":"Source-backed overview."},'
            '"warnings":[],"model_metadata":{}},'
            '"brief_change_summary":{"update_scope":"minor"},'
            '"research_results":{"summary":"Existing research reused."},'
            '"research_manifest":{"policy":"reuse_existing"}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(tool, {"business_id": "test_business"}, {"query": "Generate"})

        assert result.success is True
        structured = result.data["structured_data"]
        assert set(structured) == {"status", "matter_ai_summary"}
        assert structured["matter_ai_summary"]["brief_change_summary"] == {"update_scope": "minor"}
        assert structured["matter_ai_summary"]["research_results"] == {
            "summary": "Existing research reused.",
        }
        assert structured["matter_ai_summary"]["research_manifest"] == {"policy": "reuse_existing"}

    @pytest.mark.asyncio
    async def test_seeded_legal_brief_tool_normalizes_root_siblings_before_strict_schema(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "status": "completed",
                    "matter_ai_summary": {
                        "headline": "Alpha v Beta remains pending.",
                        "summary_sections": {
                            "case_overview": "Alpha v Beta is pending based on source-backed court facts.",
                            "current_status": "The matter remains pending.",
                            "key_issues": ["Whether the pending application changes the next step."],
                            "precedent_summary": "No fresh provider-backed research was available.",
                            "risk_flags": [],
                            "lawyer_attention_points": ["Review the latest order before relying."],
                            "source_refs": ["court_snapshot:latest"],
                        },
                        "warnings": ["Research was unavailable."],
                        "model_metadata": {},
                    },
                    "brief_change_summary": {
                        "update_scope": "minor",
                        "headline": "One source-backed update was included.",
                        "changed_sections": ["current_status"],
                        "preserved_sections": ["case_overview"],
                        "change_log": [],
                    },
                    "research_results": {},
                    "research_manifest": {"policy": "reuse_existing"},
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "delta_aware_refresh"}},
        )

        assert result.success is True
        structured = result.data["structured_data"]
        assert set(structured) == {"status", "matter_ai_summary"}
        assert structured["matter_ai_summary"]["brief_change_summary"]["update_scope"] == "minor"
        assert structured["matter_ai_summary"]["research_manifest"] == {"policy": "reuse_existing"}
        assert structured["matter_ai_summary"]["warnings"] == [
            {"message": "Research was unavailable.", "code": "LEGAL_MATTER_SUMMARY_WARNING"}
        ]

    @pytest.mark.asyncio
    async def test_seeded_legal_brief_tool_accepts_partial_useful_core_sections(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "matter_ai_summary": {
                        "summary_sections": {
                            "case_overview": "Alpha v Beta remains pending based on checked court facts."
                        }
                    },
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "initial"}},
        )

        assert result.success is True
        assert result.data["structured_data"]["status"] == "completed"
        summary = result.data["structured_data"]["matter_ai_summary"]
        assert summary["summary_sections"]["case_overview"] == (
            "Alpha v Beta remains pending based on checked court facts."
        )
        assert "current_status" not in summary["summary_sections"]
        assert "precedent_summary" not in summary["summary_sections"]
        assert summary["warnings"] == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("raw_scope", "expected_scope"),
        [
            ("full", "major"),
            ("court_record", "material"),
        ],
    )
    async def test_seeded_legal_brief_tool_normalizes_update_scope_aliases_before_strict_schema(
        self, input_resolver_registry, raw_scope, expected_scope
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "matter_ai_summary": {
                        "summary_sections": {
                            "case_overview": "The checked court record supports a pending procedural brief."
                        },
                        "brief_change_summary": {
                            "update_scope": raw_scope,
                            "headline": "Brief refreshed.",
                        },
                    }
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "delta_aware_refresh"}},
        )

        assert result.success is True
        assert (
            result.data["structured_data"]["matter_ai_summary"]["brief_change_summary"]["update_scope"]
            == expected_scope
        )

    @pytest.mark.asyncio
    async def test_seeded_legal_brief_tool_preserves_ui_supported_optional_sections(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "matter_ai_summary": {
                        "summary_sections": {
                            "one_line_takeaway": "The matter is pending and the next checked step is procedural.",
                            "client_position": "Client should verify the latest order before filing.",
                            "missing_materials": "Latest signed order copy",
                            "risk_flags": "Delay in filing objections may need explanation.",
                            "authorities_to_verify": [
                                {
                                    "title": "Example Authority",
                                    "citation": "2024 SCC OnLine",
                                    "provider": "indian_kanoon",
                                }
                            ],
                        }
                    }
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "initial"}},
        )

        assert result.success is True
        sections = result.data["structured_data"]["matter_ai_summary"]["summary_sections"]
        assert sections["one_line_takeaway"] == "The matter is pending and the next checked step is procedural."
        assert sections["client_position"] == "Client should verify the latest order before filing."
        assert sections["missing_materials"] == ["Latest signed order copy"]
        assert sections["authorities_to_verify"][0]["title"] == "Example Authority"
        assert sections["risk_flags"] == [
            {
                "label": "Model-identified risk",
                "detail": "Delay in filing objections may need explanation.",
                "severity": "cannot_determine",
                "source_refs": [],
            }
        ]

    @pytest.mark.asyncio
    async def test_seeded_legal_brief_tool_drops_noncanonical_fields_inside_summary_sections(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "matter_ai_summary": {
                        "summary_sections": {
                            "case_summary": "Alpha v Beta is pending.",
                            "legal_analysis": "Limitation may need review.",
                            "practical_implications": "Check the latest order before relying.",
                            "model_notes": "This extra key should be pruned by schema.",
                        }
                    }
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "initial"}},
        )

        assert result.success is True
        sections = result.data["structured_data"]["matter_ai_summary"]["summary_sections"]
        assert "case_overview" not in sections
        assert sections["key_issues"] == []
        assert sections["lawyer_attention_points"] == []
        assert "case_summary" not in sections
        assert "legal_analysis" not in sections
        assert "practical_implications" not in sections
        assert "model_notes" not in sections

    @pytest.mark.asyncio
    async def test_seeded_legal_brief_tool_drops_noncanonical_summary_fields_inside_envelope(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                        "status": "completed",
                        "matter_ai_summary": {
                            "headline": "Alpha v Beta",
                            "case_summary": "Alpha v Beta is pending.",
                            "procedural_posture": "Listed for hearing after notice.",
                            "legal_analysis": "1. Limitation may need review. 2. Interim relief is unclear.",
                            "practical_implications": "Check the latest order before relying.",
                            "model_notes": "This extra key should not fail the strict schema.",
                            "warnings": [],
                            "model_metadata": {},
                        },
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "initial"}},
        )

        assert result.success is True
        summary = result.data["structured_data"]["matter_ai_summary"]
        assert "case_overview" not in summary
        assert "case_summary" not in summary
        assert "legal_analysis" not in summary
        assert "next_steps" not in summary
        assert "practical_implications" not in summary
        assert "procedural_posture" not in summary
        assert "model_notes" not in summary
        assert "case_overview" not in summary["summary_sections"]
        assert "current_status" not in summary["summary_sections"]
        assert summary["summary_sections"]["key_issues"] == []
        assert summary["summary_sections"]["lawyer_attention_points"] == []
        assert summary["summary_sections"]["risk_flags"] == []
        assert summary["summary_sections"]["source_refs"] == []

    @pytest.mark.asyncio
    async def test_seeded_legal_brief_tool_preserves_canonical_summary_fields_inside_envelope(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "09_legal_case_intelligence_brief.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "status": "completed",
                    "matter_ai_summary": {
                        "headline": "Alpha v Beta",
                        "case_overview": "Alpha v Beta is pending.",
                        "current_status": "Next listing is procedural.",
                        "key_issues": ["Long-pending original suit needs procedural focus."],
                        "lawyer_attention_points": ["Review pending IA details before the next listing."],
                        "risk_flags": [],
                        "source_refs": ["court_snapshot:latest"],
                        "warnings": [],
                        "model_metadata": {},
                    },
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Generate", "matter_intelligence_packet": {"generation_mode": "initial"}},
        )

        assert result.success is True
        summary = result.data["structured_data"]["matter_ai_summary"]
        assert "key_issues" not in summary
        assert "lawyer_attention_points" not in summary
        assert summary["summary_sections"]["key_issues"] == [
            "Long-pending original suit needs procedural focus."
        ]
        assert summary["summary_sections"]["lawyer_attention_points"] == [
            "Review pending IA details before the next listing."
        ]
        assert summary["summary_sections"]["source_refs"] == ["court_snapshot:latest"]

    @pytest.mark.asyncio
    async def test_seeded_schema_repair_tool_preserves_only_canonical_summary_fields(
        self, input_resolver_registry
    ):
        tool_path = (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "tool_catalog"
            / "tools"
            / "11_legal_case_intelligence_schema_repair.json"
        )
        tool_data = json.loads(tool_path.read_text())
        tool_data["tool_id"] = tool_data.get("tool_id") or tool_data.get("_id")
        tool = Tool.model_validate(tool_data)
        llm = RecordingLLMClient(
            json.dumps(
                {
                    "matter_ai_summary": {
                        "headline": "Alpha v Beta",
                        "case_overview": "Alpha v Beta is pending.",
                        "current_status": "Listed for hearing after notice.",
                        "key_issues": "Limitation may need review.",
                        "lawyer_attention_points": "Check the latest order before relying.",
                        "legal_analysis": "This noncanonical key should be dropped.",
                        "model_notes": "This extra key should not fail repair validation.",
                    },
                    "repair_notes": "Moved canonical fields into summary_sections.",
                }
            )
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Repair", "schema_repair_packet": {"schema_error_code": "wrong_summary_sections_type"}},
        )

        assert result.success is True
        structured = result.data["structured_data"]
        assert structured["repair_status"] == "repaired"
        assert structured["repair_notes"] == ["Moved canonical fields into summary_sections."]
        summary = structured["matter_ai_summary"]
        assert "case_overview" not in summary
        assert "legal_analysis" not in summary
        assert "model_notes" not in summary
        assert summary["summary_sections"]["case_overview"] == "Alpha v Beta is pending."
        assert summary["summary_sections"]["current_status"] == "Listed for hearing after notice."
        assert summary["summary_sections"]["key_issues"] == ["Limitation may need review."]
        assert summary["summary_sections"]["lawyer_attention_points"] == [
            "Check the latest order before relying.",
        ]
