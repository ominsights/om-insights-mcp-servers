"""
Promotions Tool
===============

Universal tool to get business promotions.
Works for all domains.

Layer: universal
Enabled for: All businesses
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

class PromotionsInput(BaseModel):
    """Input for promotions tool"""
    business_id: str = Field(description="Business identifier")


class Promotion(BaseModel):
    """Promotion item"""
    name: str
    description: str
    discount: str = ""
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    terms: Optional[str] = None


class PromotionsOutput(BaseModel):
    """Output for promotions tool"""
    promotions: List[Promotion]
    total_count: int


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class PromotionsTool(BaseTool):
    """Get current promotions and offers"""
    
    name = "get_promotions"
    description = "Get current promotions and offers for any business. Works for all domains."
    
    @property
    def input_model(self):
        return PromotionsInput
    
    @property
    def output_model(self):
        return PromotionsOutput
    
    async def execute(self, business_id: str) -> PromotionsOutput:
        """Get promotions"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return PromotionsOutput(promotions=[], total_count=0)
        
        promotions = await DataAdapter.get_promotions(business_id)
        
        promo_items = [
            Promotion(
                name=p.get("name", ""),
                description=p.get("description", ""),
                discount=p.get("discount", ""),
                valid_from=p.get("valid_from"),
                valid_until=p.get("valid_until"),
                terms=p.get("terms"),
            )
            for p in promotions
        ]
        
        return PromotionsOutput(promotions=promo_items, total_count=len(promo_items))


# Register metadata
register_tool_metadata(
    name="get_promotions",
    description="Get current promotions and offers for any business",
    layer=ToolLayer.UNIVERSAL,
    layer_path="universal",
    module_path="mcp_server.tools.universal.promotions",
    tags=["promotions", "offers", "discounts", "deals"]
)
