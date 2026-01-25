"""
WiFi Info Tool
==============

Cafe subdomain tool for WiFi information.

Layer: subdomain (food_beverage/cafe)
Enabled for: Cafes only
"""

from typing import Optional
from pydantic import BaseModel, Field

from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.adapters.data_adapter import DataAdapter


# =============================================================================
# MODELS
# =============================================================================

class WifiInfoInput(BaseModel):
    """Input for WiFi info tool"""
    business_id: str = Field(description="Business identifier")


class WifiInfoOutput(BaseModel):
    """Output for WiFi info tool"""
    has_wifi: bool = False
    is_free: bool = True
    network_name: Optional[str] = None
    password: Optional[str] = None
    speed: Optional[str] = None
    notes: Optional[str] = None


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class WifiInfoTool(BaseTool):
    """Get WiFi information for cafes"""

    name = "wifi_info"
    description = "Get WiFi network name, password, and details. Available for cafes."

    @property
    def input_model(self):
        return WifiInfoInput

    @property
    def output_model(self):
        return WifiInfoOutput

    async def execute(self, business_id: str) -> WifiInfoOutput:
        """Get WiFi info"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return WifiInfoOutput()

        # Get business data which may contain WiFi info
        business_data = await DataAdapter.get_business_info(business_id)
        
        if not business_data:
            return WifiInfoOutput()

        # Extract WiFi info from amenities or dedicated field
        wifi_data = business_data.get("wifi", {})
        amenities = business_data.get("amenities", [])
        
        has_wifi = bool(wifi_data) or "wifi" in [a.lower() for a in amenities] or "free wifi" in [a.lower() for a in amenities]

        return WifiInfoOutput(
            has_wifi=has_wifi,
            is_free=wifi_data.get("is_free", True),
            network_name=wifi_data.get("network_name"),
            password=wifi_data.get("password"),
            speed=wifi_data.get("speed"),
            notes=wifi_data.get("notes"),
        )


# Register metadata
register_tool_metadata(
    name="wifi_info",
    description="Get WiFi network name, password, and details",
    layer=ToolLayer.SUBDOMAIN,
    layer_path="food_beverage/cafe",
    module_path="mcp_server.tools.subdomains.food_beverage.cafe.wifi_info",
    domain="food_beverage",
    subdomain="cafe",
    tags=["wifi", "internet", "network", "cafe"]
)
