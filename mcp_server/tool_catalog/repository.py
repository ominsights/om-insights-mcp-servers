"""MongoDB repository for MCP tool catalog records."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, cast

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.models.tool import Tool
from mcp_server.tool_catalog.protocols import ToolAnalyticsStoreProtocol, ToolCatalogRepositoryProtocol
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.tool-catalog.repository")


class MongoToolCatalogRepository(ToolCatalogRepositoryProtocol, ToolAnalyticsStoreProtocol):
	"""Owns all direct reads and writes against `mcp-server.tools`."""

	def __init__(self, db: AsyncIOMotorDatabase):
		self._collection = db["tools"]

	async def load_all_tools(self) -> List[Tool]:
		"""Load all catalog rows so enabled/disabled variants do not poison cache shape."""
		cursor = self._collection.find({})
		tools: List[Tool] = []

		async for doc in cursor:
			try:
				tools.append(cast(Tool, Tool.from_mongo_dict(doc)))
			except Exception as exc:
				logger.error(f"Failed to parse tool {doc.get('_id')}: {exc}")

		return tools

	async def find_tool(self, tool_id: str, business_id: Optional[str] = None) -> Optional[Tool]:
		"""Find a business-owned tool first, then fall back to system tools."""
		doc = await self._find_tool_doc(tool_id=tool_id, business_id=business_id)
		if not doc:
			return None
		return cast(Tool, Tool.from_mongo_dict(doc))

	async def record_tool_execution_analytics(self, tool_id: str, success: bool, latency_ms: int) -> None:
		"""Atomically update raw counters; rates are derived on read."""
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

	async def _find_tool_doc(self, tool_id: str, business_id: Optional[str]) -> Optional[dict]:
		id_match = {"$or": [{"_id": tool_id}, {"slug": tool_id}]}
		if business_id:
			doc = await self._collection.find_one({"$and": [id_match, {"business_id": business_id}]})
			if doc:
				return doc
		doc = await self._collection.find_one({"$and": [id_match, {"created_by": "system"}]})
		if doc:
			return doc
		return await self._collection.find_one({"$and": [id_match, {"business_id": None}, {"created_by": "system"}]})
