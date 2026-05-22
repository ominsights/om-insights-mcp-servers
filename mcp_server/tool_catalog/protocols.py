"""Tool catalog contracts.

Used by: tool gateway, ToolExecutor, bootstrap wiring, and tool-catalog tests.
Implemented by: ToolCatalog plus MongoToolCatalogRepository.
"""

from typing import List, Optional, Protocol, runtime_checkable

from mcp_server.models.tool import Tool


@runtime_checkable
class ToolCatalogProtocol(Protocol):
	"""Read/filter facade for data-defined tools."""

	async def get_tools_for_business(
		self,
		business_id: str,
		domain: str = "all",
		tier: str = "free",
		category: Optional[str] = None,
	) -> List[Tool]:
		"""Return enabled, visible tools for one business/domain/tier."""
		...

	async def get_tool(self, tool_id: str, business_id: Optional[str] = None) -> Optional[Tool]:
		"""Return one tool by ID or slug when visible to the current business."""
		...

	async def get_all_tools(self, enabled_only: bool = True) -> List[Tool]:
		"""Return all tools from catalog storage/cache."""
		...

	async def invalidate_catalog_cache(self) -> None:
		"""Invalidate all catalog cache layers."""
		...


@runtime_checkable
class ToolCatalogRepositoryProtocol(Protocol):
	"""Storage contract for tool catalog definitions."""

	async def load_all_tools(self) -> List[Tool]:
		"""Load all tool definitions from durable storage."""
		...

	async def find_tool(self, tool_id: str, business_id: Optional[str] = None) -> Optional[Tool]:
		"""Find one business-owned or system tool by id or slug."""
		...


@runtime_checkable
class ToolAnalyticsStoreProtocol(Protocol):
	"""Storage contract for atomic tool analytics counter writes."""

	async def record_tool_execution_analytics(self, tool_id: str, success: bool, latency_ms: int) -> None:
		"""Atomically update raw execution counters for one tool."""
		...
