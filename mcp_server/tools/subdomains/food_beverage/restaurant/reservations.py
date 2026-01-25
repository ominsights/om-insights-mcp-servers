"""
Reservations Tool
=================

Restaurant subdomain tool for table reservations.

Layer: subdomain (food_beverage/restaurant)
Enabled for: Restaurants only
"""

from typing import Optional, List
from pydantic import BaseModel, Field

from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer
from mcp_server.registry.business_registry import BusinessRegistry


# =============================================================================
# MODELS
# =============================================================================

class ReservationInfoInput(BaseModel):
    """Input for reservation info tool"""
    business_id: str = Field(description="Business identifier")
    date: Optional[str] = Field(default=None, description="Date to check (YYYY-MM-DD)")
    party_size: Optional[int] = Field(default=None, description="Number of guests")


class TimeSlot(BaseModel):
    """Available time slot"""
    time: str
    available_tables: int


class ReservationInfoOutput(BaseModel):
    """Output for reservation info tool"""
    accepts_reservations: bool = False
    booking_url: Optional[str] = None
    phone: Optional[str] = None
    min_party_size: int = 1
    max_party_size: int = 20
    advance_booking_days: int = 30
    available_slots: List[TimeSlot] = []
    notes: Optional[str] = None


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class ReservationInfoTool(BaseTool):
    """Get reservation information for restaurants"""

    name = "reservations"
    description = "Get reservation availability and booking info. Available for restaurants."

    @property
    def input_model(self):
        return ReservationInfoInput

    @property
    def output_model(self):
        return ReservationInfoOutput

    async def execute(
        self,
        business_id: str,
        date: Optional[str] = None,
        party_size: Optional[int] = None
    ) -> ReservationInfoOutput:
        """Get reservation info"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return ReservationInfoOutput()

        # Get reservation config from business config
        reservation_config = business.config.get("reservations", {})
        
        if not reservation_config.get("enabled", False):
            return ReservationInfoOutput(accepts_reservations=False)

        # TODO: Integrate with actual reservation system to get available slots
        # For now, return config info
        return ReservationInfoOutput(
            accepts_reservations=True,
            booking_url=reservation_config.get("booking_url"),
            phone=business.contact.get("phone"),
            min_party_size=reservation_config.get("min_party_size", 1),
            max_party_size=reservation_config.get("max_party_size", 20),
            advance_booking_days=reservation_config.get("advance_booking_days", 30),
            available_slots=[],  # Would be populated from reservation system
            notes=reservation_config.get("notes"),
        )


# Register metadata
register_tool_metadata(
    name="reservations",
    description="Get reservation availability and booking info",
    layer=ToolLayer.SUBDOMAIN,
    layer_path="food_beverage/restaurant",
    module_path="mcp_server.tools.subdomains.food_beverage.restaurant.reservations",
    domain="food_beverage",
    subdomain="restaurant",
    tags=["reservations", "booking", "tables", "restaurant"]
)
