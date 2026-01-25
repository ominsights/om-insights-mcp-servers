"""
Pivot Tool Registry
===================

Loads tool definitions from MongoDB - "Tools as Data".

Key differences from old registry:
- Tools are stored in MongoDB, not hardcoded
- Supports 4 implementation types: NATIVE, TEMPLATE, COMPOSITE, EXTERNAL
- User-based access control (tier), not business-based
- Three-layer caching: In-memory → Redis → MongoDB

Usage:
    from mcp_server.registry.pivot import get_tool_registry
    
    registry = get_tool_registry()
    
    # Get all tools for a user
    tools = await registry.get_tools_for_user(user_id, vertical="legal", tier="pro")
    
    # Get a specific tool
    tool = await registry.get_tool("document_search")
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.models.tool import Tool, ToolImplementationType

logger = logging.getLogger(__name__)


class ToolCache:
    """In-memory cache for tool definitions."""
    
    def __init__(self, ttl_seconds: int = 300):  # 5 minutes default
        self._cache: Dict[str, Tool] = {}
        self._all_tools_cache: Optional[List[Tool]] = None
        self._cache_time: Optional[datetime] = None
        self._ttl = timedelta(seconds=ttl_seconds)
    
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
        self._cache[tool_id] = tool
        self._cache_time = datetime.utcnow()
    
    def set_all(self, tools: List[Tool]):
        """Set all tools in cache."""
        self._cache = {t.tool_id: t for t in tools}
        self._all_tools_cache = tools
        self._cache_time = datetime.utcnow()
    
    def invalidate(self):
        """Invalidate the cache."""
        self._cache = {}
        self._all_tools_cache = None
        self._cache_time = None


class PivotToolRegistry:
    """
    Tool registry that loads from MongoDB.
    
    Features:
    - Loads tool definitions from `tools` collection
    - Three-layer caching: In-memory → Redis → MongoDB
    - Filters by vertical and tier
    - Supports all 4 implementation types
    """
    
    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        redis_client: Optional[Any] = None,
        cache_ttl_seconds: int = 300
    ):
        self._db = db
        self._redis = redis_client
        self._cache = ToolCache(ttl_seconds=cache_ttl_seconds)
        self._collection_name = "tools"
    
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
        # Check in-memory cache first
        cached = self._cache.get_all()
        if cached is not None:
            if enabled_only:
                return [t for t in cached if t.enabled]
            return cached
        
        # Check Redis cache (if available)
        if self._redis:
            try:
                redis_data = await self._redis.get("tools:all")
                if redis_data:
                    # Parse and cache
                    tools = [Tool.from_mongo_dict(t) for t in redis_data]
                    self._cache.set_all(tools)
                    if enabled_only:
                        return [t for t in tools if t.enabled]
                    return tools
            except Exception as e:
                logger.warning(f"Redis cache miss: {e}")
        
        # Load from MongoDB
        query = {"enabled": True} if enabled_only else {}
        cursor = self.collection.find(query)
        tools = []
        
        async for doc in cursor:
            try:
                tool = Tool.from_mongo_dict(doc)
                tools.append(tool)
            except Exception as e:
                logger.error(f"Failed to parse tool {doc.get('_id')}: {e}")
        
        # Update caches
        self._cache.set_all(tools)
        
        if self._redis:
            try:
                await self._redis.setex(
                    "tools:all",
                    900,  # 15 minutes
                    [t.to_mongo_dict() for t in tools]
                )
            except Exception as e:
                logger.warning(f"Failed to update Redis cache: {e}")
        
        return tools

    
    async def get_tool(self, tool_id: str) -> Optional[Tool]:
        """
        Get a specific tool by ID or slug.
        
        Args:
            tool_id: Tool ID or slug
        
        Returns:
            Tool object or None
        """
        # Check in-memory cache
        cached = self._cache.get(tool_id)
        if cached is not None:
            return cached
        
        # Also check by slug in cache
        all_cached = self._cache.get_all()
        if all_cached:
            for tool in all_cached:
                if tool.slug == tool_id:
                    return tool
        
        # Load from MongoDB
        doc = await self.collection.find_one({
            "$or": [
                {"_id": tool_id},
                {"slug": tool_id}
            ]
        })
        
        if not doc:
            return None
        
        tool = Tool.from_mongo_dict(doc)
        self._cache.set(tool.tool_id, tool)
        
        return tool
    
    async def get_tools_for_user(
        self,
        user_id: str,
        vertical: str = "all",
        tier: str = "free",
        category: Optional[str] = None
    ) -> List[Tool]:
        """
        Get tools available for a user based on their vertical and tier.
        
        Args:
            user_id: User ID (for logging/analytics)
            vertical: User's vertical (legal, ca, consulting, etc.)
            tier: User's subscription tier (free, pro, enterprise)
            category: Optional category filter
        
        Returns:
            List of available tools
        """
        all_tools = await self.get_all_tools(enabled_only=True)
        
        # Filter by vertical
        vertical_tools = [
            t for t in all_tools
            if t.vertical == "all" or t.vertical == vertical
        ]
        
        # Filter by tier
        tier_hierarchy = {
            "free": ["free"],
            "pro": ["free", "pro"],
            "enterprise": ["free", "pro", "enterprise"]
        }
        allowed_tiers = tier_hierarchy.get(tier, ["free"])
        tier_tools = [t for t in vertical_tools if t.tier in allowed_tiers]
        
        # Filter by category if specified
        if category:
            tier_tools = [t for t in tier_tools if t.category == category]
        
        # Sort by display_order
        tier_tools.sort(key=lambda t: t.display_order)
        
        return tier_tools
    
    async def get_tools_by_category(
        self,
        vertical: str = "all",
        tier: str = "free"
    ) -> Dict[str, List[Tool]]:
        """
        Get tools grouped by category.
        
        Returns:
            Dict of {category: [tools]}
        """
        tools = await self.get_tools_for_user(
            user_id="system",
            vertical=vertical,
            tier=tier
        )
        
        by_category: Dict[str, List[Tool]] = {}
        for tool in tools:
            if tool.category not in by_category:
                by_category[tool.category] = []
            by_category[tool.category].append(tool)
        
        return by_category
    
    async def update_tool_analytics(
        self,
        tool_id: str,
        success: bool,
        latency_ms: int
    ):
        """
        Update tool analytics after execution.
        
        Args:
            tool_id: Tool ID
            success: Whether execution succeeded
            latency_ms: Execution latency
        """
        try:
            # Atomic update
            await self.collection.update_one(
                {"_id": tool_id},
                {
                    "$inc": {
                        "analytics.total_executions": 1,
                        "analytics.executions_this_month": 1
                    },
                    "$set": {
                        "analytics.last_executed_at": datetime.utcnow()
                    }
                }
            )
            
            # Update success rate (simplified - in production use aggregation)
            if not success:
                tool = await self.get_tool(tool_id)
                if tool:
                    total = tool.analytics.total_executions + 1
                    current_successes = int(tool.analytics.success_rate * tool.analytics.total_executions)
                    new_rate = current_successes / total if total > 0 else 1.0
                    
                    await self.collection.update_one(
                        {"_id": tool_id},
                        {"$set": {"analytics.success_rate": new_rate}}
                    )
            
            # Update average latency (exponential moving average)
            tool = await self.get_tool(tool_id)
            if tool and tool.analytics.avg_latency_ms > 0:
                alpha = 0.1  # Smoothing factor
                new_avg = alpha * latency_ms + (1 - alpha) * tool.analytics.avg_latency_ms
                await self.collection.update_one(
                    {"_id": tool_id},
                    {"$set": {"analytics.avg_latency_ms": new_avg}}
                )
            else:
                await self.collection.update_one(
                    {"_id": tool_id},
                    {"$set": {"analytics.avg_latency_ms": latency_ms}}
                )
            
            # Invalidate cache
            self._cache.invalidate()
            
        except Exception as e:
            logger.error(f"Failed to update tool analytics: {e}")
    
    def invalidate_cache(self):
        """Invalidate all caches."""
        self._cache.invalidate()
        
        if self._redis:
            try:
                asyncio.create_task(self._redis.delete("tools:all"))
            except Exception as e:
                logger.warning(f"Failed to invalidate Redis cache: {e}")


# Singleton instance
_registry_instance: Optional[PivotToolRegistry] = None


def init_tool_registry(
    db: AsyncIOMotorDatabase,
    redis_client: Optional[Any] = None
) -> PivotToolRegistry:
    """Initialize the global tool registry."""
    global _registry_instance
    _registry_instance = PivotToolRegistry(db, redis_client)
    return _registry_instance


def get_tool_registry() -> PivotToolRegistry:
    """Get the global tool registry instance."""
    if _registry_instance is None:
        raise RuntimeError("Tool registry not initialized. Call init_tool_registry() first.")
    return _registry_instance
