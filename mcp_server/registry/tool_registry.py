"""
Tool Registry
=============

Loads tool definitions from MongoDB - "Tools as Data".

Key features:
- Tools stored in MongoDB, not hardcoded
- Supports 4 implementation types: NATIVE, TEMPLATE, COMPOSITE, EXTERNAL
- Business-based access control (domain + tier)
- Three-layer caching: In-memory → Redis → MongoDB

Usage:
    from mcp_server.registry.tool_registry import get_tool_registry
    
    registry = get_tool_registry()
    
    # Get all tools for a business
    tools = await registry.get_tools_for_business(
        business_id="kumar_law_mum_001",
        domain="legal",
        tier="pro"
    )
    
    # Get a specific tool
    tool = await registry.get_tool("document_search")
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.models.tool import Tool
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-registry")

_TOOLS_REDIS_KEY="tools:all"
_TOOLS_GENERATION_REDIS_KEY="tools:generation"


class ToolCache:
	"""In-memory cache for tool definitions."""
	
	def __init__(self, ttl_seconds: int = 300):  # 5 minutes default
		self._cache: Dict[str, Tool]={}
		self._all_tools_cache: Optional[List[Tool]]=None
		self._cache_time: Optional[datetime]=None
		self._ttl=timedelta(seconds=ttl_seconds)
	
	def is_valid(self) -> bool:
		"""Check if cache is still valid."""
		if self._cache_time is None:
			return False
		return datetime.utcnow() - self._cache_time < self._ttl
	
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
		self._cache_time=datetime.utcnow()
	
	def set_all(self, tools: List[Tool]):
		"""Set all tools in cache."""
		self._cache={t.tool_id: t for t in tools}
		self._all_tools_cache=tools
		self._cache_time=datetime.utcnow()
	
	def invalidate(self):
		"""Invalidate the cache."""
		self._cache={}
		self._all_tools_cache=None
		self._cache_time=None

	def is_warmed(self) -> bool:
		"""Return whether this process has a populated local cache."""
		return self._cache_time is not None


class ToolRegistry:
	"""
	Tool registry that loads from MongoDB.
	
	Features:
	- Loads tool definitions from `tools` collection
	- Three-layer caching: In-memory → Redis → MongoDB
	- Filters by vertical (domain) and tier
	- Supports all 4 implementation types
	- Business-based access control
	"""
	
	def __init__(self, db: AsyncIOMotorDatabase, redis_client: Optional[Any] = None, cache_ttl_seconds: int = 300):
		self._db=db
		self._redis=redis_client
		self._cache=ToolCache(ttl_seconds=cache_ttl_seconds)
		self._collection_name="tools"
		self._seen_cache_generation: Optional[str]=None
	
	@property
	def collection(self):
		"""Get the tools collection."""
		return self._db[self._collection_name]
	
	async def get_all_tools(self, enabled_only: bool = True) -> List[Tool]:
		"""
		Get all tools from the registry.
		
		Args:
			enabled_only: Only return enabled tools
		
		Returns:
			List of Tool objects
		"""
		await self._sync_distributed_cache_generation()

		# Check in-memory cache first
		cached=self._cache.get_all()
		if cached is not None:
			if enabled_only:
				return [t for t in cached if t.enabled]
			return cached
		
		# Check Redis cache (if available)
		if self._redis:
			try:
				redis_data=await self._redis.get(_TOOLS_REDIS_KEY)
				if redis_data:
					tools=[Tool.from_mongo_dict(t) for t in redis_data]
					self._cache.set_all(tools)
					if enabled_only:
						return [t for t in tools if t.enabled]
					return tools
			except Exception as e:
				logger.warning(f"Redis cache miss: {e}")
		
		# Load from MongoDB
		query={"enabled": True} if enabled_only else {}
		cursor=self.collection.find(query)
		tools=[]
		
		async for doc in cursor:
			try:
				tool=Tool.from_mongo_dict(doc)
				tools.append(tool)
			except Exception as e:
				logger.error(f"Failed to parse tool {doc.get('_id')}: {e}")
		
		# Update caches
		self._cache.set_all(tools)
		
		if self._redis:
			try:
				await self._redis.setex(_TOOLS_REDIS_KEY, 900,  # 15 minutes
										[t.to_mongo_dict() for t in tools])
			except Exception as e:
				logger.warning(f"Failed to update Redis cache: {e}")
		
		return tools
	
	async def get_tool(self, tool_id: str, business_id: Optional[str] = None) -> Optional[Tool]:
		"""
		Get a specific tool by ID or slug.
		
		Args:
			tool_id: Tool ID or slug
			business_id: Optional business scope for custom tools
		
		Returns:
			Tool object or None
		"""
		await self._sync_distributed_cache_generation()

		# Check in-memory cache
		cached=self._cache.get(tool_id)
		if cached is not None and self._tool_visible_to_business(cached, business_id):
			return cached
		
		# Also check by slug in cache
		all_cached=self._cache.get_all()
		if all_cached:
			for tool in all_cached:
				if tool.slug==tool_id and self._tool_visible_to_business(tool, business_id):
					return tool
		
		# Load from MongoDB
		id_match={"$or": [{"_id": tool_id}, {"slug": tool_id}]}
		doc=None
		if business_id:
			doc=await self.collection.find_one({"$and": [id_match, {"business_id": business_id}]})
		if not doc:
			doc=await self.collection.find_one({"$and": [id_match, {"created_by": "system"}]})
		if not doc:
			doc=await self.collection.find_one({"$and": [id_match, {"business_id": None}, {"created_by": "system"}]})
		
		if not doc:
			return None
		
		tool=Tool.from_mongo_dict(doc)
		self._cache.set(tool.tool_id, tool)
		
		return tool

	@staticmethod
	def _tool_visible_to_business(tool: Tool, business_id: Optional[str]) -> bool:
		"""System tools are global; every non-system tool must match the current business."""
		owner=getattr(tool, "business_id", None)
		created_by=getattr(tool, "created_by", None)
		if created_by=="system":
			return True
		return bool(owner and business_id and owner==business_id)
	
	async def get_tools_for_business(self, business_id: str, domain: str = "all", tier: str = "free",
									 category: Optional[str] = None) -> List[Tool]:
		"""
		Get tools available for a business based on their domain and tier.
		
		This is the primary method for filtering tools - uses business context.
		
		Args:
			business_id: Business ID (for logging/analytics)
			domain: Business domain (legal, ca, consulting) - maps to tool vertical
			tier: Business subscription tier (free, pro, enterprise)
			category: Optional category filter
		
		Returns:
			List of available tools
		"""
		all_tools=await self.get_all_tools(enabled_only=True)
		
		# Filter by tenant ownership first. System tools have no business_id;
		# custom tools are visible only to their owning business.
		visible_tools=[t for t in all_tools if self._tool_visible_to_business(t, business_id)]
		visible_tools=[t for t in visible_tools if getattr(t, "selection_visibility", "auto_selectable")!="hidden"]

		# Filter by vertical (domain)
		# Tool vertical "all" is available to all domains
		# Tool vertical "legal" is only for domain "legal"
		domain_tools=[t for t in visible_tools if t.vertical=="all" or t.vertical==domain]
		
		# Filter by tier
		tier_hierarchy={"free": ["free"], "starter": ["free"],  # Starter plan = free tier tools
						"pro": ["free", "pro"], "professional": ["free", "pro"],  # Professional plan = pro tier
						"enterprise": ["free", "pro", "enterprise"]}
		allowed_tiers=tier_hierarchy.get(tier.lower(), ["free"])
		tier_tools=[t for t in domain_tools if t.tier in allowed_tiers]
		
		# Filter by category if specified
		if category:
			tier_tools=[t for t in tier_tools if t.category==category]
		
		# Sort by display_order
		tier_tools.sort(key=lambda t: t.display_order)
		
		logger.debug(f"Tools for business {business_id}: domain={domain}, tier={tier}, "
					 f"found={len(tier_tools)} tools")
		
		return tier_tools
	
	async def get_tools_for_user(self, user_id: str, vertical: str = "all", tier: str = "free",
								 category: Optional[str] = None) -> List[Tool]:
		"""
		Get tools available for a user.
		
		DEPRECATED: Use get_tools_for_business instead.
		Kept for backward compatibility.
		
		Args:
			user_id: User ID
			vertical: User's vertical
			tier: User's subscription tier
			category: Optional category filter
		
		Returns:
			List of available tools
		"""
		logger.warning("get_tools_for_user is deprecated. Use get_tools_for_business instead.")
		return await self.get_tools_for_business(business_id=user_id,  # Use user_id as business_id for compatibility
												 domain=vertical, tier=tier, category=category)
	
	async def get_tools_by_category(self, domain: str = "all", tier: str = "free") -> Dict[str, List[Tool]]:
		"""
		Get tools grouped by category.
		
		Returns:
			Dict of {category: [tools]}
		"""
		tools=await self.get_tools_for_business(business_id="system", domain=domain, tier=tier)
		
		by_category: Dict[str, List[Tool]]={}
		for tool in tools:
			if tool.category not in by_category:
				by_category[tool.category]=[]
			by_category[tool.category].append(tool)
		
		return by_category
	
	async def get_featured_tools(self, domain: str = "all", tier: str = "free", limit: int = 6) -> List[Tool]:
		"""
		Get featured tools for display.
		
		Returns:
			List of featured tools
		"""
		tools=await self.get_tools_for_business(business_id="system", domain=domain, tier=tier)
		
		featured=[t for t in tools if t.is_featured]
		featured.sort(key=lambda t: t.display_order)
		
		return featured[:limit]
	
	async def update_tool_analytics(self, tool_id: str, success: bool, latency_ms: int,
									business_id: Optional[str] = None):
		"""
		Update tool analytics after execution.
		
		Args:
			tool_id: Tool ID
			success: Whether execution succeeded
			latency_ms: Execution latency
			business_id: Business that executed (for future per-business analytics)
		"""
		try:
			# Atomic update
			await self.collection.update_one({"_id": tool_id}, {
				"$inc": {"analytics.total_executions": 1, "analytics.executions_this_month": 1},
				"$set": {"analytics.last_executed_at": datetime.utcnow()}})
			
			# Update success rate (simplified - in production use aggregation)
			if not success:
				tool=await self.get_tool(tool_id, business_id=business_id)
				if tool:
					total=tool.analytics.total_executions + 1
					current_successes=int(tool.analytics.success_rate * tool.analytics.total_executions)
					new_rate=current_successes / total if total > 0 else 1.0
					
					await self.collection.update_one({"_id": tool_id}, {"$set": {"analytics.success_rate": new_rate}})
			
			# Update average latency (exponential moving average)
			tool=await self.get_tool(tool_id, business_id=business_id)
			if tool and tool.analytics.avg_latency_ms > 0:
				alpha=0.1  # Smoothing factor
				new_avg=alpha * latency_ms + (1 - alpha) * tool.analytics.avg_latency_ms
				await self.collection.update_one({"_id": tool_id}, {"$set": {"analytics.avg_latency_ms": new_avg}})
			else:
				await self.collection.update_one({"_id": tool_id}, {"$set": {"analytics.avg_latency_ms": latency_ms}})
			
			# NOTE: Do NOT invalidate cache here. Analytics updates change counters,
			# not tool definitions. Cache holds definitions (name, schema, prompt).
			# Invalidating on every execution makes cache hit rate ~0%.
			# Cache invalidation happens only on tool CRUD (via /internal/cache/invalidate-tools).
		
		except Exception as e:
			logger.error(f"Failed to update tool analytics: {e}")
	
	def invalidate_cache(self):
		"""Invalidate in-memory cache. Redis invalidation happens in async context."""
		self._cache.invalidate()
	
	async def invalidate_cache_async(self):
		"""Invalidate all caches including Redis."""
		self._cache.invalidate()
		
		if self._redis:
			try:
				generation=datetime.utcnow().isoformat(timespec="microseconds")
				await self._redis.delete(_TOOLS_REDIS_KEY)
				await self._redis.setex(_TOOLS_GENERATION_REDIS_KEY, 86400, generation)
				self._seen_cache_generation=generation
			except Exception as e:
				logger.warning(f"Failed to invalidate Redis cache: {e}")

	async def _sync_distributed_cache_generation(self) -> None:
		"""Invalidate this process' memory cache when another replica bumps Redis generation."""
		if not self._redis:
			return
		try:
			generation=self._normalize_redis_value(await self._redis.get(_TOOLS_GENERATION_REDIS_KEY))
			if not generation:
				return
			if self._seen_cache_generation != generation:
				if self._cache.is_warmed():
					self._cache.invalidate()
					logger.info(
						"Tool registry local cache invalidated by distributed generation",
						cache_generation=generation,
					)
				self._seen_cache_generation=generation
		except Exception as e:
			logger.warning(f"Failed to check distributed tool cache generation: {e}")

	@staticmethod
	def _normalize_redis_value(value: Any) -> Optional[str]:
		if value is None:
			return None
		if isinstance(value, bytes):
			return value.decode("utf-8", errors="replace")
		return str(value)


# Singleton instance
_registry_instance: Optional[ToolRegistry]=None


def init_tool_registry(db: AsyncIOMotorDatabase, redis_client: Optional[Any] = None) -> ToolRegistry:
	"""Initialize the global tool registry."""
	global _registry_instance
	_registry_instance=ToolRegistry(db, redis_client)
	return _registry_instance


def get_tool_registry() -> ToolRegistry:
	"""Get the global tool registry instance."""
	if _registry_instance is None:
		raise RuntimeError("Tool registry not initialized. Call init_tool_registry() first.")
	return _registry_instance
