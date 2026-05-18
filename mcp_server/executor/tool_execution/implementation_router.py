"""Route tools to the executor for their implementation type."""

from __future__ import annotations

from typing import Any, Dict, Optional

from mcp_server.executor.protocols import ToolImplementationExecutorProtocol
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool, ToolImplementationType
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-executor.router")


class ToolImplementationRouter:
	"""Route a tool to the executor matching its implementation type."""

	def __init__(self):
		self._executors: Dict[ToolImplementationType, ToolImplementationExecutorProtocol]={}

	def register_executor(self, impl_type: ToolImplementationType, executor: ToolImplementationExecutorProtocol) -> None:
		"""Register an executor for an implementation type."""
		self._executors[impl_type]=executor
		logger.info("Executor registered", impl_type=impl_type.value, executor=executor.__class__.__name__)

	async def execute(
		self,
		*,
		tool: Tool,
		business_id: Optional[str],
		user_id: Optional[str],
		input_data: Dict[str, Any],
		domain: str = "all",
		idempotency_key: Optional[str] = None,
	) -> ExecutionResult:
		"""Execute via the implementation-specific executor."""
		impl_type=tool.implementation_type
		executor=self._executors.get(impl_type)
		if not executor:
			return ExecutionResult.error_result(
				error=f"{impl_type.value} executor not configured",
				error_code="EXECUTOR_NOT_CONFIGURED",
			)

		context={
			"business_id": business_id,
			"user_id": user_id,
			"tool_slug": tool.slug,
			"tool_schema_fields": list((tool.input_schema or {}).get("properties", {}).keys()),
			"domain": domain,
			"query": input_data.get("query"),
			"idempotency_key": idempotency_key,
		}
		return await executor.execute(tool, context, input_data)
