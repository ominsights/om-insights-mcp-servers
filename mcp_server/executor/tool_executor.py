# mcp_server/executor/tool_executor.py
"""
Tool Executor - Main Router
===========================

Routes tool execution to the correct implementation type.
This is the orchestration layer - delegates to specialized executors.

Flow:
1. Load tool from catalog
2. Route to correct executor (native, template, composite, external)
3. Log execution
4. Update analytics

Usage:
    from mcp_server.executor.tool_executor import get_tool_executor
    
    executor = get_tool_executor()
    result = await executor.execute(
        tool_slug="document_search",
        business_id="kumar_law_001",
        input_data={"query": "limitation period"}
    )
"""

import asyncio
import time
import uuid
from typing import Dict, Any, Mapping, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.catalog.protocols import ToolCatalogProtocol
from mcp_server.executor.protocols import ToolExecutorProtocol, ToolImplementationExecutorProtocol
from mcp_server.executor.tool_execution.completion_logger import ToolExecutionCompletionLogger
from mcp_server.executor.tool_execution.idempotency_guard import ToolExecutionIdempotencyGuard
from mcp_server.executor.tool_execution.input_normalization import strip_null_inputs
from mcp_server.executor.tool_execution.execution_log_writer import ToolExecutionLogWriter
from mcp_server.executor.tool_execution.implementation_router import ToolImplementationRouter
from mcp_server.executor.tool_execution.timeout_policy import ToolExecutionTimeoutPolicy
from mcp_server.exceptions import (ToolExecutionError, ToolNotFoundError, ToolDisabledError, )
from mcp_server.models.execution_result import ExecutionResult, ExecutionStatus
from mcp_server.models.tool import ToolImplementationType
from mcp_server.catalog.analytics import ToolAnalyticsRecorder
from mcp_server.catalog.tool_catalog import get_tool_catalog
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
				 tool_catalog: Optional[ToolCatalogProtocol] = None,
				 analytics_recorder: Optional[ToolAnalyticsRecorder] = None,
				 timeout_seconds_by_class: Optional[Mapping[str, float]] = None):
		self._router=ToolImplementationRouter()
		self._timeout_policy=ToolExecutionTimeoutPolicy(timeout_seconds_by_class)
		self._idempotency_guard=ToolExecutionIdempotencyGuard(db)
		self._log_writer=ToolExecutionLogWriter(db)
		self._completion_logger=ToolExecutionCompletionLogger()
		self._tool_catalog=tool_catalog
		self._analytics_recorder=analytics_recorder or ToolAnalyticsRecorder(db["tools"])
		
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
			# 1. Get tool from catalog
			catalog=self._tool_catalog or get_tool_catalog()
			tool=await catalog.get_tool(tool_slug, business_id=business_id)
			
			if not tool:
				raise ToolNotFoundError(tool_slug=tool_slug)
			
			# 2. Check if tool is enabled
			if not tool.enabled:
				raise ToolDisabledError(tool_slug=tool_slug)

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
			
			# 3. Route to correct executor
			try:
				result=await asyncio.wait_for(
					self._router.execute(tool=tool, business_id=business_id, user_id=user_id,
										 input_data=input_data, domain=kwargs.get("domain", "all"),
										 idempotency_key=idempotency_key),
					timeout=self._timeout_policy.timeout_for(tool),
				)
			except asyncio.TimeoutError:
				latency_ms=int((time.time() - start_time) * 1000)
				result=ExecutionResult.error_result(
					error=f"Tool execution timed out after {self._timeout_policy.timeout_for(tool)} seconds",
					error_code="TOOL_EXECUTION_TIMEOUT",
					status=ExecutionStatus.TIMEOUT,
					latency_ms=latency_ms,
				)
				await self._log_writer.write(execution_id=execution_id, tool=tool, business_id=business_id,
											 user_id=user_id, input_data=input_data, result=result, query_id=query_id,
											 session_id=session_id, trace_id=trace_id, idempotency_key=idempotency_key)
				await self._analytics_recorder.record(tool_id=tool.tool_id, success=False, latency_ms=latency_ms)
				self._completion_logger.log(tool_slug=tool_slug, business_id=business_id, execution_id=execution_id,
											success=False, latency_ms=latency_ms, tokens_used=0,
											impl_type=tool.implementation_type.value)
				return result
			
			# 4. Calculate latency
			latency_ms=int((time.time() - start_time) * 1000)
			result.latency_ms=latency_ms
			
			# 5. Log execution to MongoDB
			await self._log_writer.write(execution_id=execution_id, tool=tool, business_id=business_id, user_id=user_id,
										 input_data=input_data, result=result, query_id=query_id, session_id=session_id,
										 trace_id=trace_id, idempotency_key=idempotency_key)
			
			# 6. Update analytics
			await self._analytics_recorder.record(tool_id=tool.tool_id, success=result.success, latency_ms=latency_ms)
			
			# 7. Log completion with performance alerting
			self._completion_logger.log(tool_slug=tool_slug, business_id=business_id, execution_id=execution_id,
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

	def register_executor(self, impl_type: ToolImplementationType, executor: ToolImplementationExecutorProtocol) -> None:
		"""Register an executor for an implementation type."""
		self._router.register_executor(impl_type, executor)

# Singleton instance
_executor_instance: Optional[ToolExecutor]=None


def init_tool_executor(db: AsyncIOMotorDatabase, native_executor: Optional[ToolImplementationExecutorProtocol] = None,
					   template_executor: Optional[ToolImplementationExecutorProtocol] = None,
					   composite_executor: Optional[ToolImplementationExecutorProtocol] = None,
					   external_executor: Optional[ToolImplementationExecutorProtocol] = None,
					   tool_catalog: Optional[ToolCatalogProtocol] = None,
					   analytics_recorder: Optional[ToolAnalyticsRecorder] = None,
					   timeout_seconds_by_class: Optional[Mapping[str, float]] = None) -> ToolExecutorProtocol:
	"""Initialize the global tool executor."""
	global _executor_instance
	_executor_instance=ToolExecutor(db=db, native_executor=native_executor, template_executor=template_executor,
									composite_executor=composite_executor, external_executor=external_executor,
									tool_catalog=tool_catalog,
									analytics_recorder=analytics_recorder,
									timeout_seconds_by_class=timeout_seconds_by_class)
	return _executor_instance


def get_tool_executor() -> ToolExecutorProtocol:
	"""Get the global tool executor instance."""
	if _executor_instance is None:
		raise RuntimeError("Tool executor not initialized. Call init_tool_executor() first.")
	return _executor_instance
