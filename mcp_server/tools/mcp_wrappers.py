"""
MCP Tool Registration
=====================

Dynamically registers all BaseTool instances with MCP server.
NO DUPLICATION - tools are defined once in their respective modules,
and this file auto-generates MCP wrappers from them.

How it works:
1. BaseTool classes define: name, description, input_model, execute()
2. This module reads all registered tools from the registry
3. For each tool, it dynamically creates an MCP-compatible wrapper
4. The wrapper handles access control and delegates to tool.execute()

Usage:
    from mcp_server.tools.mcp_wrappers import register_all_mcp_tools
    
    mcp = create_mcp_server()
    count = register_all_mcp_tools(mcp)
"""

import inspect
from typing import Any, Dict, get_type_hints, get_origin, get_args, Union
from functools import wraps

from mcp_server.tools import get_all_tools
from mcp_server.tools.base import BaseTool
from mcp_server.middleware.access_control import check_tool_access
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.registry.tool_registry import ToolRegistry
import inspect
from pydantic import Field


def _create_mcp_wrapper(tool: BaseTool):
    """
    Create an MCP-compatible async wrapper for a BaseTool.
    
    The wrapper:
    1. Extracts parameters from the tool's input_model
    2. Performs access control check
    3. Delegates to tool.execute()
    """

    async def wrapper(**kwargs):
        # Access control check
        business_id = kwargs.get("business_id")
        if business_id and tool.requires_business_id:
            is_allowed, error = await check_tool_access(business_id, tool.name)
            if not is_allowed:
                return {"error": error}

        # Execute the tool
        try:
            result = await tool.execute(**kwargs)
            # Convert Pydantic model to dict if needed
            if hasattr(result, "model_dump"):
                return result.model_dump()
            elif hasattr(result, "dict"):
                return result.dict()
            return result
        except Exception as e:
            return {"error": str(e)}

    # Set function metadata for MCP
    wrapper.__name__ = tool.name
    wrapper.__doc__ = tool.description

    # Build annotations from input_model
    annotations = {"return": dict}
    input_model = tool.input_model

    for field_name, field_info in input_model.model_fields.items():
        annotations[field_name] = field_info.annotation

    wrapper.__annotations__ = annotations

    params = []
    for field_name, field_info in input_model.model_fields.items():
        # Determine default value
        if field_info.default is not None:
            default = field_info.default
        elif not field_info.is_required():
            default = None
        else:
            default = inspect.Parameter.empty

        # Create parameter with Field for MCP
        param = inspect.Parameter(field_name, inspect.Parameter.KEYWORD_ONLY,
            default=Field(default=default if default != inspect.Parameter.empty else ...,
                description=field_info.description or ""), annotation=field_info.annotation)
        params.append(param)

    wrapper.__signature__ = inspect.Signature(params)

    return wrapper


def _register_meta_tool(mcp, tools: Dict[str, BaseTool]):
    """Register the get_available_tools meta tool."""
    from pydantic import Field

    @mcp.tool()
    async def get_available_tools(business_id: str = Field(description="Business identifier"), ) -> dict:
        """
        Get list of tools available for this business.
        Call this first to discover which tools you can use.
        """
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return {"error": f"Business not found: {business_id}", "tools": []}

        enabled_tools = await ToolRegistry.get_enabled_tools(business_id=business_id, domain=business.domain,
            subdomain=business.subdomain, custom_tools=business.custom_tools, disabled_tools=business.disabled_tools)

        tool_info = []
        for tool_name in enabled_tools:
            tool = tools.get(tool_name)
            if tool:
                tool_info.append({"name": tool_name, "description": tool.description})
            else:
                tool_info.append({"name": tool_name, "description": "(Not yet implemented)"})

        return {"business_id": business_id, "business_name": business.business_name, "domain": business.domain,
            "subdomain": business.subdomain, "available_tools": tool_info, "total_count": len(tool_info)}


def register_all_mcp_tools(mcp) -> int:
    """
    Register all tools with MCP server.
    
    Dynamically creates MCP wrappers for all registered BaseTool instances.
    No manual wrapper code needed - everything is generated from the tool's
    input_model and execute() method.
    
    Args:
        mcp: FastMCP server instance
    
    Returns:
        Number of tools registered
    """
    tools = get_all_tools()
    count = 0

    # Register each tool dynamically
    for tool_name, tool in tools.items():
        wrapper = _create_mcp_wrapper(tool)
        # Apply MCP decorator
        mcp.tool()(wrapper)
        count += 1

    # Register meta tool (special case - not a BaseTool)
    _register_meta_tool(mcp, tools)
    count += 1

    return count
