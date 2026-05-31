# mcp_server/executor/tool_executor.py
"""Top-level tool execution facade.

The gateway calls this one class. The class reads top-to-bottom as the execution
flow and delegates catalog lookup, routing, recording, and timeout behavior to
responsibility-named collaborators.
"""

import time
import uuid
from typing import Dict, Any, Mapping, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.tool_catalog.protocols import ToolCatalogProtocol
from mcp_server.executor.protocols import ToolExecutorProtocol, ToolImplementationExecutorProtocol
from mcp_server.executor.tool_execution.completion_logger import ToolExecutionCompletionLogger
from mcp_server.executor.tool_execution.catalog_lookup import ToolExecutionCatalogLookup
from mcp_server.executor.tool_execution.execution_recorder import ToolExecutionRecorder
from mcp_server.executor.tool_execution.execution_runner import ToolExecutionRunner
from mcp_server.executor.tool_execution.idempotency_guard import ToolExecutionIdempotencyGuard
from mcp_server.executor.tool_execution.input_normalization import apply_schema_defaults, strip_null_inputs
from mcp_server.executor.tool_execution.execution_log_writer import ToolExecutionLogWriter
from mcp_server.executor.tool_execution.implementation_router import ToolImplementationRouter
from mcp_server.executor.tool_execution.timeout_policy import ToolExecutionTimeoutPolicy
from mcp_server.exceptions import (ToolExecutionError, ToolNotFoundError, ToolDisabledError, )
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import ToolImplementationType
from mcp_server.tool_catalog.analytics import ToolAnalyticsRecorder
from mcp_server.tool_catalog.repository import MongoToolCatalogRepository
from shared_layer.logging import StructuredLogger, log_operation, LogContext

logger=StructuredLogger.get_logger("mcp-server.tool-executor")


class ToolExecutor(ToolExecutorProtocol):
	"""
	Main tool executor that routes to implementation-specific executors.
	
	Responsibilities:
	- Load tool definition from catalog
	- Route to correct executor (native, template, composite, external)
	- Log execution to MongoDB
	- Update analytics
	
	Note: Access control (tier/domain) is handled by tool_gateway.py
	"""
	
	def __init__(self, db: AsyncIOMotorDatabase, native_executor: Optional[ToolImplementationExecutorProtocol] = None,
				 template_executor: Optional[ToolImplementationExecutorProtocol] = None,
				 composite_executor: Optional[ToolImplementationExecutorProtocol] = None,
				 external_executor: Optional[ToolImplementationExecutorProtocol] = None,
				 tool_catalog: ToolCatalogProtocol | None = None,
				 analytics_recorder: Optional[ToolAnalyticsRecorder] = None,
				 timeout_seconds_by_class: Optional[Mapping[str, float]] = None):
		self._router=ToolImplementationRouter()
		self._timeout_policy=ToolExecutionTimeoutPolicy(timeout_seconds_by_class)
		self._idempotency_guard=ToolExecutionIdempotencyGuard(db)
		if tool_catalog is None:
			raise ValueError("ToolExecutor requires an explicit tool_catalog; runtime globals are resolved by bootstrap.")
		self._catalog_lookup=ToolExecutionCatalogLookup(tool_catalog)
		self._execution_runner=ToolExecutionRunner(self._router, self._timeout_policy)
		self._recorder=ToolExecutionRecorder(
			log_writer=ToolExecutionLogWriter(db),
			analytics_recorder=analytics_recorder or ToolAnalyticsRecorder(MongoToolCatalogRepository(db)),
			completion_logger=ToolExecutionCompletionLogger(),
		)
		
		if native_executor:
			self.register_executor(ToolImplementationType.NATIVE, native_executor)
		if template_executor:
			self.register_executor(ToolImplementationType.TEMPLATE, template_executor)
		if composite_executor:
			self.register_executor(ToolImplementationType.COMPOSITE, composite_executor)
		if external_executor:
			self.register_executor(ToolImplementationType.EXTERNAL, external_executor)
	
	async def execute(self, tool_slug: str, business_id: Optional[str], input_data: Dict[str, Any],
					  user_id: Optional[str] = None, query_id: Optional[str] = None, session_id: Optional[str] = None,
					  **kwargs: Any  # Accept extra kwargs for flexibility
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
		return await self._execute(
			tool_slug=tool_slug,
			business_id=business_id,
			input_data=input_data,
			user_id=user_id,
			query_id=query_id,
			session_id=session_id,
			**kwargs,
		)

	@log_operation(component="ToolExecutor")
	async def _execute(self, tool_slug: str, business_id: Optional[str], input_data: Dict[str, Any],
					   user_id: Optional[str] = None, query_id: Optional[str] = None, session_id: Optional[str] = None,
					   **kwargs: Any
					   ) -> ExecutionResult:
		"""Execute with operation logging; public execute() remains protocol-clean for IDEs."""
		start_time=time.time()
		execution_id=f"exec_{uuid.uuid4().hex[:12]}"
		input_data=strip_null_inputs(input_data)

		# trace_id passed from tool_gateway → executor.execute(trace_id=...) via kwargs.
		# Set it in LogContext so every downstream log entry in this execution carries it,
		# enabling cross-service correlation with context-engine logs.
		trace_id=kwargs.get("trace_id")
		idempotency_key=kwargs.get("idempotency_key")

		# Set execution context for all downstream logs
		LogContext.set(business_id=business_id, session_id=session_id, execution_id=execution_id, tool_slug=tool_slug,
					   query_id=query_id, trace_id=trace_id)
		
		try:
			# 1. Load executable tool definition.
			tool=await self._catalog_lookup.load_enabled_tool(tool_slug, business_id)
			input_data=apply_schema_defaults(input_data, tool.input_schema)

			# 2. Block duplicate successful write/external-write retries.
			if await self._idempotency_guard.is_duplicate(
				tool=tool,
				business_id=business_id,
				idempotency_key=idempotency_key,
			):
				latency_ms=int((time.time() - start_time) * 1000)
				return ExecutionResult.error_result(
					error="Duplicate write/external tool execution request",
					error_code="DUPLICATE_IDEMPOTENCY_KEY",
					latency_ms=latency_ms,
				)
			
			logger.debug("Executing tool", tool_slug=tool_slug, impl_type=tool.implementation_type.value,
						 business_id=business_id, execution_id=execution_id, input_keys=list(input_data.keys()))
			
			# 3. Route to the implementation executor with timeout enforcement.
			result=await self._execution_runner.run(
				tool=tool,
				business_id=business_id,
				user_id=user_id,
				input_data=input_data,
				domain=kwargs.get("domain", "all"),
				idempotency_key=idempotency_key,
				start_time=start_time,
			)
			
			# 4. Calculate latency
			latency_ms=int((time.time() - start_time) * 1000)
			if result.latency_ms <= 0:
				result.latency_ms=latency_ms
			
			# 5. Record execution side effects.
			await self._recorder.record(
				execution_id=execution_id,
				tool=tool,
				business_id=business_id,
				user_id=user_id,
				input_data=input_data,
				result=result,
				query_id=query_id,
				session_id=session_id,
				trace_id=trace_id,
				idempotency_key=idempotency_key,
			)
			
			return result
		
		except (ToolNotFoundError, ToolDisabledError, ToolExecutionError) as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.warning("Tool execution failed", tool_slug=tool_slug, business_id=business_id,
						   execution_id=execution_id, error=str(e),
						   error_code=getattr(e, 'error_code', 'EXECUTION_ERROR'), latency_ms=latency_ms)
			return ExecutionResult.error_result(error=str(e), error_code=getattr(e, 'error_code', 'EXECUTION_ERROR'),
												latency_ms=latency_ms,
												error_details=_safe_tool_error_details(e))
		
		except Exception as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.error("Tool execution failed unexpectedly", tool_slug=tool_slug, business_id=business_id,
						 execution_id=execution_id, error=str(e), error_type=type(e).__name__, latency_ms=latency_ms,
						 exc_info=e)
			return ExecutionResult.error_result(error=str(e), error_code="UNEXPECTED_ERROR", latency_ms=latency_ms)

	def register_executor(self, impl_type: ToolImplementationType, executor: ToolImplementationExecutorProtocol) -> None:
		"""Register an executor for an implementation type."""
		self._router.register_executor(impl_type, executor)


def _safe_tool_error_details(error: Exception) -> dict[str, Any]:
	"""Return bounded caller-facing details without exposing execution inputs."""

	details = getattr(error, "details", None)
	if not isinstance(details, dict):
		return {}
	allowed_keys = {
		"field",
		"validator",
		"schema_path",
		"raw_output",
		"raw_output_truncated",
		"normalization_notes",
	}
	safe: dict[str, Any] = {}
	for key in allowed_keys:
		if key in details:
			value = details[key]
			if key == "raw_output" and isinstance(value, str):
				safe[key] = value[:4000]
				safe["raw_output_truncated"] = bool(details.get("raw_output_truncated")) or len(value) > 4000
				continue
			safe[key] = value
	return safe
