# mcp_server/executor/tool_executor.py
"""
Tool Executor - Main Router
===========================

Routes tool execution to the correct implementation type.
This is the orchestration layer - delegates to specialized executors.

Flow:
1. Load tool from registry
2. Route to correct executor (native, template, composite, external)
3. Log execution
4. Update analytics

Usage:
    from mcp_server.executor import get_tool_executor
    
    executor = get_tool_executor()
    result = await executor.execute(
        tool_slug="document_search",
        business_id="kumar_law_001",
        input_data={"query": "limitation period"}
    )
"""

import hashlib
import time
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.core.interfaces import ToolExecutorProtocol
from mcp_server.exceptions import (ToolExecutionError, ToolNotFoundError, ToolDisabledError, )
from mcp_server.models.execution import ToolExecution
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool, ToolImplementationType
from mcp_server.registry.tool_registry import get_tool_registry
from shared_layer.logging import StructuredLogger, log_operation, LogContext

logger=StructuredLogger.get_logger("mcp-server.tool-executor")

# Performance thresholds for alerting.
# These are intentionally generous for gpt-4.1 which takes 8-15s on complex tasks.
# Tune per tool type if needed — template tools (legal_research, draft_generator)
# are inherently slower than native tools (document_search).
SLOW_EXECUTION_WARNING_MS = 8000   # 8s — expected for gpt-4.1 template tools
SLOW_EXECUTION_ERROR_MS = 25000    # 25s — genuinely stuck or timeout approaching


class ToolExecutor:
	"""
	Main tool executor that routes to implementation-specific executors.
	
	Responsibilities:
	- Load tool definition from registry
	- Route to correct executor (native, template, composite, external)
	- Log execution to MongoDB
	- Update analytics
	
	Note: Access control (tier/domain) is handled by tool_gateway.py
	"""
	
	def __init__(self, db: AsyncIOMotorDatabase, native_executor: Optional[ToolExecutorProtocol] = None,
				 template_executor: Optional[ToolExecutorProtocol] = None,
				 composite_executor: Optional[ToolExecutorProtocol] = None,
				 external_executor: Optional[ToolExecutorProtocol] = None):
		self._db=db
		self._executors: Dict[ToolImplementationType, ToolExecutorProtocol]={}
		
		if native_executor:
			self._executors[ToolImplementationType.NATIVE]=native_executor
		if template_executor:
			self._executors[ToolImplementationType.TEMPLATE]=template_executor
		if composite_executor:
			self._executors[ToolImplementationType.COMPOSITE]=composite_executor
		if external_executor:
			self._executors[ToolImplementationType.EXTERNAL]=external_executor
	
	def register_executor(self, impl_type: ToolImplementationType, executor: ToolExecutorProtocol) -> None:
		"""Register an executor for an implementation type."""
		self._executors[impl_type]=executor
		logger.info("Executor registered", impl_type=impl_type.value, executor=executor.__class__.__name__)
	
	@log_operation(component="ToolExecutor")
	async def execute(self, tool_slug: str, business_id: Optional[str], input_data: Dict[str, Any],
					  user_id: Optional[str] = None, query_id: Optional[str] = None, session_id: Optional[str] = None,
					  **kwargs  # Accept extra kwargs for flexibility
					  ) -> ExecutionResult:
		"""
		Execute a tool.
		
		Args:
			tool_slug: Tool slug or ID
			business_id: Business executing the tool
			input_data: Tool input parameters
			user_id: Optional user ID
			query_id: Optional query ID for tracing
			session_id: Optional session ID
		
		Returns:
			ExecutionResult with success/error and data
		"""
		start_time=time.time()
		execution_id=f"exec_{uuid.uuid4().hex[:12]}"
		input_data=self._strip_null_inputs(input_data)

		# trace_id passed from tool_gateway → executor.execute(trace_id=...) via kwargs.
		# Set it in LogContext so every downstream log entry in this execution carries it,
		# enabling cross-service correlation with context-engine logs.
		trace_id=kwargs.get("trace_id")
		idempotency_key=kwargs.get("idempotency_key")

		# Set execution context for all downstream logs
		LogContext.set(business_id=business_id, session_id=session_id, execution_id=execution_id, tool_slug=tool_slug,
					   query_id=query_id, trace_id=trace_id)
		
		try:
			# 1. Get tool from registry
			registry=get_tool_registry()
			tool=await registry.get_tool(tool_slug, business_id=business_id)
			
			if not tool:
				raise ToolNotFoundError(tool_slug=tool_slug)
			
			# 2. Check if tool is enabled
			if not tool.enabled:
				raise ToolDisabledError(tool_slug=tool_slug)
			
			logger.debug("Executing tool", tool_slug=tool_slug, impl_type=tool.implementation_type.value,
						 business_id=business_id, execution_id=execution_id, input_keys=list(input_data.keys()))
			
			# 3. Route to correct executor
			result=await self._route_execution(tool=tool, business_id=business_id, user_id=user_id,
											   input_data=input_data, domain=kwargs.get("domain", "all"),
											   idempotency_key=idempotency_key)
			
			# 4. Calculate latency
			latency_ms=int((time.time() - start_time) * 1000)
			result.latency_ms=latency_ms
			
			# 5. Log execution to MongoDB
			await self._log_execution(execution_id=execution_id, tool=tool, business_id=business_id, user_id=user_id,
									  input_data=input_data, result=result, query_id=query_id, session_id=session_id,
									  trace_id=trace_id, idempotency_key=idempotency_key)
			
			# 6. Update analytics
			await registry.update_tool_analytics(tool_id=tool.tool_id, success=result.success, latency_ms=latency_ms,
												 business_id=business_id)
			
			# 7. Log completion with performance alerting
			self._log_execution_complete(tool_slug=tool_slug, business_id=business_id, execution_id=execution_id,
										 success=result.success, latency_ms=latency_ms, tokens_used=result.tokens_used,
										 impl_type=tool.implementation_type.value)
			
			return result
		
		except (ToolNotFoundError, ToolDisabledError, ToolExecutionError) as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.warning("Tool execution failed", tool_slug=tool_slug, business_id=business_id,
						   execution_id=execution_id, error=str(e),
						   error_code=getattr(e, 'error_code', 'EXECUTION_ERROR'), latency_ms=latency_ms)
			return ExecutionResult.error_result(error=str(e), error_code=getattr(e, 'error_code', 'EXECUTION_ERROR'),
												latency_ms=latency_ms)
		
		except Exception as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.error("Tool execution failed unexpectedly", tool_slug=tool_slug, business_id=business_id,
						 execution_id=execution_id, error=str(e), error_type=type(e).__name__, latency_ms=latency_ms,
						 exc_info=e)
			return ExecutionResult.error_result(error=str(e), error_code="UNEXPECTED_ERROR", latency_ms=latency_ms)
	
	def _log_execution_complete(self, tool_slug: str, business_id: Optional[str], execution_id: str, success: bool,
								latency_ms: int, tokens_used: int, impl_type: str) -> None:
		"""Log execution completion with performance alerting."""
		log_data={"tool_slug": tool_slug, "business_id": business_id, "execution_id": execution_id, "success": success,
				  "latency_ms": latency_ms, "tokens_used": tokens_used, "impl_type": impl_type}
		
		# Performance alerting
		if latency_ms >= SLOW_EXECUTION_ERROR_MS:
			logger.error("SLOW EXECUTION - Critical", alert_type="slow_execution_critical",
						 threshold_ms=SLOW_EXECUTION_ERROR_MS, **log_data)
		elif latency_ms >= SLOW_EXECUTION_WARNING_MS:
			logger.warning("SLOW EXECUTION - Warning", alert_type="slow_execution_warning",
						   threshold_ms=SLOW_EXECUTION_WARNING_MS, **log_data)
		else:
			logger.info("Tool execution complete", **log_data)
	
	async def _route_execution(self, tool: Tool, business_id: Optional[str], user_id: Optional[str],
							   input_data: Dict[str, Any], domain: str = "all",
							   idempotency_key: Optional[str] = None) -> ExecutionResult:
		"""Route execution to the correct executor based on implementation type."""
		impl_type=tool.implementation_type
		
		# Check if executor is registered
		executor=self._executors.get(impl_type)
		if not executor:
			return ExecutionResult.error_result(error=f"{impl_type.value} executor not configured",
												error_code="EXECUTOR_NOT_CONFIGURED")
		
		# Build context for executors
		context={"business_id": business_id, "user_id": user_id, "tool_slug": tool.slug,
				 "tool_schema_fields": list((tool.input_schema or {}).get("properties", {}).keys()),
				 "domain": domain, "query": input_data.get("query"),
				 "idempotency_key": idempotency_key}
		
		# Execute via protocol
		return await executor.execute(tool, context, input_data)
	
	async def _log_execution(self, execution_id: str, tool: Tool, business_id: Optional[str], user_id: Optional[str],
							 input_data: Dict[str, Any], result: ExecutionResult, query_id: Optional[str] = None,
							 session_id: Optional[str] = None, trace_id: Optional[str] = None,
							 idempotency_key: Optional[str] = None):
		"""Log tool execution to MongoDB."""
		try:
			execution=ToolExecution(execution_id=execution_id, tool_id=tool.tool_id, tool_slug=tool.slug,
									business_id=business_id, user_id=user_id, query_id=query_id, session_id=session_id,
									trace_id=trace_id, idempotency_key=idempotency_key,
									input=self._sanitize_input_for_log(tool, input_data),
									output_summary=self._summarize_output(result.data) if result.success else None,
									output_size_bytes=len(str(result.data)) if result.data else 0,
									success=result.success, error_message=result.error if not result.success else None,
									latency_ms=result.latency_ms, tokens_used=result.tokens_used,
									implementation_type=tool.implementation_type.value,
									executed_at=datetime.now(timezone.utc))
			
			await self._db["tool_executions"].insert_one(execution.to_mongo_dict())
		
		except Exception as e:
			logger.error("Failed to log execution", execution_id=execution_id, error=str(e))

	def _strip_null_inputs(self, input_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
		"""Drop None-valued arguments so optional JSON-schema fields stay truly optional."""
		if not isinstance(input_data, dict):
			return {}
		return {key: value for key, value in input_data.items() if value is not None}

	def _sanitize_input_for_log(self, tool: Tool, input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Build a safe execution log record from tool input.

		Persists structural metadata only — never raw query text, document
		content, or other user-generated free-text that may contain PII.
		"""
		sanitized: Dict[str, Any] = {}
		raw = dict(input_data or {})

		# ── Whitelist: safe scalar metadata fields ────────────────────
		_SAFE_KEYS = {
			"tool_slug", "business_id", "user_id", "session_id", "trace_id",
			"limit", "page", "response_mode", "data_type",
			"domain", "tier", "idempotency_key",
		}
		for key in _SAFE_KEYS:
			if key in raw and raw[key] is not None:
				sanitized[key] = raw[key]

		# ── Free-text fields: hash + length only ─────────────────────
		for text_key in ("query", "document_id", "user_instruction", "prompt_template", "system_prompt"):
			value = raw.get(text_key)
			if isinstance(value, str) and value:
				sanitized[f"{text_key}_hash"] = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
				sanitized[f"{text_key}_length"] = len(value)

		# ── List fields: count only ──────────────────────────────────
		for list_key in ("active_tools", "selected_tools", "tools_used", "document_filenames", "kb_entry_ids"):
			value = raw.get(list_key)
			if isinstance(value, (list, tuple)):
				sanitized[f"{list_key}_count"] = len(value)

		# ── Artifact context: structural metadata ────────────────────
		artifact_meta = raw.get("_artifact_context_meta", {}) if isinstance(raw, dict) else {}
		accepted_context = (tool.input_contract or {}).get("accepted_context", {}) or {}
		logged_artifacts = {}

		if isinstance(accepted_context, dict):
			for artifact_type, contract in accepted_context.items():
				if not isinstance(contract, dict):
					continue
				target_arg = contract.get("target_arg") or contract.get("field") or artifact_type
				payload = raw.get(target_arg)
				if payload is None:
					continue
				meta = artifact_meta.get(artifact_type, {}) if isinstance(artifact_meta, dict) else {}
				logged_artifacts[artifact_type] = {
					"target_arg": target_arg,
					"artifact_id": meta.get("artifact_id"),
					"schema_version": meta.get("schema_version"),
					"producer_tool": meta.get("producer_tool"),
					"token_estimate": meta.get("token_estimate") or self._estimate_tokens(payload),
					"truncated": bool(meta.get("truncated", False)),
					"item_count": self._item_count(payload),
				}

		if logged_artifacts:
			sanitized["_artifact_context"] = logged_artifacts

		# ── Record total input key count for debugging ───────────────
		sanitized["_input_key_count"] = len(raw)

		return sanitized

	@staticmethod
	def _estimate_tokens(value: Any) -> int:
		return max(1, len(str(value)) // 4)

	@staticmethod
	def _item_count(value: Any) -> Optional[int]:
		if isinstance(value, list):
			return len(value)
		if isinstance(value, dict):
			for key in ("chunks", "results", "items"):
				items=value.get(key)
				if isinstance(items, list):
					return len(items)
		return None
	
	def _summarize_output(self, data: Dict[str, Any], max_length: int = 200) -> str:
		"""Create a structural summary of the output without raw content."""
		if not data:
			return "No output"

		for key in ["results", "summary", "text", "analysis", "response"]:
			if key in data:
				value = data[key]
				if isinstance(value, list):
					return f"Found {len(value)} results"
				if isinstance(value, str):
					return f"{key}: {len(value)} chars"
				return f"{key}: present"

		return f"Output with {len(data.keys())} top-level keys"


# Singleton instance
_executor_instance: Optional[ToolExecutor]=None


def init_tool_executor(db: AsyncIOMotorDatabase, native_executor: Optional[ToolExecutorProtocol] = None,
					   template_executor: Optional[ToolExecutorProtocol] = None,
					   composite_executor: Optional[ToolExecutorProtocol] = None,
					   external_executor: Optional[ToolExecutorProtocol] = None) -> ToolExecutor:
	"""Initialize the global tool executor."""
	global _executor_instance
	_executor_instance=ToolExecutor(db=db, native_executor=native_executor, template_executor=template_executor,
									composite_executor=composite_executor, external_executor=external_executor)
	return _executor_instance


def get_tool_executor() -> ToolExecutor:
	"""Get the global tool executor instance."""
	if _executor_instance is None:
		raise RuntimeError("Tool executor not initialized. Call init_tool_executor() first.")
	return _executor_instance
