from mcp_server.models.tool import Tool


def template_tool(
	prompt_template: str = "Summarize: {document_text}",
	system_prompt: str = "You are a helpful assistant.",
) -> Tool:
	return Tool(
		tool_id="test_tool_001",
		name="Test Summarizer",
		slug="test_summarizer",
		description="Test tool for summarization",
		short_description="Test summarizer",
		category="analysis",
		selection_hint=None,
		similar_tools_note=None,
		success_criteria=None,
		input_schema={
			"type": "object",
			"properties": {
				"document_id": {"type": "string"},
				"document_text": {"type": "string"},
			},
		},
		implementation={
			"type": "template",
			"prompt_template": prompt_template,
			"system_prompt": system_prompt,
			"model": "anthropic.claude-3-haiku-20240307-v1:0",
			"max_tokens": 500,
			"temperature": 0.3,
		},
		output_schema=None,
		deprecation_message=None,
		business_id=None,
	)


def structured_template_tool() -> Tool:
	tool = template_tool(prompt_template="{query}", system_prompt="Return JSON")
	tool.slug = "legal_order_obligation_extraction"
	tool.name = "legal_order_obligation_extraction"
	tool.input_schema = {
		"type": "object",
		"properties": {
			"query": {"type": "string"},
			"document_ids": {"type": "array", "items": {"type": "string"}},
			"token_budget": {"type": "integer"},
		},
		"required": ["query"],
	}
	tool.output_schema = {
		"type": "object",
		"properties": {
			"status": {"type": "string"},
			"degradation_level": {"type": "string"},
			"candidates": {"type": "array"},
		},
		"required": ["status", "degradation_level", "candidates"],
	}
	tool.implementation = {
		"type": "template",
		"prompt_template": "{query}\n\n{document_texts:}",
		"system_prompt": "Return JSON",
		"model": "gpt-4.1",
		"max_tokens": 4000,
		"temperature": 0.1,
		"enforce_output_schema": True,
	}
	return tool


def readiness_template_tool() -> Tool:
	tool = template_tool(prompt_template="{query}", system_prompt="Return JSON")
	tool.slug = "structured_section_tool"
	tool.name = "structured_section_tool"
	tool.input_schema = {
		"type": "object",
		"properties": {"query": {"type": "string"}},
		"required": ["query"],
	}
	tool.output_schema = {
		"type": "object",
		"properties": {
			"status": {"type": "string", "enum": ["completed", "partial", "failed"]},
			"degradation_level": {"type": "string", "enum": ["none", "partial", "full"]},
			"sections": {
				"type": "array",
				"items": {
					"type": "object",
					"properties": {
						"section_key": {"type": "string", "enum": ["next_hearing_preparation"]},
						"title": {"type": "string"},
						"content": {"type": "string", "minLength": 1},
						"source_refs": {"type": "array", "items": {"type": "string"}},
						"trust_state": {"type": "string"},
						"confidence": {"type": "string"},
					},
					"required": ["section_key", "title", "content", "source_refs", "trust_state", "confidence"],
				},
			},
		},
		"required": ["status", "degradation_level", "sections"],
	}
	tool.implementation = {
		"type": "template",
		"prompt_template": "{query}",
		"system_prompt": "Return JSON",
		"enforce_output_schema": True,
		"output_normalization": {"legacy_sections_from_schema": True},
	}
	return tool


def order_obligation_template_tool() -> Tool:
	tool = structured_template_tool()
	tool.slug = "structured_candidate_tool"
	tool.name = "structured_candidate_tool"
	tool.output_schema = {
		"type": "object",
		"properties": {
			"status": {"type": "string", "enum": ["completed", "partial", "failed"]},
			"degradation_level": {"type": "string"},
			"candidates": {
				"type": "array",
				"items": {
					"type": "object",
					"properties": {
						"description": {"type": "string", "minLength": 1},
						"lawyer_action": {"type": ["string", "null"], "maxLength": 80},
						"obligation_kind": {
							"type": ["string", "null"],
							"enum": [
								"filing",
								"payment",
								"appearance",
								"production",
								"compliance",
								"deposit",
								"costs_payment",
								"other",
								None,
							],
						},
						"responsible_party": {"type": ["string", "null"]},
						"relevance": {"type": ["string", "null"], "enum": ["our_side", "opponent_side", "both", "unclear", None]},
						"source_document_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}},
						"source_refs": {"type": "array", "minItems": 1, "items": {"type": "string"}},
						"confidence": {"type": "number"},
						"reasoning_summary": {"type": "string", "minLength": 1},
					},
					"required": [
						"description",
						"source_document_ids",
						"source_refs",
						"confidence",
						"reasoning_summary",
					],
					"additionalProperties": True,
				},
			},
		},
		"required": ["status", "degradation_level", "candidates"],
	}
	tool.implementation["output_normalization"] = {
		"candidate_collection": "candidates",
		"source_document_ids_from_input": ["document_ids", "document_id"],
		"list_fields": ["source_refs", "source_document_ids"],
		"field_aliases": {
			"description": ["direction", "obligation", "lawyer_action"],
			"source_refs": ["source_paragraph", "source_ref", "source"],
			"responsible_party": ["party"],
			"relevance": ["client_role"],
		},
		"default_fields": {
			"confidence": 0.6,
			"reasoning_summary": "Extracted from the scoped source text.",
		},
		"enum_defaults": {"obligation_kind": "other"},
		"enum_keyword_rules": {
			"obligation_kind": [
				{
					"value": "filing",
					"terms": ["file", "affidavit", "reply", "written statement"],
					"source_fields": ["obligation_kind", "description", "direction", "lawyer_action"],
				}
			]
		},
		"truncate_fields": {"description": 1000, "lawyer_action": 80},
	}
	return tool
