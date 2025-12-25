"""
Tools Module
============

Auto-discovers and registers all MCP tools.

Structure:
- base.py: Base tool infrastructure and registry
- universal/: Tools that work across all domains
- food_beverage/: Food & Beverage domain tools
- retail/: Retail domain tools (future)
- services/: Services domain tools (future)
- healthcare/: Healthcare domain tools (future)

Usage:
    from mcp_server.tools import get_all_tools, get_tool
    
    # Get all registered tools
    tools = get_all_tools()
    
    # Get specific tool
    tool = get_tool("search_menu")
"""

# Import base infrastructure
from mcp_server.tools.base import (
    BaseTool,
    register_tool,
    get_all_tools,
    get_tool,
)

# Import all tool modules to trigger registration
# Universal tools (work for all domains)
from mcp_server.tools.universal import (
    BusinessInfoTool,
    FAQSearchTool,
    PoliciesTools,
    PromotionsTool,
)

# Food & Beverage domain tools
from mcp_server.tools.food_beverage import (
    MenuSearchTool,
)

__all__ = [
    # Base
    "BaseTool",
    "register_tool",
    "get_all_tools",
    "get_tool",
    # Universal tools
    "BusinessInfoTool",
    "FAQSearchTool",
    "PoliciesTools",
    "PromotionsTool",
    # Food & Beverage tools
    "MenuSearchTool",
]
