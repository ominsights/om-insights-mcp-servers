"""Tool execution contracts.

Used by: Tool gateway, ToolExecutor, implementation executors, and DI wiring.
Implemented by: ToolExecutor, TemplateExecutor, NativeExecutor, and future
Composite/External executors.
"""

from typing import Any, Dict, Optional, Protocol, runtime_checkable

from mcp_server.models.execution_result import ExecutionResult


@runtime_checkable
class ToolExecutorProtocol(Protocol):
	"""Top-level tool executor facade consumed by the MCP tool gateway."""

	async def execute(
		self,
		tool_slug: str,
		business_id: Optional[str],
		input_data: Dict[str, Any],
		user_id: Optional[str] = None,
		query_id: Optional[str] = None,
		session_id: Optional[str] = None,
		**kwargs: Any,
	) -> ExecutionResult:
		"""Execute a tool by slug and return an execution result."""
		...


@runtime_checkable
class ToolImplementationExecutorProtocol(Protocol):
	"""Base protocol for implementation-specific tool executors."""

	async def execute(self, tool: Any, context: Dict[str, Any], input_data: Dict[str, Any]) -> ExecutionResult:
		"""Execute one tool and return an execution result."""
		...


@runtime_checkable
class TemplateExecutorProtocol(ToolImplementationExecutorProtocol, Protocol):
	"""Contract for data-defined LLM template tool execution."""

	def fill_template(self, template: str, input_data: Dict[str, Any]) -> str:
		"""Fill template placeholders with input data."""
		...


@runtime_checkable
class NativeExecutorProtocol(ToolImplementationExecutorProtocol, Protocol):
	"""Contract marker for Python native handler execution.

	Inherits the implementation executor `execute()` contract unchanged.
	"""
	...
