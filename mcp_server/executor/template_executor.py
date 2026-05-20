# mcp_server/executor/template_executor.py
"""
Template Executor
=================

Production-ready TEMPLATE tool executor with input resolution.

THIS IS OUR SCALING SUPERPOWER!
- Add new tools by inserting MongoDB documents
- No code deploy needed
- Automatic document resolution

Pipeline:
1. Validate inputs (JSON Schema)
2. Resolve inputs (document_id → content)
3. Fill prompt template
4. Call LLM
5. Return structured result
"""

import json
import time
from typing import Dict, Any, Optional, List

import jsonschema
from jsonschema import ValidationError as JsonSchemaValidationError

from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.executor.protocols import ToolImplementationExecutorProtocol
from mcp_server.exceptions import (TemplateExecutionError, ResolverError, LLMInvocationError, InputValidationError, )
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.executor.template_tools.prompt_renderer import TemplatePromptRenderer
from mcp_server.executor.tool_execution.input_normalization import apply_schema_defaults
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger, log_operation

logger=StructuredLogger.get_logger("mcp-server.template-executor")


class TemplateExecutor(ToolImplementationExecutorProtocol):
	"""
	Production-ready template executor with input resolution.
	
	Features:
	- Automatic input resolution (document_id → content)
	- Structured error handling with typed exceptions
	- Execution logging with StructuredLogger
	- Configurable LLM client (DI-ready)
	"""
	
	def __init__(
		self,
		llm_client: LLMClientProtocol,
		input_resolver_registry: Optional[InputResolverRegistry] = None,
		prompt_renderer: Optional[TemplatePromptRenderer] = None,
		default_model: str = "anthropic.claude-3-haiku-20240307-v1:0",
		default_max_tokens: int = 1000,
		default_temperature: float = 0.3,
	):
		"""
		Initialize template executor.
		
		Args:
			llm_client: LLM client for invoking models
			input_resolver_registry: Registry of input resolvers
			prompt_renderer: Safe renderer for prompt templates
			default_model: Default LLM model
			default_max_tokens: Default max output tokens
			default_temperature: Default sampling temperature
		"""
		self._llm_client=llm_client
		self._input_resolver_registry=input_resolver_registry or InputResolverRegistry()
		self._prompt_renderer=prompt_renderer or TemplatePromptRenderer()
		self._default_model=default_model
		self._default_max_tokens=default_max_tokens
		self._default_temperature=default_temperature
	
	@log_operation(component="TemplateExecutor")
	async def execute(self, tool: Tool, context: Dict[str, Any], input_data: Dict[str, Any]) -> ExecutionResult:
		"""
		Execute a TEMPLATE tool.
		
		Args:
			tool: Tool definition from MongoDB
			context: Execution context (business_id, user_id)
			input_data: Input parameters from user
		
		Returns:
			ExecutionResult with LLM response
		"""
		start_time=time.time()
		resolvers_applied: List[str]=[]
		business_id=context.get("business_id")
		
		try:
			impl=tool.implementation
			
			logger.debug("Starting template execution", tool_slug=tool.slug, business_id=business_id,
						 input_keys=list(input_data.keys()))
			
			# 1. Resolve explicit document inputs before validation.
			# Resolvers hydrate provided document_id/document_ids into text; they do not infer scope.
			context["token_budget"] = input_data.get("token_budget")
			enriched_input, resolvers_applied=await self._resolve_inputs(input_data=input_data, context=context,
																		 tool_slug=tool.slug)
			
			if resolvers_applied:
				logger.info("Input resolution complete", tool_slug=tool.slug, resolvers_applied=resolvers_applied,
							business_id=business_id)
			
			# 2. Validate enriched inputs against JSON Schema (after resolvers have injected fields)
			self._validate_input(tool, enriched_input)
			
			# 3. Validate template configuration
			prompt_template=impl.get("prompt_template")
			if not prompt_template:
				raise TemplateExecutionError(message="Template tool missing prompt_template", tool_slug=tool.slug,
											 error_code="MISSING_TEMPLATE")
			
			# 4. Get template configuration
			model=impl.get("model", self._default_model)
			max_tokens=self._effective_max_tokens(
				configured=impl.get("max_tokens", self._default_max_tokens),
				input_data=enriched_input,
			)
			temperature=impl.get("temperature", self._default_temperature)
			system_prompt=impl.get("system_prompt")
			
			# 5. Fill template with enriched input
			# Inject context fields (domain, business_id) so templates can adapt per vertical
			template_data = {**enriched_input}
			template_data.setdefault("domain", context.get("domain", "all"))
			template_data.setdefault("business_id", business_id or "")
			filled_prompt=self._prompt_renderer.render(prompt_template, template_data)
			
			# 5b. Inject output_format_hint if not "auto"
			output_format=getattr(tool, 'output_format_hint', None) or impl.get("output_format_hint")
			if output_format and output_format != "auto":
				format_labels={
					"structured_report": "a structured report with clear sections",
					"bullet_points": "bullet points",
					"table": "a table format",
					"narrative": "a narrative paragraph format",
				}
				hint=format_labels.get(output_format, output_format)
				filled_prompt += f"\n\nFormat your response as: {hint}"
			
			# 6. Call LLM
			response_text, tokens_used=await self._invoke_llm(prompt=filled_prompt, system_prompt=system_prompt,
															  model=model, max_tokens=max_tokens,
															  temperature=temperature, tool_slug=tool.slug)
			structured_data = (
				self._parse_and_validate_output(tool, response_text, input_data=enriched_input)
				if self._enforces_output_schema(tool)
				else None
			)
			response_payload = (
				json.dumps(structured_data, ensure_ascii=True)
				if structured_data is not None
				else response_text
			)
			
			# 7. Calculate latency
			latency_ms=int((time.time() - start_time) * 1000)
			
			logger.info("Template execution complete", tool_slug=tool.slug, business_id=business_id,
						latency_ms=latency_ms, tokens_used=tokens_used, model=model)
			
			# 8. Return success result with provenance from document resolvers.
			data={
				"response": response_payload,
				"model": model,
				"tokens_used": tokens_used,
				"sources": self._source_refs_from_context(context, tool.slug),
			}
			if structured_data is not None:
				data["structured_data"] = structured_data
			return ExecutionResult.success_result(
				data=data, latency_ms=latency_ms,
				tokens_used=tokens_used, model_used=model, resolvers_applied=resolvers_applied)
		
		except (TemplateExecutionError, ResolverError, LLMInvocationError, InputValidationError):
			# Re-raise typed exceptions
			raise
		
		except Exception as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.error("Template execution failed", tool_slug=tool.slug, business_id=business_id, error=str(e),
						 latency_ms=latency_ms, resolvers_applied=resolvers_applied)
			raise TemplateExecutionError(message=f"Template execution failed: {e}", tool_slug=tool.slug,
										 error_code="EXECUTION_FAILED",
										 details={"resolvers_applied": resolvers_applied}, cause=e)
	
	async def _resolve_inputs(self, input_data: Dict[str, Any], context: Dict[str, Any], tool_slug: str) -> tuple[
		Dict[str, Any], List[str]]:
		"""Resolve inputs using registered resolvers."""
		try:
			return await self._input_resolver_registry.resolve_all(input_data, context)
		except Exception as e:
			# Convert to typed exception if not already
			if isinstance(e, ResolverError):
				raise
			raise ResolverError(message=f"Input resolution failed: {e}", resolver_type="unknown", input_field="unknown",
								tool_slug=tool_slug, cause=e)
	
	def _validate_input(self, tool: Tool, input_data: Dict[str, Any]) -> None:
		"""
		Validate input against tool's JSON Schema.
		
		Args:
			tool: Tool definition with input_schema
			input_data: Input data to validate
		
		Raises:
			InputValidationError: If validation fails
		"""
		input_schema=tool.input_schema
		if not input_schema:
			return  # No schema = no validation
		
		try:
			jsonschema.validate(instance=input_data, schema=input_schema)
		except JsonSchemaValidationError as e:
			# Extract field name from validation path
			field=".".join(str(p) for p in e.absolute_path) if e.absolute_path else "root"
			expected_type=e.schema.get("type") if isinstance(e.schema, dict) else None
			
			raise InputValidationError(message=f"Input validation failed: {e.message}", tool_slug=tool.slug,
									   field=field, expected_type=str(expected_type) if expected_type else None,
									   details={"schema_path": list(e.schema_path), "validator": e.validator,
												"validator_value": str(e.validator_value)[:100]  # Truncate for safety
												})
	
	async def _invoke_llm(self, prompt: str, system_prompt: Optional[str], model: str, max_tokens: int,
						  temperature: float, tool_slug: str) -> tuple[str, int]:
		"""Invoke LLM with error handling."""
		try:
			return await self._llm_client.invoke(prompt=prompt, system_prompt=system_prompt, model=model,
												 max_tokens=max_tokens, temperature=temperature)
		except Exception as e:
			raise LLMInvocationError(message=f"LLM invocation failed: {e}", model=model, tool_slug=tool_slug, cause=e)

	def _parse_and_validate_output(
		self,
		tool: Tool,
		response_text: str,
		*,
		input_data: Optional[Dict[str, Any]] = None,
	) -> Dict[str, Any]:
		try:
			parsed = json.loads(str(response_text or "").strip())
		except (TypeError, json.JSONDecodeError) as e:
			raise TemplateExecutionError(
				message="Template output was not valid JSON",
				tool_slug=tool.slug,
				error_code="INVALID_JSON_OUTPUT",
				cause=e,
			)
		if not isinstance(parsed, dict):
			raise TemplateExecutionError(
				message="Template output JSON must be an object",
				tool_slug=tool.slug,
				error_code="INVALID_OUTPUT_SHAPE",
			)
		parsed, normalization_notes = self._normalize_output_for_schema(tool, parsed, input_data=input_data)
		if normalization_notes:
			logger.info(
				"Template output normalized to declared schema",
				tool_slug=tool.slug,
				normalization_notes=normalization_notes,
			)
		try:
			jsonschema.validate(instance=parsed, schema=tool.output_schema or {})
		except JsonSchemaValidationError as e:
			field = ".".join(str(p) for p in e.absolute_path) if e.absolute_path else "root"
			raise TemplateExecutionError(
				message=f"Template output validation failed at {field}: {e.message}",
				tool_slug=tool.slug,
				error_code="OUTPUT_SCHEMA_VALIDATION_FAILED",
				details={
					"field": field,
					"validator": e.validator,
					"schema_path": list(e.schema_path),
				},
				cause=e,
			)
		return parsed

	def _normalize_output_for_schema(
		self,
		tool: Tool,
		parsed: Dict[str, Any],
		*,
		input_data: Optional[Dict[str, Any]] = None,
	) -> tuple[Dict[str, Any], List[str]]:
		normalization_notes: List[str] = []
		normalized = dict(parsed)
		if self._normalize_status_alias(normalized, tool.output_schema or {}):
			normalization_notes.append("status_alias")
		defaulted = apply_schema_defaults(normalized, tool.output_schema or {})
		if defaulted != normalized:
			normalized = defaulted
			normalization_notes.append("schema_defaults")
		output_normalization = (
			tool.implementation.get("output_normalization")
			if isinstance(tool.implementation, dict)
			else None
		) or {}
		if self._normalize_candidate_collection(
			normalized,
			input_data=input_data or {},
			output_schema=tool.output_schema or {},
			config=output_normalization,
		):
			normalization_notes.append("candidate_fields")
		if output_normalization.get("legacy_sections_from_schema"):
			section_normalized = self._normalize_legacy_sections_from_schema(normalized, tool.output_schema or {})
			if section_normalized is not normalized:
				normalized = section_normalized
				normalization_notes.append("legacy_section_envelope")
			if self._normalize_status_alias(normalized, tool.output_schema or {}):
				normalization_notes.append("section_status_alias")
		return normalized, normalization_notes

	@classmethod
	def _normalize_candidate_collection(
		cls,
		payload: Dict[str, Any],
		*,
		input_data: Dict[str, Any],
		output_schema: Dict[str, Any],
		config: Dict[str, Any],
	) -> bool:
		collection_name = str(config.get("candidate_collection") or "").strip()
		if not collection_name:
			return False
		candidates = payload.get(collection_name)
		if not isinstance(candidates, list):
			return False
		document_ids: List[str] = []
		for field in config.get("source_document_ids_from_input") or []:
			document_ids = cls._string_list(input_data.get(field))
			if document_ids:
				break
		field_aliases = config.get("field_aliases") if isinstance(config.get("field_aliases"), dict) else {}
		default_fields = config.get("default_fields") if isinstance(config.get("default_fields"), dict) else {}
		truncate_fields = config.get("truncate_fields") if isinstance(config.get("truncate_fields"), dict) else {}
		list_fields = set(config.get("list_fields") or [])
		enum_defaults = config.get("enum_defaults") if isinstance(config.get("enum_defaults"), dict) else {}
		enum_keyword_rules = (
			config.get("enum_keyword_rules")
			if isinstance(config.get("enum_keyword_rules"), dict)
			else {}
		)
		enum_values = cls._candidate_enum_values(output_schema, collection_name)
		changed = False
		for candidate in candidates:
			if not isinstance(candidate, dict):
				continue
			before = dict(candidate)
			cls._apply_field_aliases(candidate, field_aliases, list_fields)
			for field in list_fields:
				if cls._is_present(candidate.get(field)):
					candidate[field] = cls._string_list(candidate.get(field))
			if not candidate.get("source_document_ids") and document_ids:
				candidate["source_document_ids"] = document_ids
			elif cls._is_present(candidate.get("source_document_ids")):
				candidate["source_document_ids"] = cls._string_list(candidate.get("source_document_ids"))
			for field, default in default_fields.items():
				if not cls._is_present(candidate.get(field)):
					candidate[field] = default
			for field, rules in enum_keyword_rules.items():
				allowed = enum_values.get(field) or []
				if cls._is_allowed_enum(candidate.get(field), allowed):
					continue
				replacement = cls._enum_value_from_rules(candidate, rules, allowed)
				if replacement is not None:
					candidate[field] = replacement
			for field, default in enum_defaults.items():
				allowed = enum_values.get(field) or []
				if allowed and not cls._is_allowed_enum(candidate.get(field), allowed):
					candidate[field] = default if cls._is_allowed_enum(default, allowed) else None
			for field, limit in truncate_fields.items():
				if candidate.get(field) is not None:
					candidate[field] = cls._truncate(str(candidate[field]), int(limit))
			if candidate != before:
				changed = True
		return changed

	@classmethod
	def _apply_field_aliases(cls, candidate: Dict[str, Any], field_aliases: Dict[str, Any], list_fields: set[str]) -> None:
		for target, aliases in field_aliases.items():
			if cls._is_present(candidate.get(target)):
				continue
			for alias in aliases or []:
				value = candidate.get(alias)
				if not cls._is_present(value):
					continue
				candidate[target] = cls._string_list(value) if target in list_fields else str(value).strip()
				break

	@staticmethod
	def _candidate_enum_values(output_schema: Dict[str, Any], collection_name: str) -> Dict[str, List[Any]]:
		properties = output_schema.get("properties") if isinstance(output_schema, dict) else {}
		collection_schema = (properties or {}).get(collection_name) or {}
		item_schema = collection_schema.get("items") if isinstance(collection_schema, dict) else {}
		item_properties = (item_schema or {}).get("properties") or {}
		return {
			field: definition.get("enum")
			for field, definition in item_properties.items()
			if isinstance(definition, dict) and isinstance(definition.get("enum"), list)
		}

	@staticmethod
	def _is_allowed_enum(value: Any, allowed: List[Any]) -> bool:
		if not allowed:
			return True
		return value in allowed

	@classmethod
	def _enum_value_from_rules(cls, candidate: Dict[str, Any], rules: Any, allowed: List[Any]) -> Any:
		if not isinstance(rules, list):
			return None
		for rule in rules:
			if not isinstance(rule, dict):
				continue
			value = rule.get("value")
			if allowed and value not in allowed:
				continue
			source_fields = rule.get("source_fields") or []
			haystack = " ".join(str(candidate.get(field) or "").lower() for field in source_fields)
			terms = [str(term or "").lower() for term in rule.get("terms") or [] if str(term or "").strip()]
			if terms and any(term in haystack for term in terms):
				return value
		return None

	@staticmethod
	def _normalize_status_alias(payload: Dict[str, Any], output_schema: Dict[str, Any]) -> bool:
		status_schema = ((output_schema.get("properties") or {}).get("status") or {})
		allowed = set(status_schema.get("enum") or [])
		if not allowed:
			return False
		current = str(payload.get("status") or "").strip()
		if not current:
			return False
		aliases = {
			"ok": "completed",
			"success": "completed",
			"succeeded": "completed",
			"done": "completed",
			"complete": "completed",
			"completed": "completed",
			"partial_success": "partial",
			"incomplete": "partial",
			"error": "failed",
			"failure": "failed",
		}
		replacement = aliases.get(current.lower())
		if replacement and replacement in allowed and replacement != current:
			payload["status"] = replacement
			return True
		return False

	@classmethod
	def _normalize_legacy_sections_from_schema(cls, payload: Dict[str, Any], output_schema: Dict[str, Any]) -> Dict[str, Any]:
		if {"status", "degradation_level", "sections"}.issubset(payload.keys()):
			return payload
		section_keys = cls._section_keys_from_schema(output_schema)
		sections = [
			cls._section_from_legacy(key, payload[key])
			for key in section_keys
			if key in payload
		]
		if not sections:
			return payload
		return {
			"status": payload.get("status") or cls._schema_property_default(output_schema, "status") or "completed",
			"degradation_level": payload.get("degradation_level") or cls._schema_property_default(output_schema, "degradation_level") or "none",
			"degraded_reason": payload.get("degraded_reason"),
			"degraded_sections": payload.get("degraded_sections") or [],
			"coverage_estimate": payload.get("coverage_estimate"),
			"sections": sections,
		}

	@staticmethod
	def _section_keys_from_schema(output_schema: Dict[str, Any]) -> List[str]:
		properties = output_schema.get("properties") if isinstance(output_schema, dict) else {}
		sections_schema = (properties or {}).get("sections") or {}
		item_schema = sections_schema.get("items") if isinstance(sections_schema, dict) else {}
		section_key_schema = ((item_schema or {}).get("properties") or {}).get("section_key") or {}
		return [str(item) for item in section_key_schema.get("enum") or [] if str(item or "").strip()]

	@staticmethod
	def _schema_property_default(output_schema: Dict[str, Any], key: str) -> Any:
		properties = output_schema.get("properties") if isinstance(output_schema, dict) else {}
		definition = (properties or {}).get(key) or {}
		return definition.get("default") if isinstance(definition, dict) else None

	@classmethod
	def _section_from_legacy(cls, section_key: str, value: Any) -> Dict[str, Any]:
		source_refs: List[str] = []
		source_document_ids: List[str] = []
		items: List[Dict[str, Any]] = []
		content_parts: List[str] = []
		if isinstance(value, dict):
			source_refs = cls._string_list(value.get("source_refs"))
			source_document_ids = cls._string_list(value.get("source_document_ids"))
			raw_content = str(value.get("content") or "").strip()
			for key, raw_item in value.items():
				if key in {"source_refs", "source_document_ids", "content", "trust_state", "confidence"}:
					continue
				label = cls._title_label(key)
				item_value = cls._string_value(raw_item)
				if not item_value:
					continue
				items.append({
					"label": cls._truncate(label, 80),
					"value": cls._truncate(item_value, 300),
					"source_refs": source_refs,
					"trust_state": "ai_extracted_needs_review" if source_refs else "cannot_determine",
				})
				content_parts.append(f"{label}: {item_value}")
			content = raw_content or "; ".join(content_parts)
		else:
			content = cls._string_value(value)
		if not content:
			content = "Could not determine sourced details for this section."
		section: Dict[str, Any] = {
			"section_key": section_key,
			"title": cls._title_label(section_key),
			"content": cls._truncate(content, 1200),
			"items": items[:8],
			"source_refs": source_refs,
			"trust_state": "ai_extracted_needs_review" if source_refs else "cannot_determine",
			"confidence": "medium" if source_refs else "cannot_determine",
		}
		if source_document_ids:
			section["source_document_ids"] = source_document_ids
		return section

	@staticmethod
	def _string_list(value: Any) -> List[str]:
		if isinstance(value, list):
			return [str(item).strip() for item in value if str(item or "").strip()]
		if value:
			return [str(value).strip()]
		return []

	@staticmethod
	def _is_present(value: Any) -> bool:
		if value is None:
			return False
		if isinstance(value, str):
			return bool(value.strip())
		if isinstance(value, (list, tuple, set, dict)):
			return bool(value)
		return True

	@classmethod
	def _string_value(cls, value: Any) -> str:
		if isinstance(value, list):
			return "; ".join(str(item).strip() for item in value if str(item or "").strip())
		if isinstance(value, dict):
			parts = []
			for key, item in value.items():
				text = cls._string_value(item)
				if text:
					parts.append(f"{cls._title_label(str(key))}: {text}")
			return "; ".join(parts)
		return str(value or "").strip()

	@staticmethod
	def _title_label(value: str) -> str:
		return str(value or "").replace("_", " ").strip().title() or "Details"

	@staticmethod
	def _truncate(value: str, limit: int) -> str:
		text = str(value or "").strip()
		if len(text) <= limit:
			return text
		return text[: max(0, limit - 3)].rstrip() + "..."

	@staticmethod
	def _enforces_output_schema(tool: Tool) -> bool:
		impl = tool.implementation or {}
		return bool(impl.get("enforce_output_schema") and tool.output_schema)

	@staticmethod
	def _effective_max_tokens(*, configured: Any, input_data: Dict[str, Any]) -> int:
		try:
			max_tokens = int(configured)
		except (TypeError, ValueError):
			max_tokens = 1000
		try:
			budget = int(input_data.get("token_budget") or 0)
		except (TypeError, ValueError):
			budget = 0
		if budget > 0:
			max_tokens = min(max_tokens, max(100, budget))
		return max(100, max_tokens)

	@staticmethod
	def _source_refs_from_context(context: Dict[str, Any], tool_slug: str) -> List[Dict[str, Any]]:
		"""Return response-safe source refs captured by input resolvers."""
		refs: List[Dict[str, Any]]=[]
		seen=set()
		for doc in context.get("resolved_documents", []) or []:
			if not isinstance(doc, dict):
				continue
			document_id=str(doc.get("document_id") or "").strip()
			filename=str(doc.get("filename") or "").strip()
			label=filename or document_id
			if not label:
				continue
			key=(document_id, label)
			if key in seen:
				continue
			seen.add(key)
			refs.append({
				"kind": "document",
				"document_id": document_id or None,
				"filename": label,
				"label": label,
				"tool": tool_slug,
			})
		return refs
