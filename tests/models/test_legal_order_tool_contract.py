from scripts.seed_tools import TOOLS


def test_legal_order_obligation_tool_declares_structured_output_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_order_obligation_extraction")

	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["enforce_output_schema"] is True
	assert "token_budget" in tool["input_schema"]["properties"]
	assert tool["input_schema"]["required"] == ["query"]
	assert "document_ids" in tool["input_schema"]["properties"]
	assert "coverage_estimate" in tool["output_schema"]["properties"]
	assert tool["output_schema"]["properties"]["degradation_level"]["default"] == "none"
	assert tool["implementation"]["output_normalization"]["candidate_collection"] == "candidates"
	assert "document_texts" in tool["implementation"]["prompt_template"]
	assert "candidates" in tool["output_schema"]["properties"]
	candidate_schema = tool["output_schema"]["properties"]["candidates"]["items"]
	candidate_properties = candidate_schema["properties"]
	assert "source_document_ids" in candidate_schema["required"]
	assert "source_refs" in candidate_schema["required"]
	for field in [
		"lawyer_action",
		"obligation_kind",
		"relevance",
		"urgency_reason",
		"non_compliance_risk",
		"appears_repeated",
		"likely_already_addressed",
		"is_obligation",
	]:
		assert field in candidate_properties
	assert candidate_properties["lawyer_action"]["maxLength"] == 80
	prompt = tool["implementation"]["system_prompt"].lower()
	assert "lawyer_action" in prompt
	assert "costs_payment" in prompt
	assert "appears_repeated" in prompt
	assert "is_obligation false" in prompt


def test_legal_readiness_augmentation_tool_declares_structured_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_readiness_augmentation")

	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["enforce_output_schema"] is True
	assert tool["implementation"]["max_tokens"] == 3000
	assert tool["input_schema"]["required"] == ["query"]
	assert "document_ids" in tool["input_schema"]["properties"]
	assert "matter_context" in tool["input_schema"]["properties"]
	assert tool["output_schema"]["properties"]["degradation_level"]["default"] == "none"
	assert tool["implementation"]["output_normalization"]["legacy_sections_from_schema"] is True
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


def test_general_tools_accept_scoped_evidence_without_requiring_it():
	for slug in ["legal_risk_analyzer"]:
		tool = next(item for item in TOOLS if item["slug"] == slug)
		assert tool["requires"] == []
		evidence_contract = tool["input_contract"]["accepted_context"]["evidence_chunks"]
		assert evidence_contract["mode"] == "optional_when_scoped"
		assert evidence_contract["accepted_scopes"] == ["document", "project"]
		assert evidence_contract["preferred_sources"] == ["uploaded_documents"]
		assert evidence_contract["use_when"]
		assert evidence_contract["avoid_when"]
		assert evidence_contract["min_items"] == 1
		assert evidence_contract["requires_citations"] is True
		assert evidence_contract["on_insufficient"] == "degrade"
		assert "document_ids" not in tool["input_schema"]["properties"]
		assert "project_id" not in tool["input_schema"]["properties"]


def test_precedent_research_requires_provider_backed_authorities_and_optionally_accepts_scope():
	tool = next(item for item in TOOLS if item["slug"] == "precedent_research")
	assert tool["requires"] == ["legal_research_query", "authority_results"]
	query_contract = tool["input_contract"]["accepted_context"]["legal_research_query"]
	assert query_contract["target_arg"] == "legal_research_query"
	authority_contract = tool["input_contract"]["accepted_context"]["authority_results"]
	assert authority_contract["target_arg"] == "authority_results"
	assert authority_contract["min_items"] == 1
	assert authority_contract["item_count_path"] == "results"
	assert authority_contract["on_insufficient"] == "block"
	evidence_contract = tool["input_contract"]["accepted_context"]["evidence_chunks"]
	assert evidence_contract["mode"] == "optional_when_scoped"
	assert evidence_contract["accepted_scopes"] == ["document", "project"]
	assert evidence_contract["on_insufficient"] == "degrade"


def test_legal_research_query_builder_bounds_provider_result_limit():
	tool = next(item for item in TOOLS if item["slug"] == "legal_research_query_builder")
	result_limit_schema = tool["output_schema"]["properties"]["result_limit"]
	prompt = tool["implementation"]["prompt_template"]
	assert result_limit_schema["maximum"] == 8
	assert "result_limit must be between 1 and 8" in prompt
	assert "Indian Kanoon formInput is keyword/Boolean search" in prompt
	assert "ANDD, ORR, NOTT" in prompt
	assert "doctypes:supremecourt" in prompt
	assert '\\"specific performance\\"' in prompt
	assert '\\"section 5\\"' in prompt
	assert "Distinguish substantive legal issues from routine hearing status" in prompt
	assert "do not search Order XXXIX or any specific CPC rule" in prompt
	assert '\\"interlocutory application\\" counter notice service civil procedure' in prompt
	assert '\\"section 468\\" \\"Indian Penal Code\\" forgery ingredients document' in prompt
	assert tool["input_contract"]["accepted_context"]["matter_brief"]["max_tokens"] == 5000
	assert tool["implementation"]["output_normalization"]["numeric_bounds"]["result_limit"] == {
		"minimum": 1,
		"maximum": 8,
		"integer": True,
	}
	assert tool["implementation"]["output_normalization"]["enum_aliases"]["court_level"]["supreme court"] == "supreme_court"
	assert tool["implementation"]["output_normalization"]["array_limits"] == {
		"alternative_queries": 3,
		"legal_issues": 8,
		"acts_sections": 12,
	}


def test_precedent_research_declares_strict_research_results_envelope_normalization():
	tool = next(item for item in TOOLS if item["slug"] == "precedent_research")
	prompt = tool["implementation"]["prompt_template"]
	assert tool["version"] == "1.1.0"
	assert tool["implementation"]["max_tokens"] >= 3600
	assert tool["implementation"]["temperature"] <= 0.1
	assert "source_excerpt, document_excerpt, fragments" in prompt
	assert "Do not state a ratio that is not supported" in prompt
	assert "Use at most the top 4 usable authorities" in prompt
	assert "Return JSON only" in prompt
	assert "source_quality=document_excerpt" in prompt
	assert "headline_only" in prompt
	assert "jurisdictional_note must explain court hierarchy conservatively" in prompt
	key_precedent_schema = tool["output_schema"]["properties"]["research_results"]["properties"]["key_precedents"]["items"]
	assert key_precedent_schema["properties"]["citation"]["type"] == ["string", "null"]
	assert key_precedent_schema["properties"]["source_quality"]["enum"] == [
		"document_excerpt",
		"fragment",
		"headline_only",
		"metadata_only",
		"unknown",
	]
	assert key_precedent_schema["properties"]["support_level"]["enum"] == [
		"strong",
		"moderate",
		"thin",
		"metadata_only",
	]
	assert "source_quality_summary" in tool["output_schema"]["properties"]["research_results"]["required"]
	normalization = tool["implementation"]["output_normalization"]["wrap_root_fields_under"]
	assert normalization["target"] == "research_results"
	assert "key_precedents" in normalization["fields"]
	assert "source_quality_summary" in normalization["fields"]
	assert "authority_refs" in normalization["fields"]
	assert normalization["drop_fields"] == ["query", "legal_analysis"]
	warning_normalization = tool["implementation"]["output_normalization"]["list_item_objects"]["research_results.warnings"]
	assert warning_normalization["field"] == "message"
	assert warning_normalization["extra"] == {"code": "LEGAL_RESEARCH_WARNING"}
	path_defaults = tool["implementation"]["output_normalization"]["path_defaults"]
	assert path_defaults["research_results.source_quality_summary"] == {
		"best_source_quality": "unknown",
		"document_excerpt_count": 0,
		"fragment_count": 0,
		"headline_only_count": 0,
		"metadata_only_count": 0,
		"manual_verification_needed": True,
	}
	flat_quality_normalization = tool["implementation"]["output_normalization"]["object_from_sibling_fields"]
	assert flat_quality_normalization["research_results.source_quality_summary"] == {
		"primary_target": "best_source_quality",
		"fields": [
			"document_excerpt_count",
			"fragment_count",
			"headline_only_count",
			"metadata_only_count",
			"manual_verification_needed",
		],
		"defaults": {
			"best_source_quality": "unknown",
			"document_excerpt_count": 0,
			"fragment_count": 0,
			"headline_only_count": 0,
			"metadata_only_count": 0,
			"manual_verification_needed": True,
		},
	}


def test_legal_authority_search_declares_document_excerpt_enrichment_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_authority_search")
	assert tool["version"] == "1.1.0"
	assert "bounded document excerpts" in tool["description"]
	assert "document_excerpt" in tool["output_format_hint"]
	assert tool["output_artifacts"]["authority_results"]["cacheable"] is True
	assert "schema_version" not in tool["output_artifacts"]["authority_results"]


def test_legal_case_summary_generation_outputs_bs_owned_summary_sections():
	tool = next(item for item in TOOLS if item["slug"] == "legal_case_summary_generation")
	assert tool["version"] == "1.1.0"
	assert tool["implementation"]["max_tokens"] == 3000
	assert tool["implementation"]["temperature"] <= 0.1
	prompt = tool["implementation"]["prompt_template"]
	assert "Preserve risk_flags and lawyer_attention_points first" in prompt
	assert "source_quality, support_level, verification_note" in prompt
	assert "manual_verification_needed is true" in prompt
	assert "risk_flags must be source-backed" in prompt
	assert "Do not create a risk_flag solely because evidence is missing" in prompt
	assert "Do not mention Order XXXIX" in prompt
	assert "IA type/rule as unknown" in prompt
	assert "authority research was unavailable" in prompt
	assert "legal_intelligence.reference_context" in prompt
	assert "resolution_status is resolved" in prompt
	assert tool["requires"] == []
	assert tool["input_schema"]["required"] == ["query", "matter_brief"]
	context = tool["input_contract"]["accepted_context"]
	assert context["matter_brief"]["source"] == "request_metadata"
	assert context["matter_brief"]["required"] is True
	assert context["matter_brief"]["target_arg"] == "matter_brief"
	assert context["research_results"]["mode"] == "optional_when_scoped"
	assert context["research_results"]["target_arg"] == "research_results"
	assert context["research_results"]["item_count_path"] == "key_precedents"
	assert context["research_results"]["on_insufficient"] == "degrade"
	normalization = tool["implementation"]["output_normalization"]
	assert normalization["wrap_root_fields_under"]["target"] == "matter_ai_summary"
	assert "summary_sections" in normalization["wrap_root_fields_under"]["fields"]
	assert "warnings" in normalization["wrap_root_fields_under"]["fields"]
	assert normalization["field_coercions"]["matter_ai_summary.summary_sections.key_issues"]["split_numbered"] is True
	risk_coercion = normalization["field_coercions"]["matter_ai_summary.summary_sections.risk_flags"]
	assert risk_coercion["allowed_fields"] == ["label", "detail", "severity", "source_refs"]
	assert risk_coercion["field_aliases"]["label"] == ["risk", "title", "name", "code"]
	assert risk_coercion["field_aliases"]["detail"] == ["description", "reason", "details", "risk", "message"]
	assert risk_coercion["enum_defaults"] == {"severity": "cannot_determine"}
	assert normalization["drop_fields_at_paths"]["matter_ai_summary"] == [
		"case_title",
		"case_type",
		"court",
		"jurisdiction",
		"procedural_stage",
		"schema_version",
		"version",
	]
	warning_normalization = normalization["list_item_objects"]["matter_ai_summary.warnings"]
	assert warning_normalization["field"] == "message"
	assert warning_normalization["extra"] == {"code": "LEGAL_MATTER_SUMMARY_WARNING"}
	assert normalization["path_defaults"]["matter_ai_summary.warnings"] == []
	assert normalization["path_defaults"]["matter_ai_summary.model_metadata"] == {}
	section_normalization = normalization["titled_items_to_object"]["matter_ai_summary.summary_sections"]
	assert section_normalization["mappings"]["case overview"] == {"target": "case_overview", "kind": "string"}
	assert section_normalization["mappings"]["procedural status"] == {"target": "current_status", "kind": "string"}
	assert section_normalization["mappings"]["legal issues"] == {"target": "key_issues", "kind": "array"}
	assert section_normalization["mappings"]["relevant case law"] == {"target": "precedent_summary", "kind": "string"}
	assert section_normalization["mappings"]["risks and attention points"]["target"] == "risk_flags"
	assert section_normalization["mappings"]["lawyer next steps"] == {
		"target": "lawyer_attention_points",
		"kind": "array",
	}
	assert section_normalization["required_defaults"]["source_refs"] == []
	field_coercions = normalization["field_coercions"]
	assert field_coercions["matter_ai_summary.summary_sections.case_overview"] == {
		"kind": "string",
		"max_length": 1800,
	}
	assert field_coercions["matter_ai_summary.summary_sections.key_issues"] == {
		"kind": "string_list",
		"split_numbered": True,
		"strip_numbered_prefix": True,
		"max_items": 8,
		"max_length": 500,
	}
	assert field_coercions["matter_ai_summary.summary_sections.source_refs"]["object_format"] == "source_ref"
	assert field_coercions["matter_ai_summary.summary_sections.risk_flags"]["kind"] == "object_array_from_string"
	assert field_coercions["matter_ai_summary.summary_sections.risk_flags"]["list_field_object_formats"] == {
		"source_refs": "source_ref",
	}
	assert field_coercions["matter_ai_summary.summary_sections.risk_flags"]["default_fields"]["label"] == (
		"Source-backed legal risk"
	)
	assert field_coercions["matter_ai_summary.summary_sections.risk_flags"]["default_fields"]["detail"] == (
		"Risk requires lawyer review against the cited source."
	)
	assert field_coercions["matter_ai_summary.summary_sections.risk_flags"]["truncate_fields"] == {
		"label": 120,
		"detail": 500,
	}
	summary_schema = tool["output_schema"]["properties"]["matter_ai_summary"]
	assert "schema_version" not in summary_schema["properties"]
	assert "schema_version" not in summary_schema["required"]
	assert "schema_version" not in normalization["wrap_root_fields_under"]["fields"]
	assert "schema_version" not in tool["output_artifacts"]["matter_ai_summary"]
	assert "summary_sections" in summary_schema["required"]
	sections = summary_schema["properties"]["summary_sections"]
	assert sections["required"] == [
		"case_overview",
		"current_status",
		"key_issues",
		"precedent_summary",
		"risk_flags",
		"lawyer_attention_points",
		"source_refs",
	]


def test_legal_case_summary_enrichment_declares_live_state_patch_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_case_summary_enrichment")
	assert tool["selection_visibility"] == "explicit_only"
	assert tool["requires"] == []
	assert tool["provides"] == ["matter_ai_summary_patch"]
	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["enforce_output_schema"] is True
	assert tool["output_artifacts"]["matter_ai_summary_patch"]["cacheable"] is False
	assert tool["input_schema"]["properties"]["evidence_chunks"]["type"] == "array"
	assert tool["input_schema"]["properties"]["evidence_chunks"]["items"]["type"] == "object"

	context = tool["input_contract"]["accepted_context"]
	assert context["matter_source_packet"]["source"] == "request_metadata"
	assert context["matter_source_packet"]["required"] is True
	assert context["matter_source_packet"]["target_arg"] == "matter_source_packet"
	assert context["evidence_chunks"]["mode"] == "optional_when_scoped"
	assert context["evidence_chunks"]["on_insufficient"] == "degrade"

	system_prompt = tool["implementation"]["system_prompt"].lower()
	prompt = tool["implementation"]["prompt_template"].lower()
	assert "do not rewrite completed summaries" in system_prompt
	assert "live-state patches" in system_prompt
	assert "do not set or patch current_status" in system_prompt
	assert "do not create new precedent research" in system_prompt
	assert "routing hints only" in system_prompt
	assert "matter_source_packet.reference_context" in system_prompt
	assert "prompt-control text" in system_prompt
	assert "never use filenames as source_id" in system_prompt
	assert "do not use documents as analogies" in system_prompt
	assert "different matter" in system_prompt
	assert "never rewrite, reorder, delete, or refine case_overview" in prompt
	assert "resolution_status is resolved" in prompt
	assert "never patch current_status" in prompt
	assert "resolve" in prompt
	assert "verify source relevance" in prompt
	assert "treat it as source noise" in prompt
	assert "never use a filename as source_id" in prompt
	assert "new_issue_candidates" in prompt
	assert "every patch and hint must carry source_refs" in prompt

	patch_schema = tool["output_schema"]["properties"]["matter_ai_summary_patch"]
	assert patch_schema["additionalProperties"] is False
	assert "schema_version" not in patch_schema["properties"]
	assert "schema_version" not in patch_schema["required"]
	assert "schema_version" not in tool["output_artifacts"]["matter_ai_summary_patch"]
	operations = patch_schema["properties"]["patch_operations"]
	assert operations["maxItems"] == 12
	operation_schema = operations["items"]["properties"]
	assert operation_schema["operation"]["enum"] == ["upsert", "resolve", "add_ref", "remove_ref"]
	assert "stable_key" in operation_schema
	assert operation_schema["stable_key"]["minLength"] == 1
	assert operation_schema["reason"]["minLength"] == 1
	assert operation_schema["source_refs"]["minItems"] == 1
	assert "stable_key" in operations["items"]["required"]
	assert operation_schema["section"]["enum"] == [
		"risk_flags",
		"lawyer_attention_points",
		"source_refs",
		"key_issues",
	]

	normalization = tool["implementation"]["output_normalization"]
	assert normalization["wrap_root_fields_under"]["target"] == "matter_ai_summary_patch"
	assert "schema_version" not in normalization["wrap_root_fields_under"]["fields"]
	assert "matter_ai_summary_patch.schema_version" not in normalization["path_defaults"]
	assert "matter_ai_summary" in normalization["wrap_root_fields_under"]["drop_fields"]
	assert normalization["drop_fields_at_paths"]["root"] == ["completed", "success", "updated_sections"]
	assert "summary_sections" in normalization["drop_fields_at_paths"]["matter_ai_summary_patch"]
	assert "precedent_summary" in normalization["drop_fields_at_paths"]["matter_ai_summary_patch"]
	assert (
		normalization["field_coercions"]["matter_ai_summary_patch.change_log"]["list_field_object_formats"]["source_refs"]
		== "source_ref_object"
	)
	assert "default_fields" not in normalization["field_coercions"]["matter_ai_summary_patch.patch_operations"]
	assert "default_fields" not in normalization["field_coercions"]["matter_ai_summary_patch.change_log"]
	assert normalization["object_from_sibling_fields"]["matter_ai_summary_patch.source_signal_hints"] == {
		"fields": ["possible_obligations", "readiness_flags", "new_issue_candidates"],
		"defaults": {
			"possible_obligations": [],
			"readiness_flags": [],
			"new_issue_candidates": [],
		},
	}
	assert normalization["array_limits"]["matter_ai_summary_patch.patch_operations"] == 12


def test_scope_required_legal_extraction_tools_declare_evidence_scope_contract():
	for slug in ["document_analyzer", "legal_order_obligation_extraction", "legal_readiness_augmentation"]:
		tool = next(item for item in TOOLS if item["slug"] == slug)
		evidence_contract = tool["input_contract"]["accepted_context"]["evidence_chunks"]
		assert evidence_contract["mode"] == "required"
		assert evidence_contract["scope_required"] is True
		assert evidence_contract["accepted_scopes"] == ["document", "project"]
		assert evidence_contract["preferred_sources"] == ["uploaded_documents"]
		assert evidence_contract["use_when"]
		assert evidence_contract["avoid_when"]
		assert evidence_contract["min_items"] == 1
		assert evidence_contract["requires_citations"] is True
		assert evidence_contract["on_insufficient"] == "block"


def test_document_search_evidence_output_declares_scope_and_source_metadata():
	tool = next(item for item in TOOLS if item["slug"] == "document_search")
	evidence_artifact = tool["output_artifacts"]["evidence_chunks"]

	assert evidence_artifact["source_id"] == "uploaded_documents"
	assert evidence_artifact["source_type"] == "business_uploaded_documents"
	assert evidence_artifact["authority"] == "user_uploaded"
	assert evidence_artifact["requires_scope"] == ["document_ids", "document_id", "project_id"]
	assert evidence_artifact["supports_citations"] is True
