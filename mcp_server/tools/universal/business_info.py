"""
Business Info Tool
==================

Universal tool to get business information.
Works for all domains.

Layer: universal
Enabled for: All businesses
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.adapters.data_adapter import DataAdapter


# =============================================================================
# MODELS
# =============================================================================

class BusinessInfoInput(BaseModel):
    """Input for business info tool"""
    business_id: str = Field(description="Business identifier")


class BusinessInfoOutput(BaseModel):
    """Output for business info tool"""
    name: str
    domain: str
    subdomain: str
    location: Dict[str, Any]
    contact: Dict[str, str]
    operating_hours: Dict[str, Any]
    amenities: List[str]
    payment_methods: List[str]


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class BusinessInfoTool(BaseTool):
    """Get business information including location, hours, contact"""
    
    name = "get_business_info"
    description = "Get business information including location, hours, contact, and amenities. Works for all business domains."
    
    @property
    def input_model(self):
        return BusinessInfoInput
    
    @property
    def output_model(self):
        return BusinessInfoOutput
    
    async def execute(self, business_id: str) -> BusinessInfoOutput:
        """Get business information"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return BusinessInfoOutput(
                name="Unknown",
                domain="",
                subdomain="",
                location={},
                contact={},
                operating_hours={},
                amenities=[],
                payment_methods=[],
            )
        
        business_data = await DataAdapter.get_business_info(business_id)
        
        return BusinessInfoOutput(
            name=business.business_name,
            domain=business.domain,
            subdomain=business.subdomain,
            location=business_data.get("location", business.location) if business_data else business.location,
            contact=business_data.get("contact", business.contact) if business_data else business.contact,
            operating_hours=business_data.get("operating_hours", {}) if business_data else {},
            amenities=business_data.get("amenities", []) if business_data else [],
            payment_methods=business_data.get("payment_methods", []) if business_data else [],
        )


# Register metadata
register_tool_metadata(
    name="get_business_info",
    description="Get business information including location, hours, contact, and amenities",
    layer=ToolLayer.UNIVERSAL,
    layer_path="universal",
    module_path="mcp_server.tools.universal.business_info",
    tags=["business", "info", "location", "hours", "contact"]
)
