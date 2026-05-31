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
	assert tool["input_contract"]["accepted_context"]["matter_intelligence_packet"]["max_tokens"] == 7000
	assert "Optional Legal matter intelligence packet" in prompt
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


def test_legal_authority_search_declares_document_excerpt_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_authority_search")
	assert tool["version"] == "1.1.0"
	assert "bounded document excerpts" in tool["description"]
	assert "document_excerpt" in tool["output_format_hint"]
	assert tool["output_artifacts"]["authority_results"]["cacheable"] is True
	assert "schema_version" not in tool["output_artifacts"]["authority_results"]


def test_legal_case_intelligence_brief_declares_delta_aware_useful_brief_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_case_intelligence_brief")
	assert tool["version"] == "2.1.8"
	assert tool["selection_visibility"] == "explicit_only"
	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["enforce_output_schema"] is True
	assert tool["implementation"]["max_tokens"] == 8000
	assert tool["implementation"]["temperature"] <= 0.1
	assert tool["requires"] == []
	assert tool["provides"] == ["matter_ai_summary", "brief_change_summary", "research_results", "research_manifest"]
	assert tool["input_schema"]["required"] == ["query", "matter_intelligence_packet"]

	context = tool["input_contract"]["accepted_context"]
	assert context["matter_intelligence_packet"]["source"] == "request_metadata"
	assert context["matter_intelligence_packet"]["required"] is True
	assert context["matter_intelligence_packet"]["target_arg"] == "matter_intelligence_packet"
	assert context["matter_intelligence_packet"]["on_insufficient"] == "block"
	assert context["matter_intelligence_packet"]["max_tokens"] == 20000

	system_prompt = tool["implementation"]["system_prompt"].lower()
	prompt = tool["implementation"]["prompt_template"].lower()
	assert "delta_aware_refresh" in system_prompt
	assert "previous_summary" in system_prompt
	assert "research_policy" in system_prompt
	assert "court_record_facts" in system_prompt
	assert "withheld fields as unknown" in system_prompt
	assert "do not rewrite stable sections for style" in system_prompt
	assert "useful first brief" in system_prompt
	assert "court facts and timeline can support useful key_issues" in system_prompt
	assert "procedural issue framing or questions raised by the checked court record" in system_prompt
	assert "key_issues and lawyer_attention_points should not be empty" in system_prompt
	assert "useful source-checkable analysis over empty sections" in system_prompt
	assert "determine mode only from matter_intelligence_packet.generation_mode" in prompt
	assert "do not return patch operations" in prompt
	assert "preserve the previous summary" in prompt
	assert "changed_sections should list only sections whose meaning changed" in prompt
	assert "absent, null, or withheld provider fields as unknown" in prompt
	assert "reasonable high-level issue framing" in prompt
	assert "key issues can include procedural issue framing" in prompt
	assert "produce 2-5 key_issues and 2-5 lawyer_attention_points" in prompt
	assert "warnings must be objects" in prompt
	assert "brief_change_summary" in prompt
	assert "manual lawyer/source verification" in prompt
	assert "root json object must contain only status and matter_ai_summary" in prompt
	assert "never beside it" in system_prompt

	normalization = tool["implementation"]["output_normalization"]
	assert normalization["list_item_objects"]["matter_ai_summary.warnings"]["field"] == "message"
	assert normalization["wrap_root_fields_under"]["target"] == "matter_ai_summary"
	assert "brief_change_summary" in normalization["wrap_root_fields_under"]["fields"]
	assert "research_manifest" in normalization["wrap_root_fields_under"]["fields"]
	legacy_map = normalization["object_from_sibling_fields"]["matter_ai_summary.summary_sections"]
	assert legacy_map["field_map"]["procedural_posture"] == "current_status"
	assert legacy_map["field_map"]["key_issues"] == "key_issues"
	assert legacy_map["field_map"]["legal_analysis"] == "key_issues"
	assert legacy_map["field_map"]["lawyer_attention_points"] == "lawyer_attention_points"
	assert legacy_map["field_map"]["next_steps"] == "lawyer_attention_points"
	assert legacy_map["field_map"]["risk_flags"] == "risk_flags"
	assert legacy_map["field_map"]["case_summary"] == "case_overview"
	assert legacy_map["field_map"]["source_refs"] == "source_refs"
	assert legacy_map["field_map"]["practical_implications"] == "lawyer_attention_points"
	assert normalization["field_aliases_at_paths"]["matter_ai_summary.summary_sections"]["case_summary"] == (
		"case_overview"
	)
	assert normalization["field_aliases_at_paths"]["matter_ai_summary.summary_sections"]["position_for_client"] == (
		"client_position"
	)
	assert normalization["field_aliases_at_paths"]["matter_ai_summary.summary_sections"]["missing_documents"] == (
		"missing_materials"
	)
	assert normalization["field_aliases_at_paths"]["matter_ai_summary.summary_sections"]["authorities"] == (
		"authorities_to_verify"
	)
	assert normalization["prune_additional_properties"] is True
	assert normalization["path_defaults"]["status"] == "completed"
	assert normalization["path_defaults"]["matter_ai_summary.research_results"] == {}
	assert normalization["path_defaults"]["matter_ai_summary.research_manifest"] == {}

	root_schema = tool["output_schema"]
	assert root_schema["additionalProperties"] is False
	assert set(root_schema["properties"]) == {"status", "matter_ai_summary"}
	summary_schema = tool["output_schema"]["properties"]["matter_ai_summary"]
	assert summary_schema["additionalProperties"] is False
	assert "summary_sections" in summary_schema["required"]
	assert summary_schema["required"] == ["summary_sections"]
	sections = summary_schema["properties"]["summary_sections"]
	assert sections["required"] == []
	for optional_field in [
		"one_line_takeaway",
		"client_position",
		"missing_materials",
		"authorities_to_verify",
		"supporting_authorities",
		"authority_refs",
		"authority_cards",
		"precedent_analysis",
	]:
		assert optional_field in sections["properties"]
	assert "procedural or legal issue framing" in sections["properties"]["key_issues"]["description"].lower()
	assert "practical lawyer-facing" in sections["properties"]["lawyer_attention_points"]["description"].lower()
	change_summary = summary_schema["properties"]["brief_change_summary"]
	assert change_summary["required"] == []
	assert "matter_ai_summary.summary_sections.case_overview" not in normalization["path_defaults"]
	assert "matter_ai_summary.summary_sections.current_status" not in normalization["path_defaults"]
	assert "matter_ai_summary.summary_sections.precedent_summary" not in normalization["path_defaults"]
	assert tool["output_artifacts"]["matter_ai_summary"]["cacheable"] is False
	assert tool["output_artifacts"]["brief_change_summary"]["source_path"] == (
		"data.structured_data.matter_ai_summary.brief_change_summary"
	)
	assert tool["output_artifacts"]["research_manifest"]["cacheable"] is False
	assert "use current_research from the packet" in tool["implementation"]["prompt_template"]
	assert "current_research is absent" in tool["implementation"]["prompt_template"]
	assert "faithfulness judge may review this output" in tool["implementation"]["prompt_template"]


def test_legal_case_intelligence_faithfulness_judge_declares_observe_only_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_case_intelligence_faithfulness_judge")
	assert tool["version"] == "1.0.1"
	assert tool["selection_visibility"] == "explicit_only"
	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["temperature"] == 0
	assert tool["side_effect"] == "read"
	assert tool["requires"] == []
	assert tool["provides"] == ["faithfulness_judge"]
	assert tool["input_schema"]["required"] == ["query", "faithfulness_judge_packet"]

	context = tool["input_contract"]["accepted_context"]
	assert context["faithfulness_judge_packet"]["source"] == "request_metadata"
	assert context["faithfulness_judge_packet"]["required"] is True
	assert context["faithfulness_judge_packet"]["target_arg"] == "faithfulness_judge_packet"
	assert context["faithfulness_judge_packet"]["on_insufficient"] == "block"

	schema = tool["output_schema"]
	assert schema["required"] == ["faithfulness_verdict", "findings", "judge_metadata"]
	assert "material_concerns" in schema["properties"]["faithfulness_verdict"]["enum"]
	finding_schema = schema["properties"]["findings"]["items"]
	assert "unsupported_ia_relief" in finding_schema["properties"]["finding_type"]["enum"]
	assert "manual_verification_assurance" in finding_schema["properties"]["finding_type"]["enum"]
	assert "source_refs_examined" in finding_schema["required"]

	system_prompt = tool["implementation"]["system_prompt"].lower()
	prompt = tool["implementation"]["prompt_template"].lower()
	assert "observe-only" in system_prompt
	assert "never rewrite the brief" in system_prompt
	assert "never provide legal advice" in system_prompt
	assert "source support, not whether the legal strategy is correct" in prompt
	normalization = tool["implementation"]["output_normalization"]
	assert normalization["enum_aliases"]["faithfulness_verdict"]["faithful"] == "supported"
	assert normalization["path_defaults"]["judge_metadata"]["tool_version"] == "1.0.1"


def test_legal_case_intelligence_schema_repair_declares_repair_only_contract():
	tool = next(item for item in TOOLS if item["slug"] == "legal_case_intelligence_schema_repair")
	assert tool["version"] == "1.0.3"
	assert tool["selection_visibility"] == "explicit_only"
	assert tool["side_effect"] == "read"
	assert tool["implementation"]["type"] == "template"
	assert tool["implementation"]["temperature"] == 0
	assert tool["implementation"]["enforce_output_schema"] is True
	assert tool["requires"] == []
	assert tool["provides"] == ["schema_repair"]
	assert tool["input_schema"]["required"] == ["query", "schema_repair_packet"]

	context = tool["input_contract"]["accepted_context"]
	assert context["schema_repair_packet"]["source"] == "request_metadata"
	assert context["schema_repair_packet"]["required"] is True
	assert context["schema_repair_packet"]["target_arg"] == "schema_repair_packet"
	assert context["schema_repair_packet"]["on_insufficient"] == "block"

	schema = tool["output_schema"]
	assert schema["required"] == ["repair_status", "matter_ai_summary", "repair_notes"]
	assert "unrecoverable" in schema["properties"]["repair_status"]["enum"]
	matter_schema = schema["properties"]["matter_ai_summary"]
	assert matter_schema["additionalProperties"] is False
	assert matter_schema["required"] == ["summary_sections"]
	assert matter_schema["properties"]["summary_sections"]["additionalProperties"] is False
	assert "one_line_takeaway" in matter_schema["properties"]["summary_sections"]["properties"]
	assert "missing_materials" in matter_schema["properties"]["summary_sections"]["properties"]
	normalization = tool["implementation"]["output_normalization"]
	assert normalization["field_coercions"]["repair_notes"]["kind"] == "string_list"
	assert normalization["path_defaults"]["repair_status"] == "repaired"
	assert "matter_ai_summary.summary_sections.case_overview" not in normalization["path_defaults"]
	assert "matter_ai_summary.summary_sections.current_status" not in normalization["path_defaults"]
	legacy_map = normalization["object_from_sibling_fields"]["matter_ai_summary.summary_sections"]
	assert legacy_map["field_map"]["procedural_posture"] == "current_status"
	assert legacy_map["field_map"]["legal_analysis"] == "key_issues"
	assert legacy_map["field_map"]["case_summary"] == "case_overview"
	assert legacy_map["field_map"]["practical_implications"] == "lawyer_attention_points"
	assert normalization["field_aliases_at_paths"]["matter_ai_summary.summary_sections"]["case_summary"] == (
		"case_overview"
	)
	assert normalization["field_aliases_at_paths"]["matter_ai_summary.summary_sections"]["missing_documents"] == (
		"missing_materials"
	)
	assert normalization["prune_additional_properties"] is True

	system_prompt = tool["implementation"]["system_prompt"].lower()
	prompt = tool["implementation"]["prompt_template"].lower()
	assert "not a legal summarizer" in system_prompt
	assert "do not add legal analysis" in system_prompt
	assert "only reshape existing content" in prompt
	assert "court facts" in prompt
	assert "intentionally not provided" in prompt
	assert "return repair_status unrecoverable" in prompt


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
