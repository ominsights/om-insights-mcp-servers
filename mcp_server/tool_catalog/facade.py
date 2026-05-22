"""Tool catalog facade."""

from typing import Any, List, Optional

from mcp_server.tool_catalog.cache import ToolCatalogCacheCoordinator
from mcp_server.tool_catalog.protocols import ToolCatalogProtocol, ToolCatalogRepositoryProtocol
from mcp_server.tool_catalog.visibility import filter_enabled, tool_visible_to_business, visible_tools_for_business
from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-catalog")


class ToolCatalog(ToolCatalogProtocol):
	"""Read and filter data-defined tool records."""

	def __init__(
		self,
		repository: ToolCatalogRepositoryProtocol,
		redis_client: Optional[Any] = None,
		cache_ttl_seconds: int = 300,
	):
		self._repository=repository
		self._cache=ToolCatalogCacheCoordinator(redis_client=redis_client, ttl_seconds=cache_ttl_seconds)

	async def get_tools_for_business(
		self,
		business_id: str,
		domain: str = "all",
		tier: str = "free",
		category: Optional[str] = None,
	) -> List[Tool]:
		"""Return enabled, visible tools for one business/domain/tier."""
		all_tools=await self.get_all_tools(enabled_only=True)

		tier_tools=visible_tools_for_business(
			all_tools,
			business_id=business_id,
			domain=domain,
			tier=tier,
			category=category,
		)

		logger.debug(
			"Tools for business",
			business_id=business_id,
			domain=domain,
			tier=tier,
			found=len(tier_tools),
		)
		return tier_tools

	async def get_tool(self, tool_id: str, business_id: Optional[str] = None) -> Optional[Tool]:
		"""Return one tool by ID or slug when visible to the current business."""
		await self._cache.sync_distributed_generation()

		cached=self._cache.get(tool_id)
		if cached is not None and tool_visible_to_business(cached, business_id):
			return cached

		all_cached=self._cache.get_all()
		if all_cached:
			for tool in all_cached:
				if tool.slug == tool_id and tool_visible_to_business(tool, business_id):
					return tool

		tool=await self._repository.find_tool(tool_id=tool_id, business_id=business_id)
		if not tool:
			return None

		self._cache.set(tool.tool_id, tool)
		return tool

	async def get_all_tools(self, enabled_only: bool = True) -> List[Tool]:
		"""Return all tools, using process/Redis caches before MongoDB."""
		await self._cache.sync_distributed_generation()

		cached=self._cache.get_all()
		if cached is not None:
			return filter_enabled(cached, enabled_only)

		distributed=await self._cache.get_all_distributed()
		if distributed is not None:
			return filter_enabled(distributed, enabled_only)

		tools=await self._repository.load_all_tools()
		self._cache.set_all(tools)
		await self._cache.set_all_distributed(tools)
		return filter_enabled(tools, enabled_only)

	async def invalidate_catalog_cache(self) -> None:
		"""Invalidate catalog caches; cache mechanics live in tool_catalog/cache.py."""
		await self._cache.invalidate_all()
