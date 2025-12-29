"""
Tools Module
============

Auto-discovers and registers all MCP tools organized by layer.

Structure:
    tools/
    ├── base.py           # BaseTool class + registration
    ├── registry.py       # Tool metadata registry
    ├── mcp_wrappers.py   # MCP @tool decorators
    │
    ├── universal/        # Layer 1: All businesses
    │   ├── business_info.py
    │   ├── faqs.py
    │   ├── policies.py
    │   └── promotions.py
    │
    ├── domains/          # Layer 2: Domain-specific
    │   └── food_beverage/
    │       └── menu.py
    │
    ├── subdomains/       # Layer 3: Subdomain-specific
    │   └── food_beverage/
    │       ├── cafe/
    │       │   ├── wifi_info.py
    │       │   └── loyalty.py
    │       └── restaurant/
    │           └── reservations.py
    │
    └── custom/           # Layer 4: Business-specific
        └── README.md

Usage:
    # Import to trigger registration
    import mcp_server.tools
    
    # Get registered tools
    from mcp_server.tools import get_all_tools, get_tool
    tools = get_all_tools()
    
    # Get tools by layer
    from mcp_server.tools.registry import get_tools_by_layer, print_tool_tree
    universal = get_tools_by_layer("universal")
    print_tool_tree()
"""

# Import base infrastructure
from mcp_server.tools.base import (BaseTool, register_tool, get_all_tools, get_tool, get_tool_names,
                                   register_tools_with_mcp, )

# Import registry
from mcp_server.tools.registry import (ToolMetadata, ToolLayer, get_tool_metadata, get_tools_by_layer,
                                       get_layer_summary, print_tool_tree, )

# =============================================================================
# AUTO-IMPORT ALL TOOLS BY LAYER
# =============================================================================

# Layer 1: Universal tools (all businesses)
from mcp_server.tools.universal import business_info  # noqa: F401
from mcp_server.tools.universal import faqs  # noqa: F401
from mcp_server.tools.universal import policies  # noqa: F401
from mcp_server.tools.universal import promotions  # noqa: F401

# Layer 2: Domain tools
from mcp_server.tools.domains import food_beverage  # noqa: F401
# from mcp_server.tools.domains import retail  # noqa: F401 (future)
# from mcp_server.tools.domains import healthcare  # noqa: F401 (future)

# Layer 3: Subdomain tools
from mcp_server.tools.subdomains import food_beverage as fb_subdomains  # noqa: F401

# from mcp_server.tools.subdomains import retail as retail_subdomains  # noqa: F401 (future)

# Layer 4: Custom tools (loaded dynamically based on business config)
# from mcp_server.tools.custom import ...  # noqa: F401


__all__ = [# Base
    "BaseTool", "register_tool", "get_all_tools", "get_tool", "get_tool_names", "register_tools_with_mcp", # Registry
    "ToolMetadata", "ToolLayer", "get_tool_metadata", "get_tools_by_layer", "get_layer_summary", "print_tool_tree", ]
