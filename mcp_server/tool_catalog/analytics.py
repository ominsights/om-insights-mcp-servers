"""Tool analytics recording facade for MCP tool executions."""

from __future__ import annotations

from mcp_server.tool_catalog.protocols import ToolAnalyticsStoreProtocol
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-catalog.analytics")


class ToolAnalyticsRecorder:
	"""Record execution analytics without exposing tool-catalog storage details."""

	def __init__(self, analytics_store: ToolAnalyticsStoreProtocol):
		self._analytics_store=analytics_store

	async def record(self, tool_id: str, success: bool, latency_ms: int) -> None:
		"""Atomically update raw counters; rates are derived on read."""
		try:
			await self._analytics_store.record_tool_execution_analytics(
				tool_id=tool_id,
				success=success,
				latency_ms=latency_ms,
			)
		except Exception as e:
			logger.error(f"Failed to update tool analytics: {e}")
