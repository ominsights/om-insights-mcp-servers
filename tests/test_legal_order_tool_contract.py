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
