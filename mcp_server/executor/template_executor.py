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
import re
import time
from typing import Dict, Any, Optional, List

import jsonschema
from jsonschema import ValidationError as JsonSchemaValidationError

from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.executor.protocols import TemplateExecutorProtocol
from mcp_server.exceptions import (TemplateExecutionError, ResolverError, LLMInvocationError, InputValidationError, )
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger, log_operation

logger=StructuredLogger.get_logger("mcp-server.template-executor")


class TemplateExecutor(TemplateExecutorProtocol):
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
		default_model: str = "anthropic.claude-3-haiku-20240307-v1:0",
		default_max_tokens: int = 1000,
		default_temperature: float = 0.3,
	):
		"""
		Initialize template executor.
		
		Args:
			llm_client: LLM client for invoking models
			input_resolver_registry: Registry of input resolvers
			default_model: Default LLM model
			default_max_tokens: Default max output tokens
			default_temperature: Default sampling temperature
		"""
		self._llm_client=llm_client
		self._input_resolver_registry=input_resolver_registry or InputResolverRegistry()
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
			
			# 1. Resolve inputs FIRST (auto_document → document_id, document_id/document_ids → text)
			# Resolvers run before validation so auto-resolver can inject missing fields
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
			filled_prompt=self.fill_template(prompt_template, template_data)
			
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
				self._parse_and_validate_output(tool, response_text)
				if self._enforces_output_schema(tool)
				else None
			)
			
			# 7. Calculate latency
			latency_ms=int((time.time() - start_time) * 1000)
			
			logger.info("Template execution complete", tool_slug=tool.slug, business_id=business_id,
						latency_ms=latency_ms, tokens_used=tokens_used, model=model)
			
			# 8. Return success result with provenance from document resolvers.
			data={
				"response": response_text,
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

	def _parse_and_validate_output(self, tool: Tool, response_text: str) -> Dict[str, Any]:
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
	
	def _fill_template(self, template: str, input_data: Dict[str, Any]) -> str:
		"""
		Fill template placeholders with input data.
		
		Supports:
		- Simple placeholders: {query}
		- Nested placeholders: {user.name}
		- Default values: {limit:5}
		"""
		result=template
		placeholders=re.findall(r'\{([^}]+)\}', template)
		
		for placeholder in placeholders:
			if ':' in placeholder:
				key, default=placeholder.split(':', 1)
				value=self._get_nested_value(input_data, key, default)
			else:
				key=placeholder
				value=self._get_nested_value(input_data, key, f"[{key}]")
			
			formatted_value=self._format_value(value)
			result=result.replace(f"{{{placeholder}}}", formatted_value)
		
		return result

	def fill_template(self, template: str, input_data: Dict[str, Any]) -> str:
		"""Fill template placeholders with input data."""
		return self._fill_template(template, input_data)
	
	def _get_nested_value(self, data: Dict[str, Any], key: str, default: Any) -> Any:
		"""Get value from nested dict using dot notation."""
		if '.' not in key:
			return data.get(key, default)
		
		parts=key.split('.')
		value=data
		for part in parts:
			if isinstance(value, dict):
				value=value.get(part)
				if value is None:
					return default
			else:
				return default
		return value
	
	def _format_value(self, value: Any) -> str:
		"""Format value for template insertion."""
		if isinstance(value, list):
			if all(isinstance(item, dict) for item in value):
				return "\n".join(json.dumps(item, ensure_ascii=False, indent=2) for item in value)
			return "\n".join(f"- {item}" for item in value)
		if isinstance(value, dict):
			return json.dumps(value, indent=2)
		return str(value)
