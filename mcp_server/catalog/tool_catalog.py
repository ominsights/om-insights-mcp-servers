"""
Tool catalog facade.

Loads tool definitions from MongoDB and exposes the read/visibility operations
used by the MCP gateway and executor. Cache coordination and analytics writes
live in their own modules so this facade stays focused on catalog semantics.
"""

from typing import Any, List, Optional, cast

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.catalog.cache import ToolCatalogCacheCoordinator
from mcp_server.catalog.protocols import ToolCatalogProtocol
from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-catalog")


class ToolCatalog(ToolCatalogProtocol):
	"""Read and filter data-defined tool records from `mcp-server.tools`."""

	def __init__(self, db: AsyncIOMotorDatabase, redis_client: Optional[Any] = None, cache_ttl_seconds: int = 300):
		self._db=db
		self._cache=ToolCatalogCacheCoordinator(redis_client=redis_client, ttl_seconds=cache_ttl_seconds)
		self._collection_name="tools"

	async def get_tools_for_business(
		self,
		business_id: str,
		domain: str = "all",
		tier: str = "free",
		category: Optional[str] = None,
	) -> List[Tool]:
		"""Return enabled, visible tools for one business/domain/tier."""
		all_tools=await self.get_all_tools(enabled_only=True)

		visible_tools=[tool for tool in all_tools if self._tool_visible_to_business(tool, business_id)]
		visible_tools=[
			tool for tool in visible_tools
			if getattr(tool, "selection_visibility", "auto_selectable") != "hidden"
		]

		domain_tools=[tool for tool in visible_tools if tool.vertical == "all" or tool.vertical == domain]

		tier_hierarchy={
			"free": ["free"],
			"starter": ["free"],
			"pro": ["free", "pro"],
			"professional": ["free", "pro"],
			"enterprise": ["free", "pro", "enterprise"],
		}
		allowed_tiers=tier_hierarchy.get(tier.lower(), ["free"])
		tier_tools=[tool for tool in domain_tools if tool.tier in allowed_tiers]

		if category:
			tier_tools=[tool for tool in tier_tools if tool.category == category]

		tier_tools.sort(key=lambda tool: tool.display_order)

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
		if cached is not None and self._tool_visible_to_business(cached, business_id):
			return cached

		all_cached=self._cache.get_all()
		if all_cached:
			for tool in all_cached:
				if tool.slug == tool_id and self._tool_visible_to_business(tool, business_id):
					return tool

		doc=await self._find_tool_doc(tool_id=tool_id, business_id=business_id)
		if not doc:
			return None

		tool=cast(Tool, Tool.from_mongo_dict(doc))
		self._cache.set(tool.tool_id, tool)
		return tool

	async def get_all_tools(self, enabled_only: bool = True) -> List[Tool]:
		"""Return all tools, using process/Redis caches before MongoDB."""
		await self._cache.sync_distributed_generation()

		cached=self._cache.get_all()
		if cached is not None:
			return self._filter_enabled(cached, enabled_only)

		distributed=await self._cache.get_all_distributed()
		if distributed is not None:
			return self._filter_enabled(distributed, enabled_only)

		tools=await self._load_all_from_mongo()
		self._cache.set_all(tools)
		await self._cache.set_all_distributed(tools)
		return self._filter_enabled(tools, enabled_only)

	async def invalidate_catalog_cache(self) -> None:
		"""Invalidate catalog caches; cache mechanics live in catalog/cache.py."""
		await self._cache.invalidate_all()

	@property
	def collection(self):
		"""Return the MongoDB tool collection for catalog-domain collaborators."""
		return self._db[self._collection_name]

	async def _load_all_from_mongo(self) -> List[Tool]:
		"""Load all catalog rows so enabled/disabled variants do not poison cache shape."""
		cursor=self.collection.find({})
		tools: List[Tool]=[]

		async for doc in cursor:
			try:
				tools.append(cast(Tool, Tool.from_mongo_dict(doc)))
			except Exception as e:
				logger.error(f"Failed to parse tool {doc.get('_id')}: {e}")

		return tools

	async def _find_tool_doc(self, tool_id: str, business_id: Optional[str]) -> Optional[dict]:
		"""Find a business-owned tool first, then fall back to system tools."""
		id_match={"$or": [{"_id": tool_id}, {"slug": tool_id}]}
		if business_id:
			doc=await self.collection.find_one({"$and": [id_match, {"business_id": business_id}]})
			if doc:
				return doc
		doc=await self.collection.find_one({"$and": [id_match, {"created_by": "system"}]})
		if doc:
			return doc
		return await self.collection.find_one({"$and": [id_match, {"business_id": None}, {"created_by": "system"}]})

	@staticmethod
	def _filter_enabled(tools: List[Tool], enabled_only: bool) -> List[Tool]:
		"""Apply enabled filter without changing cache contents."""
		if not enabled_only:
			return tools
		return [tool for tool in tools if tool.enabled]

	@staticmethod
	def _tool_visible_to_business(tool: Tool, business_id: Optional[str]) -> bool:
		"""System tools are global; custom tools must match the current business."""
		owner=getattr(tool, "business_id", None)
		created_by=getattr(tool, "created_by", None)
		if created_by == "system":
			return True
		return bool(owner and business_id and owner == business_id)


_catalog_instance: Optional[ToolCatalog]=None


def init_tool_catalog(
	db: AsyncIOMotorDatabase,
	redis_client: Optional[Any] = None,
	cache_ttl_seconds: int = 300,
) -> ToolCatalog:
	"""Initialize the process tool catalog facade."""
	global _catalog_instance
	_catalog_instance=ToolCatalog(db, redis_client, cache_ttl_seconds=cache_ttl_seconds)
	return _catalog_instance


def get_tool_catalog() -> ToolCatalog:
	"""Return the process tool catalog facade."""
	if _catalog_instance is None:
		raise RuntimeError("Tool catalog not initialized. Call init_tool_catalog() first.")
	return _catalog_instance
