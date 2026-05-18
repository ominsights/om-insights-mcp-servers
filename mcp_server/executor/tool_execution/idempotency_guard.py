"""Idempotency guard for write-like tool executions."""

from __future__ import annotations

from typing import Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-executor.idempotency")


class ToolExecutionIdempotencyGuard:
	"""Block duplicate successful write/external-write execution attempts."""

	def __init__(self, db: AsyncIOMotorDatabase):
		self._db=db

	async def is_duplicate(
		self,
		*,
		tool: Tool,
		business_id: Optional[str],
		idempotency_key: Optional[str],
	) -> bool:
		if not idempotency_key:
			return False
		if getattr(tool, "side_effect", "read") not in {"write", "external_write"}:
			return False
		try:
			existing=await self._db["tool_executions"].find_one(
				{
					"business_id": business_id,
					"tool_slug": tool.slug,
					"idempotency_key": idempotency_key,
					"success": True,
				},
				{"_id": 1},
			)
			return existing is not None
		except Exception as error:
			logger.warning(
				"Idempotency lookup failed; continuing execution",
				tool_slug=tool.slug,
				business_id=business_id,
				error=str(error),
			)
			return False
