from scripts.seed_tools import TOOLS


def test_legal_order_obligation_tool_declares_structured_output_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_order_obligation_extraction")

	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["enforce_output_schema"] is True
	assert "token_budget" in tool["input_schema"]["properties"]
	assert "document_ids" in tool["input_schema"]["required"]
	assert "coverage_estimate" in tool["output_schema"]["properties"]
	assert "document_texts" in tool["implementation"]["prompt_template"]
	assert "candidates" in tool["output_schema"]["properties"]
	candidate_schema = tool["output_schema"]["properties"]["candidates"]["items"]
	assert "source_document_ids" in candidate_schema["required"]
	assert "source_refs" in candidate_schema["required"]


def test_legal_readiness_augmentation_tool_declares_v1_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_readiness_augmentation")

	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["enforce_output_schema"] is True
	assert tool["implementation"]["max_tokens"] == 3000
	assert "document_ids" in tool["input_schema"]["required"]
	assert "matter_context" in tool["input_schema"]["properties"]
	assert "readiness score" in tool["implementation"]["system_prompt"].lower()
	assert "client messages" in tool["implementation"]["system_prompt"].lower()

	sections_schema = tool["output_schema"]["properties"]["sections"]
	assert sections_schema["maxItems"] == 3
	section_schema = sections_schema["items"]
	assert section_schema["properties"]["section_key"]["enum"] == [
		"last_order_summary",
		"next_hearing_preparation",
		"missing_untrusted_inputs",
	]
	assert "source_refs" in section_schema["required"]
