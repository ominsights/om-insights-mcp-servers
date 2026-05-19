"""MongoDB execution-log writer for MCP tool executions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.executor.tool_execution.execution_log_sanitizer import ToolExecutionLogSanitizer
from mcp_server.models.execution import ToolExecution
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-executor.log-writer")


class ToolExecutionLogWriter:
	"""Persist sanitized execution audit records."""

	def __init__(self, db: AsyncIOMotorDatabase, sanitizer: ToolExecutionLogSanitizer | None = None):
		self._db=db
		self._sanitizer=sanitizer or ToolExecutionLogSanitizer()

	async def write(
		self,
		*,
		execution_id: str,
		tool: Tool,
		business_id: Optional[str],
		user_id: Optional[str],
		input_data: Dict[str, Any],
		result: ExecutionResult,
		query_id: Optional[str] = None,
		session_id: Optional[str] = None,
		trace_id: Optional[str] = None,
		idempotency_key: Optional[str] = None,
	) -> None:
		"""Log tool execution to MongoDB."""
		try:
			execution=ToolExecution(
				execution_id=execution_id,
				tool_id=tool.tool_id,
				tool_slug=tool.slug,
				business_id=business_id,
				user_id=user_id,
				query_id=query_id,
				session_id=session_id,
				trace_id=trace_id,
				idempotency_key=idempotency_key,
				input=self._sanitizer.sanitize_input(tool, input_data),
				output_summary=self._sanitizer.summarize_output(result.data) if result.success else None,
				output_size_bytes=len(str(result.data)) if result.data else 0,
				success=result.success,
				error_message=result.error if not result.success else None,
				error_type=None,
				latency_ms=result.latency_ms,
				tokens_used=result.tokens_used,
				implementation_type=tool.implementation_type.value,
				model_used=result.model_used,
				executed_at=datetime.now(timezone.utc),
			)

			await self._db["tool_executions"].insert_one(execution.to_mongo_dict())
		except Exception as e:
			logger.error("Failed to log execution", execution_id=execution_id, error=str(e))
