"""Timeout-aware execution runner for MCP tools."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, Optional

from mcp_server.executor.tool_execution.implementation_router import ToolImplementationRouter
from mcp_server.executor.tool_execution.timeout_policy import ToolExecutionTimeoutPolicy
from mcp_server.models.execution_result import ExecutionResult, ExecutionStatus
from mcp_server.models.tool import Tool


class ToolExecutionRunner:
	"""Run one tool through the implementation router with timeout enforcement."""

	def __init__(self, router: ToolImplementationRouter, timeout_policy: ToolExecutionTimeoutPolicy):
		self._router = router
		self._timeout_policy = timeout_policy

	async def run(
		self,
		*,
		tool: Tool,
		business_id: Optional[str],
		user_id: Optional[str],
		input_data: Dict[str, Any],
		domain: str,
		idempotency_key: Optional[str],
		start_time: float,
	) -> ExecutionResult:
		"""Execute the tool and return an error result when the timeout expires."""
		timeout_seconds = self._timeout_policy.timeout_for(tool)
		try:
			return await asyncio.wait_for(
				self._router.execute(
					tool=tool,
					business_id=business_id,
					user_id=user_id,
					input_data=input_data,
					domain=domain,
					idempotency_key=idempotency_key,
				),
				timeout=timeout_seconds,
			)
		except asyncio.TimeoutError:
			latency_ms = int((time.time() - start_time) * 1000)
			return ExecutionResult.error_result(
				error=f"Tool execution timed out after {timeout_seconds} seconds",
				error_code="TOOL_EXECUTION_TIMEOUT",
				status=ExecutionStatus.TIMEOUT,
				latency_ms=latency_ms,
			)
