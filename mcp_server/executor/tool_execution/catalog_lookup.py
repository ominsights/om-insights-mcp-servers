"""Tool catalog lookup for execution."""

from __future__ import annotations

from typing import Optional

from mcp_server.tool_catalog.protocols import ToolCatalogProtocol
from mcp_server.exceptions import ToolDisabledError, ToolNotFoundError
from mcp_server.models.tool import Tool


class ToolExecutionCatalogLookup:
	"""Resolve an executable tool definition from the catalog."""

	def __init__(self, catalog: ToolCatalogProtocol):
		self._catalog = catalog

	async def load_enabled_tool(self, tool_slug: str, business_id: Optional[str]) -> Tool:
		"""Return an enabled tool visible to the business, or raise a typed error."""
		tool = await self._catalog.get_tool(tool_slug, business_id=business_id)
		if not tool:
			raise ToolNotFoundError(tool_slug=tool_slug)
		if not tool.enabled:
			raise ToolDisabledError(tool_slug=tool_slug)
		return tool
