"""
Loyalty Points Tool
===================

Cafe subdomain tool for loyalty program.

Layer: subdomain (food_beverage/cafe)
Enabled for: Cafes only
"""

from typing import Optional, List
from pydantic import BaseModel, Field

from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer
from mcp_server.registry.business_registry import BusinessRegistry


# =============================================================================
# MODELS
# =============================================================================

class LoyaltyInfoInput(BaseModel):
    """Input for loyalty info tool"""
    business_id: str = Field(description="Business identifier")


class LoyaltyTier(BaseModel):
    """Loyalty tier info"""
    name: str
    points_required: int
    benefits: List[str] = []


class LoyaltyInfoOutput(BaseModel):
    """Output for loyalty info tool"""
    has_loyalty_program: bool = False
    program_name: Optional[str] = None
    points_per_purchase: Optional[int] = None
    redemption_info: Optional[str] = None
    tiers: List[LoyaltyTier] = []


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class LoyaltyInfoTool(BaseTool):
    """Get loyalty program information"""

    name = "loyalty_points"
    description = "Get loyalty program details, points system, and rewards. Available for cafes."

    @property
    def input_model(self):
        return LoyaltyInfoInput

    @property
    def output_model(self):
        return LoyaltyInfoOutput

    async def execute(self, business_id: str) -> LoyaltyInfoOutput:
        """Get loyalty program info"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return LoyaltyInfoOutput()

        # Get loyalty config from business config
        loyalty_config = business.config.get("loyalty", {})
        
        if not loyalty_config:
            return LoyaltyInfoOutput(has_loyalty_program=False)

        tiers = [
            LoyaltyTier(
                name=t.get("name", ""),
                points_required=t.get("points_required", 0),
                benefits=t.get("benefits", [])
            )
            for t in loyalty_config.get("tiers", [])
        ]

        return LoyaltyInfoOutput(
            has_loyalty_program=True,
            program_name=loyalty_config.get("program_name"),
            points_per_purchase=loyalty_config.get("points_per_purchase"),
            redemption_info=loyalty_config.get("redemption_info"),
            tiers=tiers,
        )


# Register metadata
register_tool_metadata(
    name="loyalty_points",
    description="Get loyalty program details, points system, and rewards",
    layer=ToolLayer.SUBDOMAIN,
    layer_path="food_beverage/cafe",
    module_path="mcp_server.tools.subdomains.food_beverage.cafe.loyalty",
    domain="food_beverage",
    subdomain="cafe",
    tags=["loyalty", "points", "rewards", "cafe"]
)
