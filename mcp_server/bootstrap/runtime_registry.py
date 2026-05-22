"""FastMCP runtime dependency registry.

FastMCP registers tool functions once and invokes them later through closures.
This registry is the single process-local place where those closures resolve
current runtime dependencies.
"""

from __future__ import annotations

from typing import Any

from mcp_server.bootstrap.state import runtime_state
from mcp_server.tool_catalog.protocols import ToolCatalogProtocol
from mcp_server.executor.protocols import ToolExecutorProtocol


def set_tool_catalog(catalog: ToolCatalogProtocol) -> None:
	"""Register the process tool catalog facade."""
	runtime_state.tool_catalog = catalog


def get_tool_catalog() -> ToolCatalogProtocol:
	"""Return the process tool catalog facade."""
	if runtime_state.tool_catalog is None:
		raise RuntimeError("Tool catalog not initialized. Startup must register it before serving MCP requests.")
	return runtime_state.tool_catalog


def set_tool_executor(executor: ToolExecutorProtocol) -> None:
	"""Register the process tool execution facade."""
	runtime_state.tool_executor = executor


def get_tool_executor() -> ToolExecutorProtocol:
	"""Return the process tool execution facade."""
	if runtime_state.tool_executor is None:
		raise RuntimeError("Tool executor not initialized. Startup must register it before serving MCP requests.")
	return runtime_state.tool_executor


def clear_runtime_services() -> None:
	"""Clear service handles for tests or process shutdown."""
	runtime_state.tool_catalog = None
	runtime_state.tool_executor = None


def get_runtime_dependency(name: str) -> Any:
	"""Return a named runtime dependency for diagnostics/tests."""
	return getattr(runtime_state, name)
