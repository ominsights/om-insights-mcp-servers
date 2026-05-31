import pytest

from mcp_server.executor.template_executor import TemplateExecutor
from tests.unit.support.builders.tools import (
	order_obligation_template_tool,
	readiness_template_tool,
	template_tool,
)
from tests.unit.support.fakes.llm import RecordingLLMClient

class TestTemplateOutputNormalizationLegalStructuredOutputs:
    @pytest.mark.asyncio
    async def test_faithfulness_judge_verdict_alias_is_normalized(self, input_resolver_registry):
        llm = RecordingLLMClient(
            '{"faithfulness_verdict":"faithful","findings":[],"judge_metadata":{"summary_id":"summary-1"}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)
        tool = template_tool(prompt_template="{query}", system_prompt="Return JSON")
        tool.slug = "legal_case_intelligence_faithfulness_judge"
        tool.name = "legal_case_intelligence_faithfulness_judge"
        tool.input_schema = {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        }
        tool.output_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "faithfulness_verdict": {
                    "type": "string",
                    "enum": ["supported", "minor_concerns", "material_concerns", "insufficient_source_context"],
                },
                "findings": {"type": "array"},
                "judge_metadata": {"type": "object"},
            },
            "required": ["faithfulness_verdict", "findings", "judge_metadata"],
        }
        tool.implementation = {
            "type": "template",
            "prompt_template": "{query}",
            "system_prompt": "Return JSON",
            "enforce_output_schema": True,
            "output_normalization": {
                "enum_aliases": {"faithfulness_verdict": {"faithful": "supported"}},
            },
        }

        result = await executor.execute(tool, {"business_id": "test_business"}, {"query": "Review"})

        structured = result.data["structured_data"]
        assert structured["faithfulness_verdict"] == "supported"
        assert '"faithfulness_verdict": "supported"' in result.data["response"]

    @pytest.mark.asyncio
    async def test_readiness_legacy_section_output_is_wrapped_in_schema_envelope(self, input_resolver_registry):
        llm = RecordingLLMClient(
            '{"next_hearing_preparation":{"required_to_bring":["Original invoices","Board authorization"],'
            '"hearing_date":"2026-07-05","source_refs":["order.pdf page 2"]}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            readiness_template_tool(),
            {"business_id": "test_business"},
            {"query": "Prepare readiness"},
        )

        structured = result.data["structured_data"]
        assert structured["status"] == "completed"
        assert structured["degradation_level"] == "none"
        assert structured["sections"][0]["section_key"] == "next_hearing_preparation"
        assert structured["sections"][0]["source_refs"] == ["order.pdf page 2"]
        assert "Original invoices" in structured["sections"][0]["content"]
        assert '"sections"' in result.data["response"]

    @pytest.mark.asyncio
    async def test_order_obligation_legacy_candidate_fields_are_normalized(self, input_resolver_registry):
        llm = RecordingLLMClient(
            '{"status":"ok","degradation_level":"none","candidates":[{'
            '"direction":"Affidavit in reply shall be filed within ten days.",'
            '"lawyer_action":"File affidavit in reply to I.A. No. 2 within 10 days from order date",'
            '"party":"defendant","client_role":"opponent_side","obligation_kind":"file_affidavit",'
            '"source":"Page 2, para 7"}]}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            order_obligation_template_tool(),
            {"business_id": "test_business"},
            {"query": "Extract obligations", "document_ids": ["order-1"]},
        )

        candidate = result.data["structured_data"]["candidates"][0]
        assert result.data["structured_data"]["status"] == "completed"
        assert candidate["description"] == "Affidavit in reply shall be filed within ten days."
        assert candidate["source_document_ids"] == ["order-1"]
        assert candidate["source_refs"] == ["Page 2, para 7"]
        assert candidate["responsible_party"] == "defendant"
        assert candidate["relevance"] == "opponent_side"
        assert candidate["obligation_kind"] == "filing"
        assert candidate["confidence"] == 0.6
        assert '"description": "Affidavit in reply shall be filed within ten days."' in result.data["response"]
