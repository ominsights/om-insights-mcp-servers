"""Atomic tool-analytics writes for MCP tool executions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-catalog.analytics")


class ToolAnalyticsRecorder:
	"""Record execution analytics without read-modify-write races."""

	def __init__(self, collection: Any):
		self._collection=collection

	async def record(self, tool_id: str, success: bool, latency_ms: int) -> None:
		"""Atomically update raw counters; rates are derived on read."""
		try:
			await self._collection.update_one(
				{"_id": tool_id},
				{
					"$inc": {
						"analytics.total_executions": 1,
						"analytics.executions_this_month": 1,
						"analytics.total_successes": 1 if success else 0,
						"analytics.total_latency_ms": int(latency_ms or 0),
					},
					"$set": {"analytics.last_executed_at": datetime.now(timezone.utc)},
					"$unset": {"analytics.success_rate": "", "analytics.avg_latency_ms": ""},
				},
			)
		except Exception as e:
			logger.error(f"Failed to update tool analytics: {e}")
