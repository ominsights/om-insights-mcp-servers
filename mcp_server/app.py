"""
Context Engine MCP Server
=========================

Native MCP server using the official MCP Python SDK.
Exposes domain tools via MCP protocol for LLM integration.

Architecture:
- registry/: Domain and business configuration
- adapters/: Data source adapters (MongoDB, API, File)
- tools/: Modular tool definitions organized by domain
- This file: MCP protocol exposure layer

Run:
    python -m mcp_server.app [--transport sse|streamable-http|stdio]
"""

from contextlib import asynccontextmanager
from typing import Optional

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from mcp_server.infrastructure.database import MongoDB
from mcp_server.tools import get_all_tools


# =============================================================================
# SERVER LIFESPAN
# =============================================================================

@asynccontextmanager
async def server_lifespan(server: FastMCP):
    """Manage server startup and shutdown"""
    print("🚀 MCP Server Starting...")
    db = MongoDB.get_db()
    print("✅ Database connected")
    try:
        yield {"db": db}
    finally:
        print("👋 MCP Server Shutting Down...")
        MongoDB.close()


# =============================================================================
# CREATE MCP SERVER
# =============================================================================

mcp = FastMCP(
    name="Context Engine MCP Server",
    version="3.0.0",
    lifespan=server_lifespan,
    json_response=True,
)


# =============================================================================
# MCP TOOLS - Explicit Registration
# =============================================================================
# While we have a tool registry pattern for organization,
# MCP's decorator pattern requires explicit function definitions.
# This provides the best of both worlds: organized code + MCP compatibility.

from mcp_server.tools.universal.business_info import BusinessInfoTool
from mcp_server.tools.universal.faqs import FAQSearchTool
from mcp_server.tools.universal.policies import PoliciesTools
from mcp_server.tools.universal.promotions import PromotionsTool
from mcp_server.tools.food_beverage.menu import MenuSearchTool

# Instantiate tools
_business_info_tool = BusinessInfoTool()
_faq_tool = FAQSearchTool()
_policies_tool = PoliciesTools()
_promotions_tool = PromotionsTool()
_menu_tool = MenuSearchTool()


@mcp.tool()
async def get_business_info(
    business_id: str = Field(description="Business identifier"),
):
    """Get business information including location, hours, contact, and amenities. Works for all business domains."""
    return await _business_info_tool.execute(business_id=business_id)


@mcp.tool()
async def search_faqs(
    business_id: str = Field(description="Business identifier"),
    query: Optional[str] = Field(default=None, description="Search term for FAQs"),
):
    """Search frequently asked questions for any business. Works for all domains."""
    return await _faq_tool.execute(business_id=business_id, query=query)


@mcp.tool()
async def get_policies(
    business_id: str = Field(description="Business identifier"),
    policy_type: Optional[str] = Field(default=None, description="Policy type (refund_policy, cancellation_policy, etc.)"),
):
    """Get business policies (refund, cancellation, delivery, hygiene, etc.). Works for all domains."""
    return await _policies_tool.execute(business_id=business_id, policy_type=policy_type)


@mcp.tool()
async def get_promotions(
    business_id: str = Field(description="Business identifier"),
):
    """Get current promotions and offers for any business. Works for all domains."""
    return await _promotions_tool.execute(business_id=business_id)


@mcp.tool()
async def search_menu(
    business_id: str = Field(description="Business identifier (e.g., 'drunken_monkey_hyd_001')"),
    category: Optional[str] = Field(default=None, description="Filter by category (coffee, food, smoothies)"),
    query: Optional[str] = Field(default=None, description="Search term for menu items"),
    min_price: Optional[float] = Field(default=None, description="Minimum price filter"),
    max_price: Optional[float] = Field(default=None, description="Maximum price filter"),
    dietary: Optional[str] = Field(default=None, description="Dietary filter (vegan, vegetarian)"),
):
    """Search menu items for any food & beverage business. Works for restaurants, cafes, bars, food trucks, cloud kitchens."""
    return await _menu_tool.execute(
        business_id=business_id,
        category=category,
        query=query,
        min_price=min_price,
        max_price=max_price,
        dietary=dietary,
    )


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def main():
    """Run the MCP server"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Context Engine MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="sse",
        help="Transport type (default: sse)"
    )
    
    args = parser.parse_args()
    
    tools = get_all_tools()
    print(f"✅ Registered {len(tools)} tools: {', '.join(tools.keys())}")
    
    print(f"\n{'='*60}")
    print(f"  Context Engine MCP Server v3.0.0")
    print(f"  Transport: {args.transport}")
    if args.transport == "sse":
        print(f"  MCP URL: http://localhost:8000/sse")
    elif args.transport == "streamable-http":
        print(f"  MCP URL: http://localhost:8000/mcp")
    print(f"{'='*60}\n")
    
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
