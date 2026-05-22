"""Execution recording for MCP tool runs."""

from __future__ import annotations

from typing import Any, Dict, Optional

from mcp_server.tool_catalog.analytics import ToolAnalyticsRecorder
from mcp_server.executor.tool_execution.completion_logger import ToolExecutionCompletionLogger
from mcp_server.executor.tool_execution.execution_log_writer import ToolExecutionLogWriter
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool


class ToolExecutionRecorder:
	"""Persist execution logs, analytics counters, and completion telemetry."""

	def __init__(
		self,
		*,
		log_writer: ToolExecutionLogWriter,
		analytics_recorder: ToolAnalyticsRecorder,
		completion_logger: ToolExecutionCompletionLogger,
	):
		self._log_writer = log_writer
		self._analytics_recorder = analytics_recorder
		self._completion_logger = completion_logger

	async def record(
		self,
		*,
		execution_id: str,
		tool: Tool,
		business_id: Optional[str],
		user_id: Optional[str],
		input_data: Dict[str, Any],
		result: ExecutionResult,
		query_id: Optional[str],
		session_id: Optional[str],
		trace_id: Optional[str],
		idempotency_key: Optional[str],
	) -> None:
		"""Record all side effects after a tool run."""
		await self._log_writer.write(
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
		await self._analytics_recorder.record(
			tool_id=tool.tool_id,
			success=result.success,
			latency_ms=result.latency_ms,
		)
		self._completion_logger.log(
			tool_slug=tool.slug,
			business_id=business_id,
			execution_id=execution_id,
			success=result.success,
			latency_ms=result.latency_ms,
			tokens_used=result.tokens_used,
			impl_type=tool.implementation_type.value,
		)
