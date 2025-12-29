"""
Menu Search Tool
================

Food & Beverage domain tool for searching menu items.

Layer: domain (food_beverage)
Enabled for: All food_beverage businesses
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.adapters.data_adapter import DataAdapter


# =============================================================================
# MODELS
# =============================================================================

class MenuSearchInput(BaseModel):
    """Input for menu search"""
    business_id: str = Field(description="Business identifier (e.g., 'drunken_monkey_hyd_001')")
    category: Optional[str] = Field(default=None, description="Filter by category (coffee, food, smoothies)")
    query: Optional[str] = Field(default=None, description="Search term for menu items")
    min_price: Optional[float] = Field(default=None, description="Minimum price filter")
    max_price: Optional[float] = Field(default=None, description="Maximum price filter")
    dietary: Optional[str] = Field(default=None, description="Dietary filter (vegan, vegetarian)")


class MenuItem(BaseModel):
    """Menu item"""
    name: str
    category: str
    price: float
    description: str = ""
    dietary_info: List[str] = []
    available: bool = True
    image_url: Optional[str] = None


class MenuSearchOutput(BaseModel):
    """Output for menu search"""
    items: List[MenuItem]
    total_count: int
    business_name: str = ""


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class MenuSearchTool(BaseTool):
    """Search menu items for food & beverage businesses"""

    name = "search_menu"
    description = "Search menu items for any food & beverage business. Filter by category, price, dietary needs."

    @property
    def input_model(self):
        return MenuSearchInput

    @property
    def output_model(self):
        return MenuSearchOutput

    async def execute(
        self,
        business_id: str,
        category: Optional[str] = None,
        query: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        dietary: Optional[str] = None,
    ) -> MenuSearchOutput:
        """Search menu items with filters"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return MenuSearchOutput(items=[], total_count=0, business_name="Unknown")

        if business.domain != "food_beverage":
            return MenuSearchOutput(items=[], total_count=0, business_name=business.business_name)

        # Fetch menu data
        menu_items = await DataAdapter.get_menu(business_id)

        if not menu_items:
            return MenuSearchOutput(items=[], total_count=0, business_name=business.business_name)

        # Apply filters
        filtered = []
        for item in menu_items:
            # Category filter
            if category and item.get("category", "").lower() != category.lower():
                continue

            # Dietary filter
            if dietary:
                dietary_info = item.get("dietary_info", [])
                if isinstance(dietary_info, str):
                    dietary_info = [dietary_info]
                if dietary.lower() not in [d.lower() for d in dietary_info]:
                    continue

            # Price filters
            price = item.get("price", 0)
            if min_price is not None and price < min_price:
                continue
            if max_price is not None and price > max_price:
                continue

            # Text search
            if query:
                search_text = f"{item.get('name', '')} {item.get('description', '')}".lower()
                if query.lower() not in search_text:
                    continue

            filtered.append(MenuItem(
                name=item.get("name", ""),
                category=item.get("category", ""),
                price=float(item.get("price", 0)),
                description=item.get("description", ""),
                dietary_info=item.get("dietary_info", []),
                available=item.get("available", True),
                image_url=item.get("image_url"),
            ))

        return MenuSearchOutput(
            items=filtered,
            total_count=len(filtered),
            business_name=business.business_name,
        )


# Register metadata
register_tool_metadata(
    name="search_menu",
    description="Search menu items for any food & beverage business",
    layer=ToolLayer.DOMAIN,
    layer_path="food_beverage",
    module_path="mcp_server.tools.domains.food_beverage.menu",
    domain="food_beverage",
    tags=["menu", "food", "search", "filter"]
)
