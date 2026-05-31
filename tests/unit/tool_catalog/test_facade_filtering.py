import pytest

from mcp_server.models.tool import Tool
from mcp_server.tool_catalog.facade import ToolCatalog


class FakeToolCatalogRepository:
	def __init__(self, tools):
		self._tools = list(tools)

	async def load_all_tools(self):
		return self._tools

	async def find_tool(self, tool_id, business_id=None):
		for tool in self._tools:
			if tool.tool_id == tool_id or tool.slug == tool_id:
				return tool
		return None


def _tool(
	slug: str,
	*,
	business_id: str | None = None,
	created_by: str = "system",
	vertical: str = "all",
	tier: str = "free",
	category: str = "search",
	selection_visibility: str = "auto_selectable",
	display_order: int = 100,
) -> Tool:
	return Tool(
		tool_id=f"tool_{slug}",
		name=slug,
		slug=slug,
		description=slug,
		short_description=slug,
		category=category,
		input_schema={"type": "object", "properties": {}},
		implementation={"type": "native", "handler": slug},
		business_id=business_id,
		created_by=created_by,
		vertical=vertical,
		tier=tier,
		selection_visibility=selection_visibility,
		display_order=display_order,
	)


@pytest.mark.asyncio
async def test_catalog_filters_custom_tools_by_business_domain_tier_and_visibility():
	catalog = ToolCatalog(
		repository=FakeToolCatalogRepository(
			[
				_tool("global_free", display_order=2),
				_tool("own_custom", business_id="biz-1", created_by="user-1", display_order=1),
				_tool("other_custom", business_id="biz-2", created_by="user-2"),
				_tool("legal_pro", vertical="legal", tier="pro"),
				_tool("hidden", selection_visibility="hidden"),
			]
		)
	)

	tools = await catalog.get_tools_for_business("biz-1", domain="legal", tier="free")

	assert [tool.slug for tool in tools] == ["own_custom", "global_free"]
