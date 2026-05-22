"""Tool-catalog cache primitives and Redis generation coordination."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, cast

from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-catalog.cache")

TOOLS_REDIS_KEY="tools:all"
TOOLS_GENERATION_REDIS_KEY="tools:generation"


class ToolCatalogMemoryCache:
	"""Process-local cache for tool definitions."""

	def __init__(self, ttl_seconds: int = 300):
		self._cache: Dict[str, Tool]={}
		self._all_tools_cache: Optional[List[Tool]]=None
		self._cache_time: Optional[datetime]=None
		self._ttl=timedelta(seconds=ttl_seconds)

	def is_valid(self) -> bool:
		"""Check if cache is still valid."""
		if self._cache_time is None:
			return False
		return datetime.now(timezone.utc) - self._cache_time < self._ttl

	def get(self, tool_id: str) -> Optional[Tool]:
		"""Get a tool from cache."""
		if not self.is_valid():
			return None
		return self._cache.get(tool_id)

	def get_all(self) -> Optional[List[Tool]]:
		"""Get all tools from cache."""
		if not self.is_valid():
			return None
		return self._all_tools_cache

	def set(self, tool_id: str, tool: Tool):
		"""Set a tool in cache."""
		self._cache[tool_id]=tool
		self._cache_time=datetime.now(timezone.utc)

	def set_all(self, tools: List[Tool]):
		"""Set all tools in cache."""
		self._cache={t.tool_id: t for t in tools}
		self._all_tools_cache=tools
		self._cache_time=datetime.now(timezone.utc)

	def invalidate(self):
		"""Invalidate the cache."""
		self._cache={}
		self._all_tools_cache=None
		self._cache_time=None

	def is_warmed(self) -> bool:
		"""Return whether this process has a populated local cache."""
		return self._cache_time is not None


class ToolCatalogCacheCoordinator:
	"""Coordinate process-local and optional Redis cache for tool definitions."""

	def __init__(self, redis_client: Optional[Any] = None, ttl_seconds: int = 300):
		self._redis=redis_client
		self._local=ToolCatalogMemoryCache(ttl_seconds=ttl_seconds)
		self._seen_cache_generation: Optional[str]=None

	def get(self, tool_id: str) -> Optional[Tool]:
		"""Return a tool from the process cache."""
		return self._local.get(tool_id)

	def get_all(self) -> Optional[List[Tool]]:
		"""Return all tools from the process cache."""
		return self._local.get_all()

	def set(self, tool_id: str, tool: Tool) -> None:
		"""Store one tool in the process cache."""
		self._local.set(tool_id, tool)

	def set_all(self, tools: List[Tool]) -> None:
		"""Store all tools in the process cache."""
		self._local.set_all(tools)

	def invalidate_local(self) -> None:
		"""Invalidate this process cache only."""
		self._local.invalidate()

	async def sync_distributed_generation(self) -> None:
		"""Invalidate local cache when another replica bumps Redis generation."""
		if not self._redis:
			return
		try:
			generation=_normalize_redis_value(await self._redis.get(TOOLS_GENERATION_REDIS_KEY))
			if not generation:
				return
			if self._seen_cache_generation != generation:
				if self._local.is_warmed():
					self._local.invalidate()
					logger.info(
						"Tool catalog local cache invalidated by distributed generation",
						cache_generation=generation,
					)
				self._seen_cache_generation=generation
		except Exception as e:
			logger.warning(f"Failed to check distributed tool cache generation: {e}")

	async def get_all_distributed(self) -> Optional[List[Tool]]:
		"""Return Redis-cached tools when available."""
		if not self._redis:
			return None
		try:
			redis_data=await self._redis.get(TOOLS_REDIS_KEY)
			if not redis_data:
				return None
			payload=json.loads(_normalize_redis_value(redis_data) or "[]")
			tools=[cast(Tool, Tool.from_mongo_dict(t)) for t in payload]
			self.set_all(tools)
			return tools
		except Exception as e:
			logger.warning(f"Redis cache miss: {e}")
			return None

	async def set_all_distributed(self, tools: List[Tool]) -> None:
		"""Best-effort Redis write for all tool definitions."""
		if not self._redis:
			return
		try:
			await self._redis.setex(
				TOOLS_REDIS_KEY,
				900,
				json.dumps([t.to_mongo_dict() for t in tools], default=str),
			)
		except Exception as e:
			logger.warning(f"Failed to update Redis cache: {e}")

	async def invalidate_all(self) -> None:
		"""Invalidate local cache and bump Redis generation for all replicas."""
		self._local.invalidate()
		if not self._redis:
			return
		try:
			generation=datetime.now(timezone.utc).isoformat(timespec="microseconds")
			await self._redis.delete(TOOLS_REDIS_KEY)
			await self._redis.setex(TOOLS_GENERATION_REDIS_KEY, 86400, generation)
			self._seen_cache_generation=generation
		except Exception as e:
			logger.warning(f"Failed to invalidate Redis cache: {e}")

	@property
	def seen_cache_generation(self) -> Optional[str]:
		"""Return last observed Redis generation for tests and diagnostics."""
		return self._seen_cache_generation


def _normalize_redis_value(value: Any) -> Optional[str]:
	if value is None:
		return None
	if isinstance(value, bytes):
		return value.decode("utf-8", errors="replace")
	return str(value)
