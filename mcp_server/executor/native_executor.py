# mcp_server/executor/native_executor.py
"""
Native Executor
===============

Production-ready NATIVE tool executor with input resolution.

NATIVE TOOLS = DOMAIN EXPERTISE AT SCALE
- Vector search (document_search)
- Domain-specific analysis handlers
- Custom algorithms

Pipeline (mirrors TemplateExecutor):
1. Validate inputs (JSON Schema) - SHARED
2. Resolve inputs (document_id → content) - SHARED
3. Get handler from registry
4. Call handler.execute()
5. Return structured result
"""

import time
from typing import Dict, Any, Optional, List

import jsonschema
from jsonschema import ValidationError as JsonSchemaValidationError

from mcp_server.exceptions import NativeExecutionError, ResolverError, InputValidationError
from mcp_server.executor.handlers.native_handler_registry import NativeHandlerRegistry
from mcp_server.executor.protocols import ToolImplementationExecutorProtocol
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger, log_operation

logger=StructuredLogger.get_logger("mcp-server.native-executor")


class NativeExecutor(ToolImplementationExecutorProtocol):
	"""
	Production-ready native executor with input resolution.
	
	Features:
	- Automatic input resolution (shared with TemplateExecutor)
	- Handler registry for plug-and-play tools
	- Structured error handling with typed exceptions
	- Execution logging with StructuredLogger
	- DI-ready (all dependencies injectable)
	"""
	
	def __init__(
		self,
		native_handler_registry: NativeHandlerRegistry,
		input_resolver_registry: Optional[InputResolverRegistry] = None,
	):
		"""
		Initialize native executor.
		
		Args:
			native_handler_registry: Registry of native tool handlers
			input_resolver_registry: Registry of input resolvers (shared)
		"""
		self._native_handler_registry=native_handler_registry
		self._input_resolver_registry=input_resolver_registry or InputResolverRegistry()
	
	@log_operation(component="NativeExecutor")
	async def execute(self, tool: Tool, context: Dict[str, Any], input_data: Dict[str, Any]) -> ExecutionResult:
		"""
		Execute a NATIVE tool.
		
		Args:
			tool: Tool definition from MongoDB
			context: Execution context (business_id, user_id)
			input_data: Input parameters from user
		
		Returns:
			ExecutionResult with handler output
		"""
		start_time=time.time()
		resolvers_applied: List[str]=[]
		business_id=context.get("business_id")
		handler_slug=None
		
		try:
			impl=tool.implementation
			
			logger.debug("Starting native execution", tool_slug=tool.slug, business_id=business_id,
						 input_keys=list(input_data.keys()))
			
			# 1. Validate inputs against JSON Schema
			self._validate_input(tool, input_data)
			
			# 2. Get handler slug from tool implementation
			handler_slug=impl.get("handler")
			if not handler_slug:
				raise NativeExecutionError(message="Native tool missing handler", tool_slug=tool.slug,
										   error_code="MISSING_HANDLER")
			
			# 3. Get handler from registry
			handler=self._native_handler_registry.get(handler_slug)
			if not handler:
				raise NativeExecutionError(message=f"Handler not found: {handler_slug}", tool_slug=tool.slug,
										   handler=handler_slug, error_code="HANDLER_NOT_FOUND")
			
			# 4. Resolve inputs (SHARED with TemplateExecutor!)
			enriched_input, resolvers_applied=await self._resolve_inputs(input_data=input_data, context=context,
																		 tool_slug=tool.slug)
			
			if resolvers_applied:
				logger.info("Input resolution complete", tool_slug=tool.slug, handler=handler_slug,
							resolvers_applied=resolvers_applied, business_id=business_id)
			
			# 5. Execute handler
			result_data=await handler.execute(context, enriched_input)
			
			# 6. Calculate latency
			latency_ms=int((time.time() - start_time) * 1000)
			
			logger.info("Native execution complete", tool_slug=tool.slug, handler=handler_slug, business_id=business_id,
						latency_ms=latency_ms)
			
			# 7. Return success result (SAME model as TemplateExecutor!)
			return ExecutionResult.success_result(data=result_data, latency_ms=latency_ms,
												  resolvers_applied=resolvers_applied)
		
		except (NativeExecutionError, ResolverError, InputValidationError):
			# Re-raise typed exceptions
			raise
		
		except Exception as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.error("Native execution failed", tool_slug=tool.slug, handler=handler_slug, business_id=business_id,
						 error=str(e), latency_ms=latency_ms, resolvers_applied=resolvers_applied)
			raise NativeExecutionError(message=f"Native execution failed: {e}", tool_slug=tool.slug,
									   handler=handler_slug, error_code="EXECUTION_FAILED",
									   details={"resolvers_applied": resolvers_applied}, cause=e)
	
	async def _resolve_inputs(self, input_data: Dict[str, Any], context: Dict[str, Any], tool_slug: str) -> tuple[
		Dict[str, Any], List[str]]:
		"""Resolve inputs using registered resolvers (shared logic)."""
		try:
			return await self._input_resolver_registry.resolve_all(input_data, context)
		except Exception as e:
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
												"validator_value": str(e.validator_value)[:100]})
